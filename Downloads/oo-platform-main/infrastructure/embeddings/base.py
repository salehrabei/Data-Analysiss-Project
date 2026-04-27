from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """Abstract base for any embedding provider (HuggingFace, OpenAI, Ollama, etc.)."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier for the model, stored in ChromaDB collection metadata."""
        ...

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """Dimensionality of the embedding vectors."""
        ...

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of texts into vectors."""
        ...
