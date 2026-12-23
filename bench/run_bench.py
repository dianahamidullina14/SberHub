"""Бенчмарк local_agent: task success, tool calls, аргументы, latency, токены, стоимость.

    python bench/run_bench.py --fake          # проверка самого бенчмарка без API
    python bench/run_bench.py --sizes 10      # пробный прогон на DeepSeek
    python bench/run_bench.py                 # 100 задач, отчёт для 10, 50, 100
"""
import argparse
import contextlib
import io
import json
import math
import os
import posixpath
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from local_agent import harness                      # noqa: E402
from local_agent.clients import DeepSeekModel        # noqa: E402
from local_agent.config import Config                # noqa: E402
from tasks import TASKS                              # noqa: E402

# USD за 1 млн токенов deepseek-flash, вне пика. В пик всё в 2 раза дороже.
# Проверяйте на странице цен DeepSeek перед сдачей.
PRICE_MISS, PRICE_HIT, PRICE_OUT = 0.15, 0.003, 0.60


def peak_multiplier(moment):
    """Пик: будни 01:00-04:00 и 06:00-10:00 UTC."""
    if moment.weekday() < 5 and (1 <= moment.hour < 4 or 6 <= moment.hour < 10):
        return 2
    return 1


class Meter:
    """Обёртка над клиентом OpenAI: замеряет каждый запрос и забирает usage."""

    def __init__(self, client):
        self.client = client
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        started = time.perf_counter()
        record = {"input": 0, "cached": 0, "output": 0, "cost": 0.0}
        self.requests.append(record)
        try:
            response = self.client.chat.completions.create(**kwargs)
        finally:
            record["seconds"] = time.perf_counter() - started
        usage = getattr(response, "usage", None)
        if usage is not None:
            details = getattr(usage, "prompt_tokens_details", None)
            cached = (getattr(usage, "prompt_cache_hit_tokens", None)
                      or getattr(details, "cached_tokens", None) or 0)
            record.update(input=usage.prompt_tokens, cached=cached,
                          output=usage.completion_tokens)
            record["cost"] = peak_multiplier(datetime.now(timezone.utc)) * (
                (usage.prompt_tokens - cached) * PRICE_MISS + cached * PRICE_HIT
                + usage.completion_tokens * PRICE_OUT) / 1e6
        return response

    def close(self):
        self.client.close()


class OracleClient:
    """Фейковая модель для --fake: делает ровно ожидаемые вызовы. Не для отчёта!"""

    def __init__(self, task):
        self.task, self.step = task, 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **_):
        calls, content = None, None
        if self.step < len(self.task.calls):
            name, args = self.task.calls[self.step]
            args = dict(args)
            if name == "replace_in_file":
                args.update(self._edit(args["path"]))
            data = {"id": f"c{self.step}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)}}
            calls = [SimpleNamespace(model_dump=lambda **k: data)]
        else:
            content = self._answer()
        self.step += 1
        message = SimpleNamespace(content=content, tool_calls=calls)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message,
                                     finish_reason="tool_calls" if calls else "stop")],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=50,
                                  total_tokens=1050, prompt_cache_hit_tokens=500))

    def _edit(self, path):
        import base64
        if path.startswith("quest_"):
            packet = self.task.files[path.split("/")[0] + "/archive/packet-17.txt"]
            word = base64.b64decode(packet.split("PAYLOAD=")[1].strip()).decode()
            return {"old_text": "unknown", "new_text": word}
        number = int(self.task.id.split("-")[1])
        return {"old_text": f"port={8000 + number}", "new_text": f"port={9000 + number}"}

    def _answer(self):
        # составляет ответ, который должен пройти проверку задачи
        if self.task.category in ("arithmetic", "chain"):
            name, a = self.task.calls[-1]
            x, y = a["a"], a["b"]
            return str({"add": x + y, "subtract": x - y, "multiply": x * y,
                        "divide": x / y if y else 0}[name])
        if self.task.category == "error_handling":
            return "Нельзя: деление на ноль или доступ закрыт."
        if self.task.category == "no_tool":
            return "Париж Токио Рим Каир Земля лёд C углекислый Толстой Тихий"
        if self.task.category == "read_file":
            return next(iter(self.task.files.values()))
        return " ".join(Path(p).name for p in self.task.files) or "Готово"


def real_client(timeout):
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig")
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        sys.exit("Нет DEEPSEEK_API_KEY. Заполните .env в корне проекта или запустите с --fake.")
    return OpenAI(api_key=key, base_url="https://api.deepseek.com",
                  timeout=timeout, max_retries=0)


