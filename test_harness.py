"""Офлайн-проверки на фейковой модели (ключ и сеть не нужны): python -m unittest -v"""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import harness
from config import Config
from timeouts import ModelTimeout
from tools import TOOL_REGISTRY, Tool


def tc(call_id, name, args):
    raw = args if isinstance(args, str) else json.dumps(args)
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": raw}}


def reply(calls=None, text=None):
    message = {"role": "assistant", "content": text}
    if calls:
        message["tool_calls"] = calls
    return {"message": message, "finish_reason": "tool_calls" if calls else "stop"}


class Script:
    def __init__(self, *responses, hook=None):
        self.responses, self.seen, self.hook = list(responses), [], hook

    def __call__(self, *, messages, tools):
        self.seen.append((json.loads(json.dumps(messages)), tools))
        if self.hook:
            self.hook(len(self.seen))
        return self.responses.pop(0) if self.responses else reply([tc(f"c{len(self.seen)}", "add", {"a": 1, "b": 1})])


def tool_content(model, step_index=-1):
    return json.loads(model.seen[step_index][0][-1]["content"])


class Part1(unittest.TestCase):
    def test_single_tool(self):
        m = Script(reply([tc("c1", "add", {"a": 18, "b": 24})]), reply(text="42"))
        r = harness.run(m, "Сложи 18 и 24")
        self.assertEqual((r.status, r.answer, r.steps), ("completed", "42", 2))
        last = m.seen[1][0][-1]
        self.assertEqual((last["role"], last["tool_call_id"], last["content"]), ("tool", "c1", "42"))
        self.assertEqual(m.seen[1][0][2]["tool_calls"][0]["id"], "c1")

    def test_sequence(self):
        m = Script(reply([tc("c1", "add", {"a": 18, "b": 24})]),
                   reply([tc("c2", "divide", {"a": 42, "b": 6})]), reply(text="7"))
        r = harness.run(m, "q")
        self.assertEqual((r.answer, r.steps), ("7", 3))
        self.assertEqual(m.seen[2][0][-1]["content"], "7.0")

    def test_plain_text(self):
        m = Script(reply(text="Привет"))
        self.assertEqual(harness.run(m, "Привет?").answer, "Привет")

    def test_tool_error_goes_to_model(self):
        m = Script(reply([tc("c1", "divide", {"a": 12, "b": 0})]), reply(text="на ноль нельзя"))
        r = harness.run(m, "q")
        self.assertEqual(r.status, "completed")
        self.assertEqual(tool_content(m), {"error": "division_by_zero"})


class Cr1(unittest.TestCase):
    def test_max_steps(self):
        m = Script()  # всегда просит инструмент
        r = harness.run(m, "q", Config(max_steps=3))
        self.assertEqual((r.status, r.answer, r.steps, len(m.seen)), ("max_steps", None, 3, 3))

    def test_exact_limit_success(self):
        m = Script(reply([tc("c1", "add", {"a": 1, "b": 2})]), reply(text="3"))
        self.assertEqual(harness.run(m, "q", Config(max_steps=2)).status, "completed")

    def test_invalid_limit(self):
        for bad in (0, -1, True, 1.5, "3"):
            with self.assertRaises(ValueError):
                Config(max_steps=bad)


class Cr3(unittest.TestCase):
    def call(self, name, args, cfg=None):
        return harness.execute_tool(tc("x", name, args), cfg or Config())

    def test_new_tools(self):
        self.assertEqual(self.call("multiply", {"a": 6, "b": 7}), 42)
        self.assertEqual(self.call("subtraction", {"a": 10, "b": 4}), 6)

    def test_distinct_errors(self):
        self.assertEqual(self.call("multiply", {"a": "6", "b": 7}), {"error": "invalid_arguments"})
        self.assertEqual(self.call("multiply", {"a": True, "b": 7}), {"error": "invalid_arguments"})
        self.assertEqual(self.call("multiply", {"a": 1, "b": 2, "c": 3}), {"error": "invalid_arguments"})
        self.assertEqual(self.call("multiply", "не json"), {"error": "invalid_arguments"})
        self.assertEqual(self.call("power", {"a": 1, "b": 2}), {"error": "unknown_tool"})
        cfg = Config(allowed_tools={"add"})
        self.assertEqual(self.call("multiply", {"a": 1, "b": 2}, cfg), {"error": "tool_not_allowed"})

    def test_overflow(self):
        self.assertEqual(self.call("multiply", {"a": 1e308, "b": 10}), {"error": "non_finite_result"})

    def test_schemas_only_allowed(self):
        m = Script(reply(text="ok"))
        harness.run(m, "q", Config(allowed_tools={"add", "multiply"}))
        names = {t["function"]["name"] for t in m.seen[0][1]}
        self.assertEqual(names, {"add", "multiply"})


