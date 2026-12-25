import aiohttp

from bot.config import Config

SYSTEM_PROMPT = (
    "Ты помогаешь администратору Linux разбираться с состоянием сервера и логами. "
    "Отвечай коротко и по делу на русском: вероятная причина, что проверить дальше, "
    "и 1-3 конкретные команды."
)


async def ask_llm(cfg: Config, prompt: str) -> str | None:
    if not cfg.llm_api_key:
        return None

    url = f"{cfg.llm_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg.llm_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }

    try:
        async with (
            aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            ) as session,
            session.post(url, headers=headers, json=payload) as resp,
        ):
            if resp.status != 200:
                body = await resp.text()
                return f"Ошибка LLM API ({resp.status}): {body[:300]}"
            data = await resp.json()
            return data["choices"][0]["message"]["content"].strip()
    except (aiohttp.ClientError, TimeoutError, KeyError, IndexError, ValueError) as exc:
        return f"Не удалось обратиться к LLM API: {exc}"
