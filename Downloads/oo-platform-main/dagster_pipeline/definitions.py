import os
from dotenv import load_dotenv
from dagster import Definitions, load_assets_from_modules

load_dotenv()
from .assets import (
    telegram_collector,
    message_processor,
    mongo_storage,
    vector_ingestion,
    redis_publisher,
)
from .resources.telegram_resource import (
    TelegramCollectorResource,
)
from .resources.mongo_resource import MongoResource
from .resources.chroma_resource import ChromaVectorResource
from .resources.redis_resource import RedisPubSubResource

from .jobs import (
    full_news_pipeline,
    collect_and_store_job,
    vectorize_only_job,
)
from .schedules import every_15_min
from .sensors import redis_trigger_sensor


all_assets = load_assets_from_modules([
    telegram_collector,
    message_processor,
    mongo_storage,
    vector_ingestion,
    redis_publisher,
])

defs = Definitions(
    assets=all_assets,

    resources={
       
        "telegram": TelegramCollectorResource(
            session_name=os.getenv(
                "TELEGRAM_SESSION", "telegram_session"
            ),
            channels=os.getenv("TELEGRAM_CHANNELS", ""),
            default_batch_size=int(
                os.getenv("TELEGRAM_BATCH_SIZE", "1000")
            ),
            default_quick_limit=int(
                os.getenv("TELEGRAM_QUICK_LIMIT", "100")
            ),
            collect_mode=os.getenv(
                "TELEGRAM_COLLECT_MODE", "full"
            ),
        ),

        
        "mongodb": MongoResource(
            mongo_url=os.getenv("MONGO_URL", ""),
            mongo_database=os.getenv("MONGO_DATABASE", ""),
        ),

       
        "chromadb": ChromaVectorResource(
            chroma_path=os.getenv("CHROMA_PATH", ""),
        ),

      
        "redis_pubsub": RedisPubSubResource(
            redis_url=os.getenv("REDIS_URL", ""),
        ),
    },

    jobs=[
        full_news_pipeline,
        collect_and_store_job,
        vectorize_only_job,
    ],

    schedules=[every_15_min],
    sensors=[redis_trigger_sensor],
)