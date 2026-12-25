import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _parse_chat_ids(raw: str) -> set[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit() or (part.startswith("-") and part[1:].isdigit()):
            ids.add(int(part))
    return ids


@dataclass(frozen=True)
class Config:
    bot_token: str
    allowed_chat_ids: set[int]
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    database_url: str
    redis_url: str
    status_cache_ttl: int
    disk_alert_threshold: float
    mem_alert_threshold: float
    check_interval_sec: int


def load_config() -> Config:
    return Config(
        bot_token=os.getenv("BOT_TOKEN", ""),
        allowed_chat_ids=_parse_chat_ids(os.getenv("ALLOWED_CHAT_IDS", "")),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql://opsbot:opsbot_pass@localhost:5432/opsbot",
        ),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        status_cache_ttl=int(os.getenv("STATUS_CACHE_TTL", "30")),
        disk_alert_threshold=float(os.getenv("DISK_ALERT_THRESHOLD", "85")),
        mem_alert_threshold=float(os.getenv("MEM_ALERT_THRESHOLD", "90")),
        check_interval_sec=int(os.getenv("CHECK_INTERVAL_SEC", "300")),
    )
