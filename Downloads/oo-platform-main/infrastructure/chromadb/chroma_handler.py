import os
import logging
from pathlib import Path

import yaml
import chromadb
from chromadb import Collection, Documents, EmbeddingFunction, Embeddings

from infrastructure.embeddings.base import EmbeddingProvider

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent / "config.yaml"
BATCH_SIZE = 10

PROVIDER_REGISTRY: dict[str, type[EmbeddingProvider]] = {}


def _load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def _build_provider(config: dict) -> EmbeddingProvider:
    """Build the embedding provider from config.yaml."""
    embed_cfg = config["embedding"]
    provider_name = embed_cfg["provider"]

    if not PROVIDER_REGISTRY:
        from infrastructure.embeddings.huggingface import HuggingFaceEmbedding

        PROVIDER_REGISTRY["huggingface"] = HuggingFaceEmbedding

    provider_cls = PROVIDER_REGISTRY.get(provider_name)
    if not provider_cls:
        raise ValueError(
            f"Unknown embedding provider '{provider_name}'. "
            f"Available: {list(PROVIDER_REGISTRY.keys())}"
        )

    provider_params = {k: v for k, v in embed_cfg.items() if k != "provider"}
    return provider_cls(**provider_params)


class _EmbeddingAdapter(EmbeddingFunction):
    """Bridges our EmbeddingProvider to ChromaDB's EmbeddingFunction interface."""

    def __init__(self, provider: EmbeddingProvider):
        self.provider = provider

    def __call__(self, input: Documents) -> Embeddings:
        return self.provider.embed(input)


def _meta_matches(meta: dict, where: dict) -> bool:
    """Check if a metadata dict satisfies a ChromaDB-style ``where`` filter.

    Supports ``$gte``, ``$gt``, ``$lte``, ``$lt``, ``$eq``, ``$ne``,
    and ``$and`` / ``$or`` combinators.
    """
    for key, condition in where.items():
        if key == "$and":
            return all(_meta_matches(meta, sub) for sub in condition)
        if key == "$or":
            return any(_meta_matches(meta, sub) for sub in condition)

        value = meta.get(key)
        if value is None:
            return False

        if isinstance(condition, dict):
            for op, target in condition.items():
                if op == "$gte" and not (value >= target):
                    return False
                if op == "$gt" and not (value > target):
                    return False
                if op == "$lte" and not (value <= target):
                    return False
                if op == "$lt" and not (value < target):
                    return False
                if op == "$eq" and not (value == target):
                    return False
                if op == "$ne" and not (value != target):
                    return False
        else:
            if value != condition:
                return False
    return True


