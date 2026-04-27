import sys
import os
from typing import List, Dict, Any

from dagster import ConfigurableResource, get_dagster_logger

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..")
)

logger = get_dagster_logger()


class RedisPubSubResource(ConfigurableResource):
    redis_url: str = ""

    def publish(self, items: List[Dict[str, Any]]) -> int:
        if not items:
            return 0

        if self.redis_url:
            os.environ["REDIS_URL"] = self.redis_url

        try:
            from infrastructure.redis.redis_pubsub import (
                publish_news,
            )
            publish_news(items)
            logger.info(
                f"Published {len(items)} items"
            )
            return len(items)
        except Exception as e:
            logger.warning(
                f"Redis unavailable: {e}"
            )
            return 0