"""Quick smoke-test for MongoDBHandler.

Run:
    python -m mongodb_utils.main
"""

from .mongo_handler import MongoDBHandler
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


def main() -> None:
    with MongoDBHandler() as mongo:
        print("Connected to:", mongo.db.name)
        print("Collections:", mongo.list_collections())


if __name__ == "__main__":
    main()
