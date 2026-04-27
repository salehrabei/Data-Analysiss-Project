import os
import logging

from huggingface_hub import InferenceClient

from infrastructure.embeddings.base import EmbeddingProvider

logger = logging.getLogger(__name__)


class HuggingFaceEmbedding(EmbeddingProvider):
    """Embedding provider using HuggingFace Inference Providers."""

    def __init__(
        self,
        model: str | None = None,
        dimensions: int | None = None,
        hf_provider: str = "hf-inference",
        api_key: str | None = None,
        **kwargs,
    ):
        self._model = model
        self._dimensions = dimensions

        key = api_key or os.getenv("HF_API_KEY")
        if not key:
            raise ValueError("HF_API_KEY is not set")
        self.client = InferenceClient(provider=hf_provider, api_key=key)
        logger.info(
            f"HuggingFace embedding provider initialized "
            f"(model={self._model}, provider={hf_provider})"
        )

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        result = self.client.feature_extraction(
            texts,
            model=self._model,
            truncate=True,
        )
        embeddings = result.tolist() if hasattr(result, "tolist") else result
        logger.debug(f"Embedded {len(texts)} texts with '{self._model}'")
        return embeddings
