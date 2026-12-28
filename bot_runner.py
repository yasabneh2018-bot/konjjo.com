import asyncio
import os

from dotenv import load_dotenv

load_dotenv()
os.environ.pop("DISABLE_BOT_POLLING", None)

from app.bot import start_bot


if __name__ == "__main__":
    asyncio.run(start_bot())
