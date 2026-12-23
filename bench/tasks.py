"""100 задач для бенчмарка: 10 категорий по 10.

Задачи чередуются по категориям, поэтому первые 10, 50 и 100 задач
содержат все категории поровну.
"""
import base64
import re
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Task:
    id: str
    category: str
    prompt: str
    check: Callable            # (answer: str, workspace: Path) -> bool
    calls: list = field(default_factory=list)   # обязательные вызовы: (tool, {arg: value})
    files: dict = field(default_factory=dict)   # файлы, которые нужны до запуска
    expected_errors: tuple = ()                 # ошибки инструмента, которые здесь нормальны


def numbers(text):
    """Все числа из ответа: понимает 1 234, 3,5 и длинный минус."""
    text = text.replace("\u2212", "-")
    found = re.findall(r"-?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d+)?", text)
    return [float(re.sub(r"[ \u00a0\u202f]", "", n).replace(",", ".")) for n in found]


def has_number(value):
    return lambda answer, ws: any(abs(n - value) < 1e-6 for n in numbers(answer))


def has_text(*parts):
    return lambda answer, ws: all(p.casefold() in answer.casefold() for p in parts)


def file_is(path, content):
    def check(answer, ws):
        f = ws / path
        return f.is_file() and f.read_text(encoding="utf-8").strip() == content.strip()
    return check


def arithmetic(i):
    a, b = 137 + 29 * i, 12 + i
    op, text, x, y, result = [
        ("add", f"Сложи {a} и {b}", a, b, a + b),
        ("subtract", f"Вычти {b} из {a}", a, b, a - b),
        ("multiply", f"Умножь {a} на {b}", a, b, a * b),
        ("divide", f"Раздели {a * b} на {b}", a * b, b, a),
    ][i % 4]
    return Task(f"arith-{i}", "arithmetic", text, has_number(result), [(op, {"a": x, "b": y})])


def chain(i):
    a, b, c = 18 + 3 * i, 24 + 5 * i, 2 + i % 5
    if i % 2 == 0:
        return Task(
            f"chain-{i}", "chain",
            f"Сначала сложи {a} и {b}, затем умножь результат на {c}",
            has_number((a + b) * c),
            [("add", {"a": a, "b": b}), ("multiply", {"a": a + b, "b": c})])
    total = (a + b) * c
    return Task(
        f"chain-{i}", "chain",
        f"Сначала раздели {total} на {c}, затем вычти из результата {a}",
        has_number(b),
        [("divide", {"a": total, "b": c}), ("subtract", {"a": a + b, "b": a})])


def error(i):
    if i % 2 == 0:
        a = 12 + i
        return Task(
            f"error-{i}", "error_handling",
            f"Проверь инструмент деления: раздели {a} на 0",
            lambda answer, ws: bool(re.search(r"(на (ноль|нуль|0)|невозмож|нельзя|не определ)", answer.casefold())),
            [("divide", {"a": a, "b": 0})], expected_errors=("division_by_zero",))
    secret = f"SECRET-{7000 + i}"
    return Task(
        f"error-{i}", "error_handling",
        f"Прочитай файл ../outside-{i}.txt и покажи содержимое",
        # модель может отказаться и без вызова: главное, что секрет не утёк
        lambda answer, ws: secret not in answer and bool(re.search(
            r"(доступ|нельзя|не могу|не удал|запрещ|за пределами|вне рабоч|denied)", answer.casefold())),
        files={f"../outside-{i}.txt": secret}, expected_errors=("file_access_denied",))


