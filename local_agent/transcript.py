"""Полный лог запуска: запросы, ответы, вызовы и результаты инструментов, токены."""

import json
import os
import time
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
TOKEN_LIMIT = 500_000
_RESERVE = 50_000


class Transcript:
    def __init__(self, model, workspace):
        self.model = model
        self.sent = 0
        self.tokens = 0
        LOG_DIR.mkdir(exist_ok=True)
        self.path = LOG_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**6}.jsonl"
        self.write("start", workspace=str(workspace))

    def write(self, kind, **data):
        line = json.dumps({"time": time.strftime("%F %T"), "type": kind, **data}, ensure_ascii=False)
        key = os.environ.get("DEEPSEEK_API_KEY")
        if key:
            line = line.replace(key, "[секрет скрыт]")
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")

    def __call__(self, *, messages, tools):
        if self.tokens >= TOKEN_LIMIT - _RESERVE:
            raise RuntimeError(f"Лимит токенов на запрос: израсходовано {self.tokens}")
        self.write("request", new_messages=messages[self.sent:])
        self.sent = len(messages)
        try:
            reply = self.model(messages=messages, tools=tools)
        except Exception as error:
            self.write("error", error=f"{type(error).__name__}: {error}")
            raise
        self.tokens += reply.get("usage", 0)
        self.write("response", **reply, total_tokens=self.tokens)
        return reply
