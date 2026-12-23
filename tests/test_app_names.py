"""Tests for which app a name opens.

On 2026-12-23 the owner asked for the Claude app. It came to the front, and a pane of it showed Lurch's own settings
page, so the model was told that Lurch's window was in front and said that opening Claude gives Lurch.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

PAGE = [("R1", "group", "Lurch controls"), ("R2", "group", "Lurch messages"), ("R3", "button", "Go")]


class OpenTests(Base):
    def setUp(self):
        super().setUp()
        self.backend.open = {"Notes": 1, "Lurch": 1, "Claude": 1}
        self.backend.installed = ["Claude Code URL Handler", "Claude Science", "Claude", "Lurch", "Google Chrome",
                                  "Visual Studio Code"]
        self.backend.SCREENS = {**self.backend.SCREENS, "Claude": [("C1", "button", "New chat")]}

    def go(self, *script):
        self.model.script = [*script, say("ok")]
        self.engine.start("do it")
        self.wait_done()
        return self.last_tool_results()

    def opened(self):
        return [args["name"] for tool, args in self.backend.calls if tool == "open_app"]

    def test_claude_is_the_claude_app_while_lurch_runs_a_program_called_claude(self):
        program = Path(self.tmp) / "claude"
        program.write_text("#!/bin/sh\nexec sleep 60\n")
        program.chmod(0o700)
        child = subprocess.Popen([str(program)])                  # as the `claude` program that answers
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        for said in ("Claude", "claude", "Claude.app"):
            self.backend.calls = []
            told = self.go(call("open_app", name=said))[0]
            self.assertEqual((self.opened(), self.backend.app), (["Claude"], "Claude"))
            self.assertIn("Frontmost app: Claude", told)
        self.backend.calls = []
        told = self.go(call("open_app", name="Lurch"))[0]
        self.assertEqual((self.opened(), self.backend.app), (["Lurch"], "Lurch"))
        self.assertIn(tv.OWN_WINDOW_TEXT, told)

    def test_an_app_with_lurchs_page_in_a_pane_is_still_called_by_its_own_name(self):
        self.backend.SCREENS["Claude"] = [("C1", "button", "New chat"), *PAGE]
        told = self.go(call("open_app", name="Claude"), call("click", on="R3", label="Go"), call("hotkey", keys="cmd,n"))
        self.assertIn("Claude is in front, and a part of its window shows Lurch's own page.", told[0])
        self.assertIn("cmd,n for a new window or chat", told[0])
        self.assertNotIn("Lurch's own window", json.dumps(told))
        self.assertEqual([tool for tool, _ in self.backend.calls], ["open_app", "hotkey"])      # its Go is never pressed

    def test_when_lurch_stays_in_front_the_model_is_told_to_open_the_app_again(self):
        act = self.backend.act

        def stays(tool, args):
            done = act(tool, args)
            self.backend.app = "Lurch"
            return done
        self.backend.act = stays
        told = self.go(call("open_app", name="Claude"))[0]
        self.assertIn("Lurch's own window came to the front instead of Claude", told)

    def test_when_2_apps_fit_both_are_named_and_nothing_opens(self):
        self.backend.installed = ["Claude Science", "Claude Notes"]
        self.backend.open = {"Notes": 1, "Lurch": 1}
        told = self.go(call("open_app", name="Claude"))[0]
        self.assertIn("2 apps fit the name Claude: Claude Science, Claude Notes.", told)
        self.assertEqual((self.opened(), self.run_lines()[-1]["tool_errors"]), ([], 0))

    def test_of_2_that_fit_the_open_one_is_meant(self):
        self.backend.open["Visual Studio Code"] = 1
        self.go(call("open_app", name="Code"))
        self.assertEqual(self.opened(), ["Visual Studio Code"])


class NameTests(unittest.TestCase):
    def test_only_its_own_name_gives_lurch(self):
        self.assertEqual(tv.apps_named("Lurch", ["Claude", "Lurch"]), ["Lurch"])
        self.assertEqual(tv.find_app("Lurch", ["Claude", "Lurch"]), "Lurch")
        for said in ("Claude", "lerch", "Lurk", "church", "launch"):
            self.assertNotEqual(tv.find_app(said, ["Claude", "Lurch"]), "Lurch", said)
            self.assertNotIn("Lurch", tv.apps_named(said, ["Claude", "Lurch"]), said)

    def test_the_name_that_is_exactly_right_wins(self):
        apps = ["Claude Science", "claude", "Claude", "Google Chrome"]
        self.assertEqual(tv.apps_named("Claude", apps), ["Claude"])
        self.assertEqual(tv.apps_named("Chrome", apps), ["Google Chrome"])
        self.assertEqual(tv.apps_named("Safari", apps), [])
        self.assertEqual(tv.apps_named("", apps), [])


if __name__ == "__main__":
    unittest.main()