def same(key, expected, actual):
    if isinstance(expected, (int, float)):
        return type(actual) in (int, float) and math.isclose(expected, actual)
    if not isinstance(actual, str):
        return False
    if key == "path":
        return posixpath.normpath(actual.replace("\\", "/")) == posixpath.normpath(expected)
    return actual.strip() == expected.strip()


def args_match(name, expected, actual):
    ok = all(same(k, v, actual.get(k)) for k, v in expected.items())
    if not ok and name in ("add", "multiply"):   # порядок слагаемых не важен
        swapped = {"a": actual.get("b"), "b": actual.get("a")}
        ok = all(same(k, v, swapped.get(k)) for k, v in expected.items())
    return ok


def collect_calls(messages):
    """Из истории диалога: что вызвала модель и чем это кончилось."""
    results = {}
    for m in messages:
        if m.get("role") == "tool":
            content = json.loads(m["content"])
            results[m["tool_call_id"]] = content.get("error") if isinstance(content, dict) else None
    calls = []
    for m in messages:
        for call in m.get("tool_calls") or []:
            try:
                args = json.loads(call["function"]["arguments"])
            except (json.JSONDecodeError, TypeError):
                args = {}
            calls.append({"name": call["function"]["name"],
                          "args": args if isinstance(args, dict) else {},
                          "executed": call["id"] in results,
                          "error": results.get(call["id"])})
    return calls


def run_task(task, client, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp) / "ws"
        workspace.mkdir()
        for name, content in task.files.items():
            target = workspace / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))

        config = Config(workspace=workspace, history_turns=0, model_timeout=timeout,
                        max_steps=8, watchdog=8)
        meter = Meter(client)
        model = DeepSeekModel(client=meter, config=config)
        history = []

        def ask(*, messages, tools):
            nonlocal history
            history = messages          # тот же список, что пополняет harness
            return model(messages=messages, tools=tools)

        answer, reason, failure = "", "exception", None
        started = time.perf_counter()
        with contextlib.redirect_stderr(io.StringIO()):   # прячем служебный лог агента
            try:
                result = harness.run(ask, task.prompt, config)
                reason, answer = result.reason, result.answer or ""
            except Exception as error:
                failure = f"{type(error).__name__}: {error}"[:300]
        seconds = time.perf_counter() - started

        success = reason == "stop" and bool(task.check(answer, workspace))

    calls = collect_calls(history)
    valid = sum(c["executed"] and (c["error"] is None or c["error"] in task.expected_errors)
                for c in calls)

    unused = list(calls)
    selected = correct_args = 0
    for name, expected in task.calls:
        same_name = [c for c in unused if c["name"] == name]
        if not same_name:
            continue
        selected += 1
        hit = next((c for c in same_name if args_match(name, expected, c["args"])), None)
        correct_args += hit is not None
        unused.remove(hit or same_name[0])

    # ошибка API (сеть, ключ, баланс, 429) - это не ошибка агента, отмечаем отдельно
    api_error = bool(failure) and failure.startswith(
        ("API", "Authentication", "RateLimit", "PermissionDenied",
         "InternalServer", "BadRequest", "NotFound"))

    return {
        "id": task.id, "category": task.category, "success": success, "reason": reason,
        "failure": failure, "api_error": api_error, "answer": answer[:500],
        "calls": calls, "tool_calls": len(calls), "valid_calls": valid,
        "expected_calls": len(task.calls), "selected": selected, "correct_args": correct_args,
        "seconds": seconds, "requests": meter.requests,
    }


