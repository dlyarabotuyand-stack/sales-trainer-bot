import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters
)

from config import TELEGRAM_BOT_TOKEN, PORT, validate_config
from database import init_db
from handlers.start import start, help_command
from handlers.training import train, channel_callback, scenario_callback, handle_message, stop
from handlers.reference import reference, reference_callback, reference_back_callback
from handlers.stats import stats

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


def start_health_server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *args):
            pass

    server = HTTPServer(("0.0.0.0", PORT), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info(f"Health check server started on port {PORT}")


async def post_init(application: Application) -> None:
    await init_db()
    logger.info("Database initialized")


def main():
    import asyncio
    validate_config()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    application = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    # Команды
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("train", train))
    application.add_handler(CommandHandler("stop", stop))
    application.add_handler(CommandHandler("reference", reference))
    application.add_handler(CommandHandler("stats", stats))

    # Callback кнопок
    application.add_handler(CallbackQueryHandler(channel_callback, pattern=r"^channel_"))
    application.add_handler(CallbackQueryHandler(scenario_callback, pattern=r"^scenario_"))
    application.add_handler(CallbackQueryHandler(reference_back_callback, pattern=r"^ref_back$"))
    application.add_handler(CallbackQueryHandler(reference_callback, pattern=r"^ref_"))

    # Текстовые сообщения
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    start_health_server()
    logger.info("Bot started")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
