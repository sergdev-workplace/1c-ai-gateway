import os

import httpx
from pydantic import BaseModel, ValidationError

from .models import DemoError


async def structured_completion[T: BaseModel](system: str, user: str, schema: type[T]) -> T:
    try:
        async with httpx.AsyncClient(
            base_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
            timeout=90.0,
            trust_env=False,
        ) as http:
            response = await http.post(
                "/api/chat",
                json={
                    "model": os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
                    "stream": False,
                    "format": schema.model_json_schema(),
                    "options": {"temperature": 0},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            response.raise_for_status()
            return schema.model_validate_json(response.json()["message"]["content"])
    except (httpx.HTTPError, ValidationError, KeyError, TypeError, ValueError) as exc:
        raise DemoError(502, "llm_error", "Ollama не вернула результат по заданной схеме.") from exc