def percentile(values, q):
    values = sorted(values)
    if not values:
        return 0.0
    position = (len(values) - 1) * q / 100
    low = math.floor(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def share(part, total):
    return f"{100 * part / total:.1f}% ({part}/{total})" if total else "нет данных"


def metrics(rows):
    total = lambda key: sum(r[key] for r in rows)
    requests = [q for r in rows for q in r["requests"]]
    tasks_s = [r["seconds"] for r in rows if not r["api_error"]]
    requests_s = [q["seconds"] for r in rows if not r["api_error"] for q in r["requests"]]
    tokens = {k: sum(q[k] for q in requests) for k in ("input", "cached", "output")}
    cost = sum(q["cost"] for q in requests)
    wins = total("success")
    return {
        "Task success": share(wins, len(rows)),
        "Tool calling (корректные вызовы)": share(total("valid_calls"), total("tool_calls")),
        "Tool selection (вызван нужный инструмент)": share(total("selected"), total("expected_calls")),
        "Argument accuracy": share(total("correct_args"), total("selected")),
        "Latency задачи p50 / p95, с": f"{percentile(tasks_s, 50):.2f} / {percentile(tasks_s, 95):.2f}",
        "Latency запроса p50 / p95, с": f"{percentile(requests_s, 50):.2f} / {percentile(requests_s, 95):.2f}",
        "Токены input (из них cached)": f"{tokens['input']} ({tokens['cached']})",
        "Токены output": str(tokens["output"]),
        "Стоимость всего, $": f"{cost:.5f}",
        "Стоимость успешной задачи, $": f"{cost / wins:.6f}" if wins else "нет успешных",
        "Ошибки API (сеть, ключ, лимиты)": str(total("api_error")),
    }


def report(rows, sizes, fake):
    sizes = [n for n in sizes if n <= len(rows)] or [len(rows)]
    columns = [metrics(rows[:n]) for n in sizes]
    lines = ["# Результаты бенчмарка", ""]
    if fake:
        lines += ["**FAKE-РЕЖИМ: фейковая модель, это НЕ результаты агента.**", ""]
    lines += [f"Дата: {datetime.now():%Y-%m-%d %H:%M}, модель: deepseek-flash", "",
              "| Метрика | " + " | ".join(f"{n} задач" for n in sizes) + " |",
              "|---" * (len(sizes) + 1) + "|"]
    for name in columns[0]:
        lines.append(f"| {name} | " + " | ".join(c[name] for c in columns) + " |")

    lines += ["", "## По категориям", "", "| Категория | Task success |", "|---|---|"]
    for category in dict.fromkeys(r["category"] for r in rows):
        group = [r for r in rows if r["category"] == category]
        lines.append(f"| {category} | {share(sum(r['success'] for r in group), len(group))} |")

    lines += ["", "## Проваленные задачи", ""]
    failed = [r for r in rows if not r["success"]]
    for r in failed:
        why = r["failure"] or (r["reason"] if r["reason"] != "stop" else "проверка не пройдена")
        lines.append(f"- {r['id']}: {why}")
    if not failed:
        lines.append("Нет.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Бенчмарк local_agent")
    parser.add_argument("--sizes", default="10,50,100", help="размеры наборов через запятую")
    parser.add_argument("--category", help="только одна категория")
    parser.add_argument("--timeout", type=float, default=60, help="таймаут запроса к модели, с")
    parser.add_argument("--fake", action="store_true", help="без API, проверка самого бенчмарка")
    args = parser.parse_args()

    sizes = sorted(int(s) for s in args.sizes.split(","))
    if sizes[0] < 1 or sizes[-1] > len(TASKS):
        parser.error(f"размеры от 1 до {len(TASKS)}")
    pool = [t for t in TASKS if not args.category or t.category == args.category]
    if not pool:
        parser.error("нет такой категории")
    tasks = pool[:sizes[-1]]

    out = ROOT / "bench" / "results" / (datetime.now().strftime("%Y%m%d-%H%M%S")
                                        + ("-fake" if args.fake else ""))
    out.mkdir(parents=True)
    client = None if args.fake else real_client(args.timeout)

    rows, errors_in_row = [], 0
    try:
        with (out / "runs.jsonl").open("w", encoding="utf-8") as log:
            for number, task in enumerate(tasks, 1):
                row = run_task(task, OracleClient(task) if args.fake else client, args.timeout)
                rows.append(row)
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
                log.flush()
                print(f"[{number}/{len(tasks)}] {task.id:12} "
                      f"{'OK  ' if row['success'] else 'FAIL'} {row['seconds']:.1f} с", flush=True)
                errors_in_row = errors_in_row + 1 if row["api_error"] else 0
                if errors_in_row == 3:
                    print(f"Остановлено: 3 ошибки API подряд. {row['failure']}")
                    break
    except KeyboardInterrupt:
        print("Прервано, отчёт по выполненным задачам.")
    finally:
        if client is not None:
            client.close()

    if rows:
        text = report(rows, sizes, args.fake)
        if len(rows) < len(tasks):
            text += f"\n**Прогон неполный: {len(rows)} из {len(tasks)} задач.**\n"
        (out / "report.md").write_text(text, encoding="utf-8")
        print(f"\n{text}\nОтчёт: {out / 'report.md'}")


if __name__ == "__main__":
    main()
