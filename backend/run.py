"""Start the backend: python run.py  (settings come from backend/.env, see .env.example)"""

import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        # MJPEG streams never finish on their own; don't wait on them at shutdown
        timeout_graceful_shutdown=2,
    )