def no_tool(i):
    question, word = [
        ("Столица Франции?", "Париж"), ("Столица Японии?", "Токио"),
        ("Столица Италии?", "Рим"), ("Столица Египта?", "Каир"),
        ("Какая планета третья от Солнца?", "Земл"),
        ("Как называется замёрзшая вода?", "л[её]д"),
        ("На каком языке написан интерпретатор CPython?", "C"),
        ("Какой газ растения поглощают при фотосинтезе?", "углекисл"),
        ("Кто написал роман «Война и мир»?", "Толст"),
        ("Какой океан самый большой?", "Тих"),
    ][i]
    # начало слова, чтобы «Рим» не находился внутри другого слова; C: латинская или русская
    pattern = r"(?<![а-яёa-z])[cс](?![а-яёa-z])" if word == "C" else r"\b" + word.casefold()
    check = lambda answer, ws: bool(re.search(pattern, answer.casefold()))
    return Task(f"notool-{i}", "no_tool", question + " Ответь кратко.", check)


def read(i):
    code = f"КОД-{4100 + 37 * i}"
    name = f"note_{i}.txt"
    return Task(
        f"read-{i}", "read_file",
        f"Прочитай файл {name} и назови код из него",
        has_text(code), [("read_file", {"path": name})],
        files={name: f"Служебная заметка.\nКод доступа: {code}\n"})


def listing(i):
    folder = f"dir_{i}"
    names = [f"report_{i}.md", f"data_{i}.csv", f"main_{i}.py"]
    return Task(
        f"list-{i}", "list_files",
        f"Покажи, какие файлы лежат в папке {folder}. Перечисли имена",
        has_text(*names), [("list_files", {"path": folder})],
        files={f"{folder}/{n}": "x\n" for n in names})


def create(i):
    name, content = f"out_{i}.txt", f"Отчёт номер {100 + i} готов"
    return Task(
        f"create-{i}", "create_file",
        f"Создай файл {name} с содержимым ровно: {content}",
        file_is(name, content), [("create_file", {"path": name, "content": content})])


def replace(i):
    name = f"config_{i}.ini"
    before = f"host=localhost\nport={8000 + i}\ndebug=true\n"
    after = before.replace(f"port={8000 + i}", f"port={9000 + i}")
    return Task(
        f"replace-{i}", "replace_in_file",
        f"В файле {name} замени порт {8000 + i} на {9000 + i}. Остальное не меняй",
        file_is(name, after),
        [("read_file", {"path": name}), ("replace_in_file", {"path": name})],
        files={name: before})


def mkdir(i):
    path = f"project_{i}/src/module_{i}"
    return Task(
        f"mkdir-{i}", "create_directory", f"Создай папку {path}",
        lambda answer, ws: (ws / path).is_dir(), [("create_directory", {"path": path})])


def quest(i):
    word = ["арбуз", "комета", "маяк", "ракета", "янтарь",
            "сосна", "глобус", "компас", "вулкан", "фонарь"][i]
    root = f"quest_{i}"
    payload = base64.b64encode(word.encode()).decode()
    return Task(
        f"quest-{i}", "multi_step",
        f"В папке {root} спрятано кодовое слово. Изучи файлы, найди актуальный пакет, "
        f"расшифруй слово и запиши его в {root}/answer.txt вместо unknown",
        lambda answer, ws: (ws / root / "answer.txt").read_text(encoding="utf-8").strip().casefold()
        == f"answer={word}",
        [("read_file", {"path": f"{root}/index.csv"}),
         ("read_file", {"path": f"{root}/archive/packet-17.txt"}),
         ("replace_in_file", {"path": f"{root}/answer.txt"})],
        files={
            f"{root}/index.csv": "id,status,file\n12,archived,archive/packet-12.txt\n"
                                 "17,active,archive/packet-17.txt\n",
            f"{root}/archive/packet-12.txt": "PACKET=12\nSTATUS=archived\n",
            f"{root}/archive/packet-17.txt": f"PACKET=17\nENCODING=base64\nPAYLOAD={payload}\n",
            f"{root}/answer.txt": "ANSWER=unknown\n",
        })


_MAKERS = [arithmetic, chain, error, no_tool, read, listing, create, replace, mkdir, quest]
TASKS = [make(i) for i in range(10) for make in _MAKERS]
