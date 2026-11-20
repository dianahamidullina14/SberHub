"""Базовый синхронный harness: messages -> model -> tools -> messages."""

import json
import math
import time
from dataclasses import dataclass
from typing import Optional

from config import Config
from logs import EventLog, redact
from timeouts import CallTimeout, ModelTimeout, call_with_timeout
from tools import TOOL_REGISTRY, ToolError, parse_arguments, tool_schemas

SYSTEM_PROMPT = (
    "Ты учебный помощник. Для вычислений используй инструменты. "
    "Получив результаты, ответь по-русски. Если инструмент вернул "
    "ошибку, объясни её; не выдумывай результат вычисления."
)


@dataclass(frozen=True)
class RunResult:
    status: str  # "completed" или "max_steps"
    answer: Optional[str]
    steps: int
    run_id: str


def _invoke(tool, config, args):
    return tool.func(config, **args) if tool.needs_config else tool.func(**args)


def _reject(events, step, call_id, code):
    events.emit("tool", "rejected", step=step, call_id=call_id, error=code)
    return {"error": code}


def execute_tool(call, config, events=None, step=None):
    """Найти инструмент, проверить доступ и аргументы, выполнить с таймаутом.
    Любая проблема превращается в словарь {"error": ...} для модели."""
    events = events or EventLog()
    call_id = call.get("id")
    function = call.get("function") or {}
    name = function.get("name")

    tool = TOOL_REGISTRY.get(name) if isinstance(name, str) else None
    if tool is None:
        return _reject(events, step, call_id, "unknown_tool")
    if name not in config.allowed_tools:  # проверка доступа здесь, а не в schemas
        return _reject(events, step, call_id, "tool_not_allowed")
    try:
        args = parse_arguments(function.get("arguments"), tool)
    except ValueError:
        return _reject(events, step, call_id, "invalid_arguments")

    events.emit("tool", "start", step=step, call_id=call_id, tool=name)
    started = time.monotonic()
    status = "ok"
    try:
        result = call_with_timeout(_invoke, config.tool_timeout, tool, config, args)
    except CallTimeout:
        status, result = "timeout", {"error": "tool_timeout"}
    except ToolError as error:
        status, result = "error", {"error": error.code}
    except ZeroDivisionError:
        status, result = "error", {"error": "division_by_zero"}
    except Exception:
        status, result = "error", {"error": "tool_failed"}
    else:
        if isinstance(result, float) and not math.isfinite(result):
            status, result = "error", {"error": "non_finite_result"}

    fields = {"tool": name}
    if isinstance(result, dict) and "error" in result:
        fields["error"] = result["error"]
    events.emit("tool", status, step=step, call_id=call_id,
                duration=time.monotonic() - started, **fields)
    return result


def tool_message(call_id, result):
    """Связать результат с исходным вызовом модели."""
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "content": json.dumps(result, ensure_ascii=False, allow_nan=False),
    }


def _append(messages, message, events, step):
    messages.append(message)
    events.emit("history", "append", step=step, role=message["role"],
                call_id=message.get("tool_call_id"),
                content_len=len(message.get("content") or ""))


def run(ask_model, question, config=None):
    config = config or Config()
    events = EventLog()
    try:
        return _run(ask_model, question, config, events)
    except Exception as error:
        events.emit("run", "error", error=type(error).__name__, message=redact(error))
        raise


def _run(ask_model, question, config, events):
    messages = []
    _append(messages, {"role": "system", "content": SYSTEM_PROMPT}, events, 0)
    _append(messages, {"role": "user", "content": question}, events, 0)
    step = 0

    while True:
        if step >= config.max_steps:  # лимит читаем на каждом шаге
            events.emit("run", "max_steps", step=step)
            return RunResult("max_steps", None, step, events.run_id)
        step += 1

        tools = tool_schemas(config.allowed_tools)
        events.emit("model_request", "start", step=step, messages=len(messages), tools=len(tools))
        started = time.monotonic()
        try:
            response = call_with_timeout(
                ask_model, config.model_timeout, messages=list(messages), tools=tools
            )
        except CallTimeout:
            events.emit("model_request", "timeout", step=step,
                        duration=time.monotonic() - started, timeout_s=config.model_timeout)
            raise ModelTimeout(config.model_timeout) from None
        except Exception as error:
            events.emit("model_request", "error", step=step,
                        duration=time.monotonic() - started, error=type(error).__name__)
            raise

        message = response["message"]
        reason = response["finish_reason"]
        calls = message.get("tool_calls") or []
        events.emit("model_response", "ok", step=step, duration=time.monotonic() - started,
                    finish_reason=reason, tool_calls=len(calls))
        if reason not in ("stop", "tool_calls"):
            raise RuntimeError(f"Ответ модели не завершён: {reason}")
        _append(messages, message, events, step)

        if not calls:
            if reason != "stop" or not isinstance(message.get("content"), str):
                raise RuntimeError("Модель не вернула ни вызовов, ни финального текста")
            return RunResult("completed", message["content"], step, events.run_id)

        for call in calls:
            call_id = call.get("id")
            if not isinstance(call_id, str):
                raise RuntimeError("Вызов инструмента без id")
            result = execute_tool(call, config, events, step)
            _append(messages, tool_message(call_id, result), events, step)
