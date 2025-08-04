import os
import asyncio
import logging
from dotenv import load_dotenv
from slack_sdk.web.async_client import AsyncWebClient
from slack_sdk.socket_mode.aiohttp import SocketModeClient
from slack_code import register_slack_events, send_daily_prompt, start_inactivity_monitor
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# Load environment variables from .env
load_dotenv()

# Get tokens directly from environment
SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN")
SLACK_APP_TOKEN = os.environ.get("SLACK_APP_TOKEN")

async def main():
    """Starts the bot and the daily prompt scheduler."""
    # Use AsyncWebClient for async SocketModeClient
    web_client = AsyncWebClient(token=SLACK_BOT_TOKEN)
    socket_mode_client = SocketModeClient(
        app_token=SLACK_APP_TOKEN,
        web_client=web_client
    )
    print("connected to slack")

    # 💡 1. Get the main event loop
    loop = asyncio.get_running_loop()

    # ✅ 2. Register events here, inside main, and pass the loop
    register_slack_events(socket_mode_client, loop)

    scheduler = AsyncIOScheduler()
    scheduler.add_job(send_daily_prompt, 'cron', hour=9, args=[web_client])
    scheduler.add_job(send_daily_prompt, 'cron', hour=13, args=[web_client])
    scheduler.add_job(send_daily_prompt, 'cron', hour=18, args=[web_client])
    scheduler.start()

    # Start inactivity monitor as a background task
    asyncio.create_task(start_inactivity_monitor(web_client))

    # ❗ 3. Use 'await' for the async connection method
    await socket_mode_client.connect()

    # Keep the process running
    await asyncio.Event().wait()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())