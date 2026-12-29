import os
from dotenv import load_dotenv
from pathlib import Path

# Load configuration before importing modules that read environment variables.
load_dotenv()

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from app.database import init_db
from app.api import router, UPLOAD_DIR
from app.bot import configure_webhook_bot_commands, start_bot

@asynccontextmanager
async def lifespan(app: FastAPI):
    token = os.getenv("BOT_TOKEN", "")
    bot_mode = os.getenv("BOT_MODE", "webhook").lower()
    if bot_mode not in {"polling", "webhook"}:
        raise ValueError("BOT_MODE must be 'polling' or 'webhook'.")
    if os.getenv("VERCEL") and bot_mode != "webhook":
        raise ValueError("Vercel deployments must use BOT_MODE=webhook.")
    if os.getenv("VERCEL") and not token:
        raise RuntimeError("Set BOT_TOKEN for Telegram webhook deployments.")
    if os.getenv("VERCEL") and not os.getenv("TELEGRAM_WEBHOOK_SECRET"):
        raise RuntimeError("Set TELEGRAM_WEBHOOK_SECRET for Telegram webhook deployments.")
    init_db()
    migration_freeze = os.getenv("DATA_MIGRATION_FREEZE") == "1"
    if token and bot_mode == "webhook" and not migration_freeze:
        await configure_webhook_bot_commands()
    task = (
        asyncio.create_task(start_bot())
        if token and bot_mode == "polling" and not migration_freeze
        else None
    )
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


@app.middleware("http")
async def block_writes_during_migration(request: Request, call_next):
    if (
        os.getenv("DATA_MIGRATION_FREEZE") == "1"
        and request.url.path.startswith("/api/")
        and request.method not in {"GET", "HEAD", "OPTIONS"}
    ):
        return JSONResponse(
            status_code=503,
            content={"detail": "Service is temporarily read-only for a database migration."},
            headers={"Retry-After": "60"},
        )
    return await call_next(request)


STATIC_DIR = Path(__file__).resolve().parent / "static"


@app.get("/ladmin")
def admin_login_page():
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/ladmin/")
def redirect_admin_login_page():
    return RedirectResponse("/ladmin", status_code=308)


if not os.getenv("VERCEL"):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
