# MongoDB Utils

## MongoDBHandler

A utility class for interacting with MongoDB. It reads connection credentials from environment variables on initialization.

### Environment Variables

| Variable | Required | Description |
|---|---|---|
| `MONGO_URL` | Yes | Full MongoDB connection string, e.g. `mongodb://user:pass@host:port/db?authSource=admin` |
| `MONGO_DATABASE` | No | Database name. If not set, extracted from the URL |

### Methods

#### Connection

| Method | Description |
|---|---|
| `list_collections()` | Returns the names of all collections in the current database |
| `close()` | Closes the MongoDB connection |

#### Insert

| Method | Description |
|---|---|
| `insert_one(collection, document)` | Inserts a single document. Returns the inserted `_id` as a string |
| `insert_many(collection, documents)` | Inserts a list of documents. Returns the inserted `_id`s as strings |

#### Read

| Method | Description |
|---|---|
| `find(collection, query, projection, limit, sort)` | Returns documents matching the query. Supports projection, limit, and sort |
| `find_one(collection, query, projection)` | Returns the first matching document, or `None` |
| `count(collection, query)` | Returns the number of documents matching the query |

### Usage

```python
from infrastructure.mongodb_utils.mongo_db_handler import MongoDBHandler

handler = MongoDBHandler()

# insert
handler.insert_one("users", {"name": "Alice", "age": 30})

# read
users = handler.find("users", query={"age": {"$gte": 25}}, limit=10)
user = handler.find_one("users", query={"name": "Alice"})
total = handler.count("users")

# cleanup
handler.close()
```
