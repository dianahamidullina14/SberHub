import json, tempfile, unittest
from pathlib import Path
from local_agent import transcript
from local_agent.config import Config
from local_agent.tools import dispatch_tool


class Week3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg = Config(workspace=self.root, log_events=False)
        (self.root / "a.txt").write_text("x x STAGE=old")

    def call(self, name, **args):
        return dispatch_tool(name, json.dumps(args), config=self.cfg)

    def test_replace(self):
        for old in ("нет", "x"):
            self.assertFalse(self.call("replace_in_file", path="a.txt", old_text=old, new_text="y")["ok"])
        self.assertTrue(self.call("replace_in_file", path="a.txt", old_text="old", new_text="new")["ok"])
        self.assertEqual((self.root / "a.txt").read_text(), "x x STAGE=new")

    def test_outside(self):
        for path in ("..", str(self.root.parent)):
            self.assertFalse(self.call("list_files", path=path)["ok"])

    def test_limit(self):
        (self.root / "b").write_text("")
        self.assertTrue(self.call("list_files", limit=1)["value"]["truncated"])

    def test_log(self):
        transcript.LOG_DIR = self.root / "logs"
        reply = {"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop", "usage": 5}
        log = transcript.Transcript(lambda **_: reply, self.root)
        log(messages=[{"role": "user", "content": "q"}], tools=[])
        self.assertEqual(log.tokens, 5)
        self.assertEqual(len(log.path.read_text(encoding="utf-8").splitlines()), 3)
