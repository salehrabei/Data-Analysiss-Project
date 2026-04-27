import logging
from pymongo import MongoClient, UpdateOne
import os

logger = logging.getLogger(__name__)


class MongoDBHandler:
    """Utility for interacting with MongoDB."""

    def __init__(self) -> None:
        url = os.getenv("MONGO_URL")
        if not url:
            raise ValueError("MONGO_URL is not set")

        self.client = MongoClient(url)

        db_name = os.getenv("MONGO_DATABASE") or self.client.get_database().name
        if not db_name:
            raise ValueError("MONGO_DATABASE is not set")
        self.db = self.client[db_name]
        logger.info(f"Connected to database '{db_name}'")

    def list_collections(self) -> list[str]:
        """Return the names of all collections in the current database."""
        return self.db.list_collection_names()

    def close(self) -> None:
        """Close the underlying MongoDB connection."""
        self.client.close()
        logger.info("MongoDB connection closed")

    # -- insert ------------------------------------------------------------

    def insert_one(self, collection: str, document: dict) -> str:
        """Insert a single document.

        Args:
            collection: Name of the collection.
            document: The document to insert.

        Returns:
            The inserted document _id as a string.
        """
        result = self.db[collection].insert_one(document)
        logger.debug(
            f"Inserted 1 document into '{collection}' (_id={result.inserted_id})"
        )
        return str(result.inserted_id)

    def insert_many(self, collection: str, documents: list[dict]) -> list[str]:
        """Insert multiple documents.

        Args:
            collection: Name of the collection.
            documents: List of documents to insert.

        Returns:
            List of inserted _ids as strings.
        """
        result = self.db[collection].insert_many(documents)
        logger.debug(
            f"Inserted {len(result.inserted_ids)} documents into '{collection}'"
        )
        return [str(oid) for oid in result.inserted_ids]

    # -- read --------------------------------------------------------------

    def find(
        self,
        collection: str,
        query: dict | None = None,
        projection: dict | None = None,
        skip: int = 0,
        limit: int = 0,
        sort: list[tuple[str, int]] | None = None,
    ) -> list[dict]:
        """Return documents matching a query.

        Args:
            collection: Name of the collection.
            query: Filter dictionary. Defaults to all documents.
            projection: Fields to include or exclude.
            skip: Number of documents to skip.
            limit: Maximum number of documents to return. 0 means no limit.
            sort: List of (field, direction) pairs, e.g. [("date", -1)].

        Returns:
            List of matching documents.
        """
        cursor = self.db[collection].find(query or {}, projection)
        if sort:
            cursor = cursor.sort(sort)
        if skip:
            cursor = cursor.skip(skip)
        if limit:
            cursor = cursor.limit(limit)
        docs = list(cursor)
        logger.debug(f"Found {len(docs)} documents in '{collection}'")
        return docs

    def find_one(
        self,
        collection: str,
        query: dict | None = None,
        projection: dict | None = None,
    ) -> dict | None:
        """Return the first document matching a query.

        Args:
            collection: Name of the collection.
            query: Filter dictionary. Defaults to all documents.
            projection: Fields to include or exclude.

        Returns:
            The matching document, or None if no match.
        """
        doc = self.db[collection].find_one(query or {}, projection)
        logger.debug(f"find_one in '{collection}': {'found' if doc else 'no match'}")
        return doc

    def count(self, collection: str, query: dict | None = None) -> int:
        """Count documents matching a query.

        Args:
            collection: Name of the collection.
            query: Filter dictionary. Defaults to all documents.

        Returns:
            Number of matching documents.
        """
        n = self.db[collection].count_documents(query or {})
        logger.debug(f"Counted {n} documents in '{collection}'")
        return n

    # -- upsert ------------------------------------------------------------

    def upsert_many(
        self,
        collection: str,
        documents: list[dict],
        key_field: str = "id",
    ) -> int:
        """Bulk upsert documents, matching on *key_field*.

        For each document the operation either inserts it (if no document with
        the same *key_field* value exists) or updates the existing one.

        Args:
            collection: Name of the collection.
            documents: List of documents to upsert.
            key_field: The field used to match existing documents.

        Returns:
            Total number of upserted + modified documents.
        """
        if not documents:
            return 0

        operations = [
            UpdateOne({key_field: doc[key_field]}, {"$set": doc}, upsert=True)
            for doc in documents
        ]
        result = self.db[collection].bulk_write(operations)
        count = result.upserted_count + result.modified_count
        logger.debug(f"Upserted {count} documents in '{collection}'")
        return count

    # -- delete ------------------------------------------------------------

    def delete_one(self, collection: str, query: dict) -> bool:
        """Delete a single document matching the query.

        Returns:
            True if a document was deleted, False otherwise.
        """
        result = self.db[collection].delete_one(query)
        deleted = result.deleted_count > 0
        logger.debug(
            f"delete_one in '{collection}': {'deleted' if deleted else 'no match'}"
        )
        return deleted

    # -- context manager ---------------------------------------------------

    def __enter__(self) -> "MongoDBHandler":
        """Enter the context manager."""
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """Exit the context manager."""
        self.close()