class ChromaDBHandler:
    """Utility for interacting with ChromaDB.

    Reads embedding config from config.yaml — callers don't need
    to know anything about the embedding model or provider.
    """

    def __init__(self) -> None:
        path = os.getenv("CHROMA_PATH")
        if not path:
            raise ValueError("CHROMA_PATH is not set")

        self.config = _load_config()
        self.client = chromadb.PersistentClient(path=path)
        self.provider = _build_provider(self.config)
        self.embed_fn = _EmbeddingAdapter(self.provider)
        logger.info(
            f"ChromaDB connected (path={path}, " f"model={self.provider.model_name})"
        )

    def get_or_create_collection(self, name: str) -> Collection:
        metadata = {
            "embedding_model": self.provider.model_name,
            "embedding_dimensions": str(self.provider.dimensions),
        }
        return self.client.get_or_create_collection(
            name=name,
            embedding_function=self.embed_fn,
            metadata=metadata,
        )

    def collection_model_matches(self, name: str) -> bool:
        """Check if an existing collection was built with the current model."""
        try:
            col = self.client.get_collection(name)
            stored_model = (col.metadata or {}).get("embedding_model", "")
            return stored_model == self.provider.model_name
        except Exception:
            return True

    # -- ingest ------------------------------------------------------------

    def ingest_pages(
        self,
        collection: str,
        mongo_id: str,
        pages: list[dict],
        metadata: dict,
    ) -> int:
        """Ingest PDF pages as individual ChromaDB documents.

        Returns:
            Number of pages ingested.
        """
        col = self.get_or_create_collection(collection)

        ids = [f"{mongo_id}_page_{p['page_number']}" for p in pages]
        documents = [p["page_content"] for p in pages]
        metadatas = [
            {**metadata, "mongo_id": mongo_id, "page_number": p["page_number"]}
            for p in pages
        ]

        for i in range(0, len(ids), BATCH_SIZE):
            col.upsert(
                ids=ids[i : i + BATCH_SIZE],
                documents=documents[i : i + BATCH_SIZE],
                metadatas=metadatas[i : i + BATCH_SIZE],
            )

        logger.info(f"Ingested {len(ids)} pages for '{mongo_id}' into '{collection}'")
        return len(ids)

    def ingest_texts(
        self,
        collection: str,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict],
    ) -> int:
        """Upsert free-text documents into a ChromaDB collection.

        Works for any text content (news articles, summaries, etc.).

        Returns:
            Number of documents ingested.
        """
        col = self.get_or_create_collection(collection)

        for i in range(0, len(ids), BATCH_SIZE):
            col.upsert(
                ids=ids[i : i + BATCH_SIZE],
                documents=documents[i : i + BATCH_SIZE],
                metadatas=metadatas[i : i + BATCH_SIZE],
            )

        logger.info(f"Ingested {len(ids)} texts into '{collection}'")
        return len(ids)

    # -- query -------------------------------------------------------------

    @staticmethod
    def _empty_result() -> dict:
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    def query(
        self,
        collection: str,
        query_text: str,
        n_results: int = 5,
        where: dict | None = None,
    ) -> dict:
        """Semantic search across a collection.

        Handles ChromaDB's ``Error finding id`` index-corruption bug.
        Strategy:
        1. Try the query with the requested ``where`` filter.
        2. If that fails, retry with progressively smaller n_results.
        3. If all filtered attempts fail, drop the ``where`` filter
           entirely, fetch more results, and apply the filter in Python.
        """
        col = self.get_or_create_collection(collection)
        total = col.count()
        if total == 0:
            return self._empty_result()
        n_results = min(n_results, total)

        for n in (n_results, n_results // 2, 3, 1):
            if n < 1:
                continue
            try:
                return col.query(
                    query_texts=[query_text],
                    n_results=n,
                    where=where,
                )
            except Exception as exc:
                if "Error finding id" not in str(exc):
                    raise
                logger.warning(
                    "ChromaDB query failed with n_results=%d, retrying smaller", n
                )

        if where is not None:
            logger.warning(
                "Filtered query failed; retrying without where filter "
                "and filtering in Python"
            )
            try:
                unfiltered = col.query(
                    query_texts=[query_text],
                    n_results=min(n_results * 3, total),
                    where=None,
                )
                return self._apply_where_filter(unfiltered, where, n_results)
            except Exception as exc:
                if "Error finding id" not in str(exc):
                    raise
                logger.warning("Unfiltered fallback also failed: %s", exc)

        logger.warning("ChromaDB query failed completely, returning empty")
        return self._empty_result()

    @staticmethod
    def _apply_where_filter(results: dict, where: dict, limit: int) -> dict:
        """Filter ChromaDB results in Python to emulate a ``where`` clause."""
        ids_out: list[str] = []
        docs_out: list[str] = []
        metas_out: list[dict] = []
        dists_out: list[float] = []

        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        for doc_id, doc, meta, dist in zip(ids, docs, metas, dists):
            if meta and _meta_matches(meta, where):
                ids_out.append(doc_id)
                docs_out.append(doc)
                metas_out.append(meta)
                dists_out.append(dist)
                if len(ids_out) >= limit:
                    break

        return {
            "ids": [ids_out],
            "documents": [docs_out],
            "metadatas": [metas_out],
            "distances": [dists_out],
        }

    # -- lookup ------------------------------------------------------------

    def has_document(self, collection: str, mongo_id: str) -> bool:
        """Check if a MongoDB document has already been ingested."""
        col = self.get_or_create_collection(collection)
        results = col.get(ids=[f"{mongo_id}_page_1"], include=[])
        return len(results["ids"]) > 0

    def has_id(self, collection: str, doc_id: str) -> bool:
        """Check whether a specific *doc_id* exists in *collection*."""
        col = self.get_or_create_collection(collection)
        results = col.get(ids=[doc_id], include=[])
        return len(results["ids"]) > 0

    def delete_document(self, collection: str, mongo_id: str) -> None:
        """Delete all pages belonging to a MongoDB document."""
        col = self.get_or_create_collection(collection)
        col.delete(where={"mongo_id": mongo_id})
        logger.info(f"Deleted pages for '{mongo_id}' from '{collection}'")

    def count(self, collection: str) -> int:
        col = self.get_or_create_collection(collection)
        return col.count()

    def reset_collection(self, name: str) -> None:
        """Delete and recreate a collection (e.g. after model change)."""
        try:
            self.client.delete_collection(name)
            logger.info(f"Deleted collection '{name}'")
        except Exception:
            pass
        self.get_or_create_collection(name)

    def close(self) -> None:
        logger.info("ChromaDB connection closed")
