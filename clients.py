"""Адаптер настоящего DeepSeek Chat Completions API."""

from copy import deepcopy
import os
from pathlib import Path


DEFAULT_MODEL = "deepseek-flash"
ENV_PATH = Path(__file__).resolve().with_name(".env")


class RequestLimitExceeded(RuntimeError):
    """Внешняя страховка от бесконечных платных запросов при отладке."""


class DeepSeekModel:
    def __init__(self, model=DEFAULT_MODEL, *, client=None, watchdog=8):
        if type(watchdog) is not int or watchdog < 1:
            raise ValueError("watchdog должен быть положительным целым")
        if client is None:
            from dotenv import load_dotenv

            load_dotenv(ENV_PATH, override=False, encoding="utf-8-sig")
            api_key = os.environ.get("DEEPSEEK_API_KEY")
            if not api_key:
                raise RuntimeError("Заполните DEEPSEEK_API_KEY в .env рядом с clients.py (образец: .env.example)")
            from openai import OpenAI

            client = OpenAI(
                api_key=api_key,
                base_url="https://api.deepseek.com",
                timeout=20.0,
                max_retries=0,
            )
        self.client = client
        self.model = model
        self.watchdog = watchdog
        self.calls = 0
        self.last_response = None

    def __call__(self, *, messages, tools):
        # Учебный предохранитель клиента; это не нормальная остановка harness.
        if self.calls >= self.watchdog:
            raise RequestLimitExceeded(
                f"Достигнут клиентский лимит: {self.watchdog} запросов. Работа не завершена."
            )
        self.calls += 1
        params = {}
        if tools:  # пустой список API может отклонить
            params["tools"] = tools
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=False,
            max_tokens=1024,
            extra_body={"thinking": {"type": "disabled"}},
            **params,
        )
        choice = response.choices[0]
        message = {"role": "assistant", "content": choice.message.content}
        if choice.message.tool_calls:
            message["tool_calls"] = [
                call.model_dump(exclude_none=True) for call in choice.message.tool_calls
            ]
        reply = {"message": message, "finish_reason": choice.finish_reason}
        self.last_response = deepcopy(reply)
        return reply

    def close(self):
        self.client.close()
