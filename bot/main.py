import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

from bot.config import Config, load_config
from bot.llm import ask_llm
from bot.storage import Storage
from bot.system_info import collect_metrics, format_status, get_recent_errors

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("opsbot")


def _is_allowed(cfg: Config, chat_id: int) -> bool:
    if not cfg.allowed_chat_ids:
        return True
    return chat_id in cfg.allowed_chat_ids


async def _alert_loop(bot: Bot, cfg: Config, storage: Storage) -> None:
    while True:
        try:
            metrics = collect_metrics()
            alerts = []
            if metrics["disk_percent"] >= cfg.disk_alert_threshold:
                alerts.append(
                    f"Диск / заполнен на {metrics['disk_percent']}% "
                    f"(порог {cfg.disk_alert_threshold}%)"
                )
            if metrics["mem_percent"] >= cfg.mem_alert_threshold:
                alerts.append(
                    f"RAM занята на {metrics['mem_percent']}% "
                    f"(порог {cfg.mem_alert_threshold}%)"
                )

            if alerts:
                text = "Alert:\n" + "\n".join(alerts)
                await storage.log_event(None, "alert", text)
                for chat_id in cfg.allowed_chat_ids:
                    await bot.send_message(chat_id, text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Alert loop error: %s", exc)

        await asyncio.sleep(cfg.check_interval_sec)


async def main() -> None:
    cfg = load_config()
    if not cfg.bot_token:
        raise SystemExit("BOT_TOKEN is not set in .env")

    storage = Storage(cfg.database_url, cfg.redis_url)
    await storage.connect()

    bot = Bot(token=cfg.bot_token)
    dp = Dispatcher()

    @dp.message(Command("start", "help"))
    async def cmd_start(message: Message) -> None:
        if not _is_allowed(cfg, message.chat.id):
            return
        await message.answer(
            "Команды:\n"
            "/status — CPU, RAM, диск и Docker\n"
            "/logs — последние ошибки и разбор через AI\n"
            "/ask <вопрос> — вопрос по текущему состоянию хоста"
        )

    @dp.message(Command("status"))
    async def cmd_status(message: Message) -> None:
        if not _is_allowed(cfg, message.chat.id):
            return
        cached = await storage.get_cached("host:status")
        if cached:
            await message.answer(f"{cached}\n\n(из кэша Redis)")
            return

        metrics = collect_metrics()
        text = format_status(metrics)
        await storage.set_cached("host:status", text, cfg.status_cache_ttl)
        await storage.log_event(message.chat.id, "status", text)
        await message.answer(text)

    @dp.message(Command("logs"))
    async def cmd_logs(message: Message) -> None:
        if not _is_allowed(cfg, message.chat.id):
            return
        logs = get_recent_errors()
        prompt = f"Разбери последние ошибки из Linux-логов:\n\n{logs}"
        analysis = await ask_llm(cfg, prompt)

        if analysis:
            reply = f"Разбор логов:\n{analysis}"
        else:
            reply = f"LLM_API_KEY не задан, сырые логи:\n\n{logs[:3500]}"

        await storage.log_event(message.chat.id, "logs", reply)
        await message.answer(reply[:4000])

    @dp.message(Command("ask"))
    async def cmd_ask(message: Message) -> None:
        if not _is_allowed(cfg, message.chat.id):
            return
        question = (message.text or "").removeprefix("/ask").strip()
        if not question:
            await message.answer("Использование: /ask почему высокая нагрузка?")
            return

        status_text = format_status(collect_metrics())
        prompt = f"Состояние сервера:\n{status_text}\n\nВопрос: {question}"
        answer = await ask_llm(cfg, prompt)
        if not answer:
            answer = "LLM_API_KEY не задан — не могу отправить запрос в модель."

        await storage.log_event(message.chat.id, "ask", f"{question}\n---\n{answer}")
        await message.answer(answer[:4000])

    alert_task = asyncio.create_task(_alert_loop(bot, cfg, storage))
    try:
        logger.info("Bot started")
        await dp.start_polling(bot)
    finally:
        alert_task.cancel()
        await storage.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
