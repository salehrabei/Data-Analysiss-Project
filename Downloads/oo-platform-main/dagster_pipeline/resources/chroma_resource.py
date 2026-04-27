"""
Dagster Resource wrapping the EXISTING ChromaDBHandler.
Final — based on actual chroma_handler.py

ChromaDBHandler() takes NO parameters!
   Reads CHROMA_PATH from environment.
ChromaDB handles embeddings INTERNALLY via config.yaml!
   No need for separate embedding resource!
"""
import sys
import os
from typing import List, Dict, Any, Optional

from dagster import ConfigurableResource, get_dagster_logger

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..")
)

from infrastructure.chromadb.chroma_handler import (
    ChromaDBHandler,
)

logger = get_dagster_logger()


class ChromaVectorResource(ConfigurableResource):
    """
    Wraps ChromaDBHandler for Dagster.

    ChromaDBHandler reads config from:
       - os.getenv("CHROMA_PATH") — local persistent storage
       - config.yaml — embedding model config
    Embeddings are handled INTERNALLY by ChromaDB!
    No need for separate HuggingFace resource!
    """
    chroma_path: str = ""

    def _get_handler(self) -> ChromaDBHandler:
        """
        Create ChromaDBHandler instance.
        Sets CHROMA_PATH env if provided
        """
        if self.chroma_path:
            os.environ["CHROMA_PATH"] = self.chroma_path

        return ChromaDBHandler()

    def ingest_texts(
        self,
        collection: str,
        ids: List[str],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ) -> int:
        """
        Ingest text documents into ChromaDB.
        Uses chroma.ingest_texts() — same as
           TelegramNewsService._mirror_to_chroma()
        ChromaDB generates embeddings automatically!
        """
        if not ids:
            return 0

        handler = self._get_handler()
        count = handler.ingest_texts(
            collection=collection,
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )
        logger.info(
            f"Ingested {count} texts into "
            f"ChromaDB '{collection}'"
        )
        return count

    def query(
        self,
        collection: str,
        query_text: str,
        n_results: int = 10,
        where: Optional[Dict] = None,
    ) -> Dict:
        """Semantic search"""
        handler = self._get_handler()
        return handler.query(
            collection=collection,
            query_text=query_text,
            n_results=n_results,
            where=where,
        )

    def count(self, collection: str) -> int:
        """Count documents in collection"""
        handler = self._get_handler()
        return handler.count(collection)

    def has_id(self, collection: str, doc_id: str) -> bool:
        """Check if document exists"""
        handler = self._get_handler()
        return handler.has_id(collection, doc_id)