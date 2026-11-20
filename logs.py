"""Структурированные события: одна JSON-строка на событие."""

import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone

logger = logging.getLogger("harness")
logger.addHandler(logging.NullHandler())

_SECRET = re.compile(r"(sk-[\w-]{8,}|Bearer\s+\S+)", re.I)
_SECRET_KEYS = ("key", "token", "secret", "password", "authorization")


def redact(value, limit=200):
    text = " ".join(str(value).split())
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if api_key:
        text = text.replace(api_key, "[скрыто]")
    text = _SECRET.sub("[скрыто]", text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class EventLog:
    """Текст сообщений пользователя и модели сюда не попадает, только длина."""

    def __init__(self, run_id=None):
        self.run_id = run_id or uuid.uuid4().hex[:8]

    def emit(self, stage, status, *, step=None, call_id=None, duration=None, **fields):
        event = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "run_id": self.run_id,
            "step": step,
            "stage": stage,
            "status": status,
            "call_id": call_id,
            "duration_ms": None if duration is None else round(duration * 1000, 1),
        }
        for name, value in fields.items():
            if any(part in name.lower() for part in _SECRET_KEYS):
                value = "[скрыто]"
            elif isinstance(value, str):
                value = redact(value)
            event[name] = value
        event = {k: v for k, v in event.items() if v is not None}
        logger.info(json.dumps(event, ensure_ascii=False, default=str))
        return event
