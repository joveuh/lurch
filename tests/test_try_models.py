"""tools/try_models.py, run from start to finish against a stand-in model server: python3 -m unittest tests.test_try_models

It starts the real test programs on their pretend screens, so it takes about 3 minutes. No model and no key of
anybody's is used.
"""
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
from test_lurch import FakeModelServer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import try_models  # noqa: E402

KEY = "key-of-the-stand-in-server-7351"
WEB = os.environ.get("LURCH_WEBTEST", "")
# a program in a terminal of its own, so that it can ask for a word and a hidden key, and be stopped with Control+C
TERMINAL = ("import fcntl, os, sys, termios; fcntl.ioctl(0, getattr(termios, 'TIOCSCTTY', 0x20007461), 0); "
            "os.execv(sys.argv[1], sys.argv[1:])")


class Models(FakeModelServer):
    """A stand-in oMLX that asks for its key on every request, loads and unloads, and has a model that hangs."""

    def __init__(self, models=("good-model",), need_key=None):
        super().__init__(models=models, need_key=need_key)
        self.loaded, self.unloaded, self.refused = set(), [], 0
        self.hanging, self.release = threading.Event(), threading.Event()
        self.responder = self.answer
        outer = self

        class Handler(self.server.RequestHandlerClass):
            def do_GET(self):
                if self.path == "/v1/models/status" and outer.allowed(self):
                    return self._send(200, {"models": [{"id": m, "loaded": m in outer.loaded} for m in outer.models]})
                super().do_GET()

            def do_POST(self):
                if not outer.allowed(self):
                    self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    return self._send(401, {"error": "key"})
                if self.path.startswith("/v1/models/"):
                    self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    name, what = self.path.split("/")[3:5]
                    if what == "load":
                        outer.loaded.add(name)
                    else:
                        outer.loaded.discard(name)
                        outer.unloaded.append(name)
                    return self._send(200, {"status": "ok"})
                super().do_POST()

        self.server.RequestHandlerClass = Handler

    def allowed(self, request) -> bool:
        good = not self.need_key or request.headers.get("Authorization") == f"Bearer {self.need_key}"
        self.refused += not good
        return good

    def answer(self, body):
        if body["model"] == "slow-model" and body.get("tools"):
            self.hanging.set()
            self.release.wait(120)
        return {"role": "assistant", "content": "144"}         # right for the first short task, wrong for the rest

    def close(self):
        self.release.set()
        super().close()


class TryModelsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tv-try-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = self.tmp / "results" / "runs.jsonl"
        self.scratch = self.tmp / "scratch"
        self.settings = self.tmp / "home" / "lurch"
        for folder in (self.scratch, self.settings, self.tmp / "models" / "someone" / "good-model"):
            folder.mkdir(parents=True)
        with open(self.tmp / "models" / "someone" / "good-model" / "weights", "wb") as fh:
            fh.truncate(200_000_000)                        # 200 MB long, and it takes no room on the disk

    def server(self, models=("good-model",), need_key=None):
        fake = Models(models, need_key)
        self.addCleanup(fake.close)
        return fake

    def command(self, *args):
        return [sys.executable, str(ROOT / "tools" / "try_models.py"), "--out", str(self.out), "--no-wait",
                "--models-dir", str(self.tmp / "models"), *args]

    def env(self):
        return {**os.environ, "TMPDIR": str(self.scratch), "HOME": str(self.tmp / "home"),
                "LURCH_HOME": str(self.settings)}

    def run_it(self, *args):
        done = subprocess.run(self.command(*args), env=self.env(), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=300)
        return done.returncode, done.stdout + done.stderr

    def in_a_terminal(self, args, replies, stop_when=None):
        """Run it in a terminal and type each reply after its prompt. With `stop_when`, press Control+C then."""
        ours, theirs = os.openpty()
        proc = subprocess.Popen([sys.executable, "-c", TERMINAL, *self.command(*args)], stdin=theirs, stdout=theirs,
                                stderr=theirs, env=self.env(), start_new_session=True)
        os.close(theirs)
        seen, replies, end, stopped = b"", list(replies), time.time() + 240, False
        try:
            while time.time() < end:
                if select.select([ours], [], [], 0.1)[0]:
                    try:
                        chunk = os.read(ours, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    seen += chunk
                if replies and replies[0][0].encode() in seen:
                    os.write(ours, (replies.pop(0)[1] + "\n").encode())
                if stop_when and not stopped and stop_when.is_set():
                    os.write(ours, b"\x03")
                    stopped = True
            return proc.wait(30), seen.decode(errors="replace")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            os.close(ours)

    def lines(self, kind="task"):
        return [r for r in try_models.read_results(self.out) if r["kind"] == kind]

    def files_with_the_key(self):
        return [str(f.relative_to(self.tmp)) for f in self.tmp.rglob("*")
                if f.is_file() and f.stat().st_size < 10_000_000 and KEY.encode() in f.read_bytes()]

    def test_from_start_to_finish_and_then_resumed(self):
        fake = self.server()
        parts = ["talk", "memory", "short"]
        args = ["--model", "good-model", "--model", "absent-model", "--url", fake.url, "--no-key", "--first", "1"]
        if WEB and Path(WEB, "node_modules", "jsdom").exists() and shutil.which("node"):
            parts.append("whole")
            args += ["--packages", WEB]
        else:
            args += [a for part in parts for a in ("--part", part)]
        code, out = self.run_it(*args)
        self.assertEqual(code, 0, out)
        self.assertIn("absent-model: oMLX doesn't serve it", out)
        tasks = {t["part"]: t for t in self.lines()}
        self.assertEqual(sorted(tasks), sorted(parts), out)
        self.assertTrue(tasks["short"]["ok"], tasks["short"])
        self.assertFalse(tasks["talk"]["ok"])                  # the stand-in takes no step
        self.assertEqual({t["mistake"] for t in tasks.values() if not t["ok"]}, {"wrong"},
                         {part: t["what"] for part, t in tasks.items()})
        self.assertGreater(tasks["short"]["memory_gb"], 0)
        self.assertGreater(tasks["short"]["free_gb"], 0)
        self.assertIn("good-model", fake.unloaded)
        table = self.out.with_suffix(".md").read_text()
        row = next(line for line in table.splitlines() if line.startswith("| good-model "))
        self.assertIn("| 0.2 GB |", row)
        self.assertIn("| 1 of 1 |", row)
        self.assertIn("oMLX doesn't serve it", table)
        self.assertIn("## Each failed task", table)

        code, out = self.run_it(*args)
        self.assertEqual(code, 2, out)
        self.assertIn("Add --resume", out)
        asked = len(fake.requests)
        code, out = self.run_it(*args, "--resume")
        self.assertEqual(code, 0, out)
        self.assertIn("every task already has a result", out)
        self.assertEqual(len(fake.requests), asked)
        code, out = self.run_it("--model", "good-model", "--url", fake.url, "--no-key", "--part", "short",
                                "--first", "2", "--resume")
        self.assertEqual(code, 0, out)
        self.assertIn("1 of 1, short tasks, 1 look, pass 1", out)          # only the task that had no result
        self.assertEqual(len(self.lines()), len(parts) + 1)

    def test_a_model_that_hangs_is_left_after_3_tasks(self):
        fake = self.server(("slow-model", "good-model"))
        code, out = self.run_it("--model", "slow-model", "--model", "good-model", "--url", fake.url, "--no-key",
                                "--part", "short", "--first", "4", "--limit", "20")      # a task takes about 5
        self.assertEqual(code, 0, out)
        slow = [t for t in self.lines() if t["model"] == "slow-model"]
        self.assertEqual([(t["ok"], t["timed_out"]) for t in slow], [(False, True)] * 3, out)
        self.assertIn("the other 1 are not tried", out)
        self.assertEqual(len([t for t in self.lines() if t["model"] == "good-model"]), 4, out)
        table = self.out.with_suffix(".md").read_text()
        row = next(line for line in table.splitlines() if line.startswith("| slow-model "))
        self.assertIn("0 of 3, 1 not tried", row)
        self.assertIn("ran out of time 3 times", row)

    def test_the_saved_key_needs_a_terminal_and_a_yes_and_a_refused_one_is_asked_for(self):
        fake = self.server(need_key=KEY)
        saved = self.settings / "settings.json"
        saved.write_text(json.dumps({"omlx_url": fake.url, "omlx_key": "an-old-key"}))
        args = ["--model", "good-model", "--part", "short", "--first", "1"]
        code, out = self.run_it(*args)
        self.assertNotEqual(code, 0)
        self.assertIn("runs only from a terminal", out)
        code, out = self.in_a_terminal(args, [("Type yes", "no")])
        self.assertIn("Nothing was run.", out)
        self.assertNotEqual(code, 0)
        self.assertEqual((fake.requests, fake.refused), ([], 0))
        code, out = self.in_a_terminal(args, [("Type yes", "YES"), ("Paste the key", KEY)])
        self.assertEqual(code, 0, out)
        self.assertIn("the oMLX address and key saved in Lurch's settings", out)
        self.assertNotIn(KEY, out)
        self.assertTrue(self.lines()[0]["ok"], out)          # the scratch Lurch got the key, or it could not answer
        self.assertEqual(self.files_with_the_key(), [])
        self.assertEqual(list(self.scratch.glob("lurch-try-*")), [])

    def test_a_server_that_wants_a_key_gets_it_from_a_hidden_prompt(self):
        fake = self.server(need_key=KEY)
        args = ["--model", "good-model", "--url", fake.url, "--no-key", "--part", "short", "--first", "1"]
        code, out = self.run_it(*args)
        self.assertNotEqual(code, 0)
        self.assertIn("asks for a key", out)
        code, out = self.in_a_terminal(args, [("Paste the key", KEY)])
        self.assertEqual(code, 0, out)
        self.assertNotIn(KEY, out)
        self.assertTrue(self.lines()[0]["ok"], out)
        self.assertEqual(self.files_with_the_key(), [])

    def test_control_c_leaves_no_key_and_no_program_behind(self):
        fake = self.server(("slow-model",), need_key=KEY)
        (self.settings / "settings.json").write_text(json.dumps({"omlx_url": fake.url, "omlx_key": KEY}))
        code, out = self.in_a_terminal(["--model", "slow-model", "--part", "short"], [("Type yes", "yes")],
                                       stop_when=fake.hanging)
        self.assertEqual(code, 130, out)
        self.assertIn("Run the same command with --resume", out)
        self.assertEqual(self.files_with_the_key(), ["home/lurch/settings.json"])       # where the owner saved it
        self.assertEqual(list(self.scratch.glob("lurch-try-*")), [])
        time.sleep(0.5)
        left = [command for _, _, command in try_models.processes() if str(self.scratch) in command]
        self.assertEqual(left, [])

    def test_it_waits_for_another_test_run_and_not_for_a_shell_that_waits(self):
        python = "/opt/homebrew/bin/Python"
        table = [(1, 0, "launchd"), (10, 1, f"{python} -m unittest discover -s tests"), (11, 10, f"{python} tools/try_models.py"),
                 (12, 11, f"{python} tests/talk_bench.py --case 1"), (20, 1, f"{python} tests/talk_bench.py --all"),
                 (21, 1, "bash /x/release/hunt-races.sh /x /y"), (22, 1, "/bin/bash -c until ! pgrep -f 'hunt-races.sh|talk_bench.py'; do sleep 9; done"),
                 (23, 1, f"{python} /x/run-tests.py"), (24, 1, "vim tests/whole_tasks.py")]
        self.assertEqual(try_models.other_test_runs(table, 11),
                         [f"{python} tests/talk_bench.py --all", "bash /x/release/hunt-races.sh /x /y", f"{python} /x/run-tests.py"])


class ShortTasksTests(unittest.TestCase):
    def test_the_short_tasks_start_the_claude_program_they_were_given(self):
        with tempfile.TemporaryDirectory() as made:
            fake, called = Path(made) / "my-claude", Path(made) / "called"
            fake.write_text(f'#!/bin/sh\necho "$HOME" > "{called}"\nexit 1\n')
            fake.chmod(0o755)
            run = subprocess.run([sys.executable, str(ROOT / "tools" / "claude_bench.py"), "--model", "sonnet",
                                  "--task", "no look", "--speaking", "0.5", "--rest", "0", "--claude", str(fake),
                                  "--port", str(try_models.free_port())], capture_output=True, text=True, timeout=90)
            self.assertTrue(called.exists(), run.stdout + run.stderr)
            self.assertEqual(called.read_text().strip(), str(Path.home()))        # where its sign-in is


if __name__ == "__main__":
    unittest.main()
