"""Единая конфигурация. Значения можно менять на ходу, harness читает её на каждом шаге."""

import math
import os
from dataclasses import dataclass
from pathlib import Path

from tools import TOOL_REGISTRY

DEFAULT_WORKSPACE = Path(__file__).resolve().parent / "workspace"


def _max_steps(value):
    if type(value) is not int or value < 1:
        raise ValueError("max_steps должен быть положительным целым")
    return value


def _seconds(name):
    def check(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} должен быть положительным конечным числом секунд")
        return float(value)
    return check


def _tools(value):
    if isinstance(value, str):
        raise ValueError("allowed_tools должен быть набором имён, не строкой")
    names = frozenset(value)
    unknown = names - set(TOOL_REGISTRY)
    if unknown:
        raise ValueError(f"Неизвестные инструменты: {sorted(unknown)}")
    return names


_CHECKS = {
    "max_steps": _max_steps,
    "model_timeout": _seconds("model_timeout"),
    "tool_timeout": _seconds("tool_timeout"),
    "allowed_tools": _tools,
    "workspace": lambda value: Path(value).expanduser().resolve(),
}


@dataclass
class Config:
    max_steps: int = 6
    model_timeout: float = 15.0  # меньше клиентского timeout=20 в clients.py
    tool_timeout: float = 5.0
    allowed_tools: frozenset = frozenset(TOOL_REGISTRY)
    workspace: Path = DEFAULT_WORKSPACE

    def __setattr__(self, name, value):
        check = _CHECKS.get(name)
        if check is None:
            raise AttributeError(f"Неизвестная настройка: {name}")
        object.__setattr__(self, name, check(value))

    @classmethod
    def from_env(cls, env=None):
        """Настройки из переменных HARNESS_* (удобно для ручной проверки из терминала)."""
        env = os.environ if env is None else env
        kwargs = {}
        if env.get("HARNESS_MAX_STEPS"):
            kwargs["max_steps"] = int(env["HARNESS_MAX_STEPS"])
        if env.get("HARNESS_MODEL_TIMEOUT"):
            kwargs["model_timeout"] = float(env["HARNESS_MODEL_TIMEOUT"])
        if env.get("HARNESS_TOOL_TIMEOUT"):
            kwargs["tool_timeout"] = float(env["HARNESS_TOOL_TIMEOUT"])
        if env.get("HARNESS_TOOLS"):
            kwargs["allowed_tools"] = [t.strip() for t in env["HARNESS_TOOLS"].split(",") if t.strip()]
        if env.get("HARNESS_WORKSPACE"):
            kwargs["workspace"] = env["HARNESS_WORKSPACE"]
        return cls(**kwargs)
