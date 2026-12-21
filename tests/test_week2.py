import json, tempfile, unittest
from pathlib import Path
from local_agent import harness
from local_agent.config import Config
from local_agent.tools import dispatch_tool


def model(seen):
    def ask(*, messages, tools):
        seen.append(list(messages))
        return {"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}
    return ask


class Week2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg = Config(workspace=self.root, log_events=False)

    def call(self, name, **args):
        return dispatch_tool(name, json.dumps(args), config=self.cfg)

    def test_create_file(self):
        self.assertTrue(self.call("create_file", path="a.txt", content="1")["ok"])
        self.assertEqual(self.call("create_file", path="a.txt", content="2")["error"], "file_already_exists")
        self.assertEqual((self.root / "a.txt").read_text(), "1")

    def test_create_directory(self):
        self.assertTrue(self.call("create_directory", path="creating/dir/in/dir")["value"]["created"])
        self.assertTrue(self.call("create_directory", path="creating/dir/in/dir")["value"]["already_existed"])

    def test_protected(self):
        for path in (".env", ".kerman/history.jsonl", ".KERMAN/x", "../x"):
            self.assertFalse(self.call("create_file", path=path, content="x")["ok"], path)
            self.assertFalse(self.call("create_directory", path=path)["ok"], path)
        harness.run(model([]), "secret", self.cfg)
        self.assertFalse(self.call("read_file", path=".kerman/history.jsonl")["ok"])

    def test_memory(self):
        self.cfg.history_turns = 2
        for q in ("q1", "q2", "q3"):
            harness.run(model([]), q, self.cfg)
        seen = []
        harness.run(model(seen), "q4", self.cfg)
        self.assertEqual([m["content"] for m in seen[0] if m["role"] == "user"], ["q2", "q3", "q4"])
        with tempfile.TemporaryDirectory() as other:
            seen = []
            harness.run(model(seen), "new", Config(workspace=other, log_events=False))
            self.assertEqual(len(seen[0]), 2)


if __name__ == "__main__":
    unittest.main()
