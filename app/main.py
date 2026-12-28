import os
from dotenv import load_dotenv

# Load configuration before importing modules that read environment variables.
load_dotenv()

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.database import init_db
from app.api import router
from app.bot import start_bot

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    token = os.getenv("BOT_TOKEN", "")
    bot_disabled = os.getenv("DISABLE_BOT_POLLING", "0").lower() in ("1","true","yes")
    task = asyncio.create_task(start_bot()) if token and not bot_disabled else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

app = FastAPI(title="Meet & Match", lifespan=lifespan)
app.include_router(router)
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
