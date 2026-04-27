from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler

mongo: MongoDBHandler | None = None
chroma: ChromaDBHandler | None = None


def get_mongo() -> MongoDBHandler:
    if mongo is None:
        raise RuntimeError("MongoDB connection not initialized")
    return mongo


def get_chroma() -> ChromaDBHandler:
    if chroma is None:
        raise RuntimeError("ChromaDB connection not initialized")
    return chroma
