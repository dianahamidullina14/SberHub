"""Инструменты, их описания для модели и проверка входных данных."""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

MAX_FILE_BYTES = 64 * 1024


class ToolError(Exception):
    """Контролируемая ошибка инструмента: code уйдёт модели как {"error": code}."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def add(a, b):
    return a + b


def subtraction(a, b):
    return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    return a / b


def read_file(config, path):
    workspace = Path(config.workspace).resolve()
    if "\x00" in path:
        raise ToolError("invalid_path")
    # resolve() убирает "..", делает путь абсолютным и раскрывает симлинки.
    # Абсолютный path тоже попадёт сюда: workspace / "/etc/x" == "/etc/x".
    target = (workspace / path).resolve()
    # Граница проверяется ДО exists(): иначе по ответу можно узнать,
    # существует ли файл вне workspace.
    if not target.is_relative_to(workspace):
        raise ToolError("path_outside_workspace")
    if not target.exists():
        raise ToolError("file_not_found")
    if not target.is_file():
        raise ToolError("not_a_file")
    with target.open("rb") as f:
        data = f.read(MAX_FILE_BYTES + 1)
    return {
        "path": path,
        "content": data[:MAX_FILE_BYTES].decode("utf-8", errors="replace"),
        "truncated": len(data) > MAX_FILE_BYTES,
    }


@dataclass(frozen=True)
class Tool:
    func: Callable
    description: str
    params: dict  # имя -> (тип "number"/"string", описание)
    needs_config: bool = False


_NUMBERS = {"a": ("number", "Первое число"), "b": ("number", "Второе число")}

TOOL_REGISTRY = {
    "add": Tool(add, "Сложить два числа a и b.", _NUMBERS),
    "subtraction": Tool(subtraction, "Вычесть b из a.", _NUMBERS),
    "multiply": Tool(multiply, "Умножить a на b.", _NUMBERS),
    "divide": Tool(divide, "Разделить a на b. При b=0 инструмент выдаёт ошибку.", _NUMBERS),
    "read_file": Tool(
        read_file,
        "Прочитать текстовый файл из рабочей папки workspace. Путь относительный.",
        {"path": ("string", "Путь к файлу внутри workspace")},
        needs_config=True,
    ),
}


def tool_schemas(allowed):
    """Описания только для разрешённых инструментов."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        p: {"type": kind, "description": text}
                        for p, (kind, text) in tool.params.items()
                    },
                    "required": list(tool.params),
                    "additionalProperties": False,
                },
            },
        }
        for name, tool in TOOL_REGISTRY.items()
        if name in allowed
    ]


def parse_arguments(raw, tool):
    """JSON-строка -> словарь с ровно теми полями и типами, что описаны у инструмента."""
    if not isinstance(raw, str):
        raise ValueError("arguments должен быть JSON-строкой")
    args = json.loads(raw)
    if not isinstance(args, dict) or set(args) != set(tool.params):
        raise ValueError("Неверный набор полей")
    for name, value in args.items():
        kind = tool.params[name][0]
        if kind == "number":
            if type(value) not in (int, float):
                raise ValueError("Нужно число, не строка и не bool")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("Нужно конечное число")
        elif not isinstance(value, str):
            raise ValueError("Нужна строка")
    return args
