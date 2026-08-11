import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from .config import Settings
from .db import Db
from .ingest import router as ingest_router
from .push import AstrBotClient
from .scheduler import push_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    db = Db(s.db_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(push_loop(app))
        yield
        task.cancel()
        db.close()

    app = FastAPI(title="hw-health-sync-server", lifespan=lifespan)
    app.state.settings = s
    app.state.db = db
    app.state.astrbot = AstrBotClient(s.astrbot_base_url, s.astrbot_api_key, s.astrbot_umo, db)
    app.include_router(ingest_router)
    return app


app = create_app()


if __name__ == "__main__":
    s = app.state.settings
    uvicorn.run(app, host=s.host, port=s.port)
