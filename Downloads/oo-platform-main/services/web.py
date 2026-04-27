"""FastAPI web server.

Usage:
    python -m services.web
"""

import uvicorn

from http_client.app import app

PORT = 8000

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