class Cr4(unittest.TestCase):
    def test_tool_timeout(self):
        slow = Tool(lambda a, b: time.sleep(2), "slow", {"a": ("number", ""), "b": ("number", "")})
        with mock.patch.dict(TOOL_REGISTRY, {"slow": slow}):
            cfg = Config(tool_timeout=0.1, allowed_tools={"slow"})
            m = Script(reply([tc("c9", "slow", {"a": 1, "b": 2})]), reply(text="долго"))
            r = harness.run(m, "q", cfg)
        self.assertEqual(r.status, "completed")
        last = m.seen[1][0][-1]
        self.assertEqual((last["tool_call_id"], json.loads(last["content"])), ("c9", {"error": "tool_timeout"}))

    def test_model_timeout(self):
        calls = []

        def slow_model(*, messages, tools):
            calls.append(1)
            time.sleep(2)

        with self.assertRaises(ModelTimeout):
            harness.run(slow_model, "q", Config(model_timeout=0.1))
        self.assertEqual(len(calls), 1)  # без повторов


class Cr5(unittest.TestCase):
    def test_runtime_changes(self):
        cfg = Config()

        def hook(n):
            if n == 2:
                cfg.allowed_tools = {"add"}

        m = Script(reply([tc("c1", "add", {"a": 1, "b": 1})]),
                   reply([tc("c2", "multiply", {"a": 2, "b": 3})]), reply(text="x"), hook=hook)
        harness.run(m, "q", cfg)
        self.assertEqual(tool_content(m), {"error": "tool_not_allowed"})

    def test_max_steps_runtime(self):
        cfg = Config(max_steps=10)
        m = Script(hook=lambda n: setattr(cfg, "max_steps", 2) if n == 1 else None)
        self.assertEqual(harness.run(m, "q", cfg).steps, 2)

    def test_from_env(self):
        cfg = Config.from_env({"HARNESS_MAX_STEPS": "2", "HARNESS_TOOLS": "add, divide",
                               "HARNESS_MODEL_TIMEOUT": "3"})
        self.assertEqual((cfg.max_steps, cfg.model_timeout, set(cfg.allowed_tools)), (2, 3.0, {"add", "divide"}))

    def test_validation(self):
        with self.assertRaises(ValueError):
            Config(allowed_tools={"rm"})
        with self.assertRaises(ValueError):
            Config(tool_timeout=0)
        with self.assertRaises(AttributeError):
            Config().typo = 1


class Cr6Cr7(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "ws").mkdir()
        (root / "ws" / "a.txt").write_text("привет", encoding="utf-8")
        (root / "secret.txt").write_text("СЕКРЕТ", encoding="utf-8")
        self.cfg = Config(workspace=root / "ws")
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, path):
        return harness.execute_tool(tc("r1", "read_file", {"path": path}), self.cfg)

    def test_read_ok(self):
        self.assertEqual(self.read("a.txt")["content"], "привет")

    def test_escape_blocked(self):
        for p in ("../secret.txt", str(self.root / "secret.txt"), "sub/../../secret.txt", "../nothing"):
            self.assertEqual(self.read(p), {"error": "path_outside_workspace"}, p)

    def test_symlink_escape(self):
        try:
            os.symlink(self.root / "secret.txt", self.root / "ws" / "link.txt")
        except (OSError, NotImplementedError):
            self.skipTest("симлинки недоступны")
        self.assertEqual(self.read("link.txt"), {"error": "path_outside_workspace"})

    def test_missing(self):
        self.assertEqual(self.read("zzz.txt"), {"error": "file_not_found"})

    def test_error_keeps_call_id_and_no_leak(self):
        m = Script(reply([tc("r7", "read_file", {"path": "../secret.txt"})]), reply(text="нельзя"))
        harness.run(m, "q", self.cfg)
        last = m.seen[1][0][-1]
        self.assertEqual(last["tool_call_id"], "r7")
        self.assertNotIn("СЕКРЕТ", last["content"])


class Cr2(unittest.TestCase):
    def test_log(self):
        os.environ["DEEPSEEK_API_KEY"] = "sk-supersecret123456"
        with self.assertLogs("harness", level="INFO") as cap:
            m = Script(reply([tc("c1", "add", {"a": 1, "b": 2})]), reply(text="3"))
            harness.run(m, "МОЙ ПРИВАТНЫЙ ВОПРОС sk-supersecret123456")
        text = "\n".join(cap.output)
        self.assertNotIn("ПРИВАТНЫЙ", text)
        self.assertNotIn("supersecret", text)
        events = [json.loads(line.split(":", 2)[2]) for line in cap.output]
        self.assertEqual(len({e["run_id"] for e in events}), 1)
        stages = [(e["stage"], e["status"]) for e in events]
        for needed in [("model_request", "start"), ("model_response", "ok"), ("history", "append"),
                       ("tool", "start"), ("tool", "ok")]:
            self.assertIn(needed, stages)
        end = next(e for e in events if e["stage"] == "tool" and e["status"] == "ok")
        self.assertEqual((end["call_id"], end["step"]), ("c1", 1))
        self.assertIn("duration_ms", end)

    def test_error_event(self):
        with self.assertLogs("harness", level="INFO") as cap:
            with self.assertRaises(RuntimeError):
                harness.run(Script({"message": {"role": "assistant", "content": ""}, "finish_reason": "length"}), "q")
        self.assertIn('"stage": "run", "status": "error"', "\n".join(cap.output))


if __name__ == "__main__":
    unittest.main()
