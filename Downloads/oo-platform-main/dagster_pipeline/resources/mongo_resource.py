import sys
import os
from typing import List, Dict, Any, Optional

from dagster import ConfigurableResource, get_dagster_logger

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..")
)

from infrastructure.mongodb.mongo_handler import MongoDBHandler

logger = get_dagster_logger()


class MongoResource(ConfigurableResource):
    mongo_url: str = ""
    mongo_database: str = ""
    def _get_handler(self) -> MongoDBHandler:
        if self.mongo_url:
            os.environ["MONGO_URL"] = self.mongo_url
        if self.mongo_database:
            os.environ["MONGO_DATABASE"] = self.mongo_database

        return MongoDBHandler()

    def upsert_documents(
        self,
        collection: str,
        documents: List[Dict[str, Any]],
        key_field: str = "id",
    ) -> Dict[str, int]:
        if not documents:
            return {"upserted": 0, "total": 0}

        handler = self._get_handler()
        try:
            count = handler.upsert_many(
                collection=collection,
                documents=documents,
                key_field=key_field,
            )
            logger.info(
                f"Upserted {count} docs in '{collection}'"
            )
            return {"upserted": count, "total": len(documents)}
        finally:
            handler.close()

    def find(
        self,
        collection: str,
        query: Optional[Dict] = None,
        projection: Optional[Dict] = None,
        sort: Optional[List] = None,
        skip: int = 0,
        limit: int = 0,
    ) -> List[Dict]:
        handler = self._get_handler()
        try:
            return handler.find(
                collection=collection,
                query=query,
                projection=projection,
                sort=sort,
                skip=skip,
                limit=limit,
            )
        finally:
            handler.close()

    def find_one(
        self,
        collection: str,
        query: Optional[Dict] = None,
    ) -> Optional[Dict]:
        """Find a single document"""
        handler = self._get_handler()
        try:
            return handler.find_one(
                collection=collection,
                query=query,
            )
        finally:
            handler.close()

    def count(
        self,
        collection: str,
        query: Optional[Dict] = None,
    ) -> int:
        """Count documents"""
        handler = self._get_handler()
        try:
            return handler.count(
                collection=collection,
                query=query,
            )
        finally:
            handler.close()

    def get_latest_message_id(
        self,
        collection: str,
        source_id: str,
    ) -> int:
       
        handler = self._get_handler()
        try:
            latest = handler.find(
                collection=collection,
                query={"source_id": source_id},
                projection={"message_id": 1},
                sort=[("message_id", -1)],
                limit=1,
            )
            return latest[0]["message_id"] if latest else 0
        finally:
            handler.close()

    def get_oldest_message_id(
        self,
        collection: str,
        source_id: str,
    ) -> int:
      
        handler = self._get_handler()
        try:
            oldest = handler.find(
                collection=collection,
                query={"source_id": source_id},
                projection={"message_id": 1},
                sort=[("message_id", 1)],
                limit=1,
            )
            return oldest[0]["message_id"] if oldest else 0
        finally:
            handler.close()