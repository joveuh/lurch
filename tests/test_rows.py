"""Tests for the tool `steps`: several steps out of 1 answer of the model, each checked like a step that comes by itself.

A row has to stop at the first step that fails, that needs the owner's Go, or that no longer fits the screen.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402
from pretend_screen import PretendMac  # noqa: E402

FIELD = {"tool": "click", "on": "T1", "label": "Address and search bar"}
MAIL = {"tool": "click", "on": "T2", "label": "Email"}


class Rows(Base):
    def setUp(self):
        super().setUp()
        self.settings.data["steps_in_a_row"] = True
        self.mac = self.engine.backend
        self.mac.app = "Safari"
        self.mac.values = {"T2": ""}                # so what is typed there shows there
        self.run_ = self.begin()
        self.tool("see")

    def begin(self):
        run = tv.Run("fill it in", "page", "Claude", self.settings)
        run.state = "running"
        self.hub.run = run
        return run

    def tool(self, name, **args):
        return self.engine.tools.execute(self.run_, name, args)

    def row(self, *steps):
        return self.tool("steps", steps=list(steps))

    def done(self):
        return [name for name, _ in self.mac.calls]

    def test_all_of_it_is_done_and_each_step_is_written_down(self):
        with mock.patch.object(self.mac, "see", wraps=self.mac.see) as looks:
            out = self.row(MAIL, {"tool": "type_text", "text": "jane"}, {"tool": "press", "key": "tab"})
        self.assertEqual(looks.call_count, 3)                           # 1 after every step
        self.assertTrue(out["text"].startswith("All 3 steps are done.\n1. click: Done"), out["text"])
        self.assertEqual(self.done(), ["click", "type_text", "press"])
        self.assertEqual((self.run_.actions, [step["tool"] for step in self.run_.steps]), (3, self.done()))
        self.assertEqual([name for name, _ in self.run_.tool_times][-3:], self.done())
        self.assertEqual(out["text"].count("The screen now:"), 1)

    def test_a_step_that_needs_a_go_is_never_asked_for_in_a_row(self):
        self.mac.app = "Notes"
        self.tool("see")
        out = self.row({"tool": "click", "on": "B1", "label": "New Note"}, {"tool": "click", "on": "B2", "label": "Send"},
                       {"tool": "press", "key": "tab"})
        self.assertIn("The row stopped after 1 of 3 steps", out["text"])
        self.assertIn("waits for the owner's yes", out["text"])
        self.assertEqual((self.done(), self.cards("confirm")), (["click"], []))

    def test_a_password_is_refused_in_a_row_too(self):
        out = self.row({"tool": "click", "on": "T3", "label": "Password"}, {"tool": "type_text", "text": "hunter2"},
                       {"tool": "press", "key": "return"})
        self.assertNotIn("type_text", self.done())
        self.assertNotIn("press", self.done())
        self.assertIn("The row stopped", out["text"])

    def test_it_stops_when_a_step_is_unclear_or_fails(self):
        for problem in (tv.Unconfirmed("it may have worked"), tv.ToolError("it failed")):
            self.mac.calls.clear()
            self.run_ = self.begin()
            self.tool("see")
            with mock.patch.object(self.mac, "act", side_effect=problem) as act:
                out = self.row(MAIL, {"tool": "type_text", "text": "jane"})
            self.assertEqual(act.call_count, 1)
            self.assertIn("because the last one here wasn't clearly done", out["text"])

    def after_the_first(self, change):
        act = self.mac.act

        def once(tool, args):
            said = act(tool, args)
            if len(self.mac.calls) == 1:
                change()
            return said
        return mock.patch.object(self.mac, "act", side_effect=once)

    def test_it_stops_when_the_owner_speaks(self):
        for change in (lambda: self.run_.notes.append("no, the other one"),
                       lambda: setattr(self.run_, "interrupted", "wait")):
            self.mac.calls.clear()
            self.run_ = self.begin()
            self.tool("see")
            with self.after_the_first(change):
                out = self.row(MAIL, {"tool": "type_text", "text": "jane"})
            self.assertEqual(self.done(), ["click"])
            self.assertIn("because the owner said something", out["text"])

    def test_it_stops_in_another_window_app_or_page(self):
        for change in (lambda: setattr(self.mac, "app", "Notes"), lambda: setattr(self.mac, "window", "Another page")):
            self.mac.calls.clear()
            self.mac.app, self.mac.window = "Safari", "A page"
            self.run_ = self.begin()
            self.tool("see")
            with self.after_the_first(change):
                out = self.row(MAIL, {"tool": "type_text", "text": "jane"})
            self.assertEqual(self.done(), ["click"])
            self.assertIn("is another one now", out["text"])

    def test_a_count_in_the_title_is_the_same_page(self):
        self.mac.window = "(2) Inbox"
        self.tool("see")
        with self.after_the_first(lambda: setattr(self.mac, "window", "(3) Inbox")):
            self.assertIn("All 2 steps are done.", self.row(MAIL, {"tool": "type_text", "text": "jane"})["text"])

    def test_an_id_that_means_something_else_now_is_looked_up_by_its_name(self):
        rows = dict(self.mac.SCREENS)
        moved = [("T1", "text field", "Email"), ("T2", "text field", "Address and search bar"), *rows["Safari"][4:]]
        with self.after_the_first(lambda: setattr(self.mac, "SCREENS", {**rows, "Safari": moved})):
            self.row({"tool": "press", "key": "tab"}, MAIL)
        self.assertEqual(self.mac.calls[-1], ("click", {"on": "T1", "label": "Email"}))

    def test_a_click_on_something_that_is_gone_or_there_twice_ends_it(self):
        rows = dict(self.mac.SCREENS)
        gone = [row for row in rows["Safari"] if row[2] != "Email"]
        for now in (gone, [*rows["Safari"], ("T9", "text field", "Email")]):
            self.mac.SCREENS = rows
            self.mac.calls.clear()
            self.run_ = self.begin()
            self.tool("see")
            with self.after_the_first(lambda: setattr(self.mac, "SCREENS", {**rows, "Safari": now})):
                out = self.row({"tool": "press", "key": "tab"}, MAIL)
            self.assertEqual(self.done(), ["press"])
            self.assertIn('"Email" isn\'t where it was', out["text"])

    def test_letters_go_nowhere_but_into_a_field(self):
        out = self.row({"tool": "press", "key": "escape"}, {"tool": "type_text", "text": "jane"})
        self.assertEqual(self.done(), ["press"])
        self.assertIn("the keyboard isn't in a text field", out["text"])

    def test_the_limit_on_steps_counts_every_one(self):
        self.run_.cap_actions = self.run_.actions + 2
        with mock.patch.object(self.engine.tools, "_ask", side_effect=tv.Stopped), self.assertRaises(tv.Stopped):
            self.row(MAIL, {"tool": "press", "key": "left"}, {"tool": "press", "key": "right"}, {"tool": "press", "key": "end"})
        self.assertEqual(len(self.done()), 2)

    def test_what_isnt_a_row_does_nothing(self):
        for steps in ([], "click", [MAIL] * 6, [{"on": "T2"}], [MAIL, {"tool": "open_app", "name": "Mail"}],
                      [MAIL, {"tool": "steps", "steps": [MAIL]}], None, [MAIL, "press"]):
            self.run_ = self.begin()
            out = self.tool("steps", steps=steps)
            self.assertTrue(out["is_error"], steps)
        self.assertEqual(self.mac.calls, [])

    def test_a_list_written_as_text_is_read(self):
        self.assertIn("All 1 steps are done.", self.tool("steps", steps=json.dumps([MAIL]))["text"])

    def test_the_same_row_again_and_again_is_stopped(self):
        said = [self.row(MAIL)["text"] for _ in range(tv._REPEAT_DEFAULT[0])]
        self.assertIn("isn't getting you further", said[-1])
        with self.assertRaises(tv.GiveUp):
            for _ in range(10):
                self.row(MAIL)

    def test_it_is_off_until_the_owner_turns_it_on(self):
        runner = tv.ClaudeCodeRunner(self.engine)
        self.assertIn('"--rows"', " ".join(runner.command(self.run_, True, None)))
        self.settings.data["steps_in_a_row"] = False
        self.assertNotIn("--rows", " ".join(runner.command(self.run_, True, None)))
        self.assertIn("no tool called steps", self.row(MAIL, {"tool": "type_text", "text": "jane"})["text"])
        self.assertEqual(self.done(), [])
        self.assertFalse(tv.DEFAULTS["steps_in_a_row"])

    def test_only_claude_is_offered_it(self):
        self.assertNotIn("steps", [t["name"] for t in tv.offered_tools(1)])
        self.assertIn("steps", [t["name"] for t in tv.offered_tools(2, rows=True)])
        self.assertNotIn("steps", tv.ALL_TOOL_NAMES)                    # so a small model can't come upon it either


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class RowsOnAPage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        settings = tv.Settings()
        settings.data["steps_in_a_row"] = True
        self.mac = PretendMac(settings, Path(folder) / "shots", WEB)
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        self.engine = tv.Engine(settings=settings, backend=self.mac, port=0)
        self.run_ = tv.Run("search", "mic", "Claude", settings)
        self.run_.state = "running"
        self.engine.hub.run = self.run_
        self.mac.browser("reset", url="http://127.0.0.1:36621/shop.html?banner=off")
        self.engine.tools.execute(self.run_, "see", {})

    def search(self, words):
        box = next(key for key, label in self.run_.labels.items() if label == "Search Test Shop")
        said = self.engine.tools.execute(self.run_, "steps", {"steps": [
            {"tool": "click", "on": box, "label": "Search Test Shop"}, {"tool": "type_text", "text": words},
            {"tool": "press", "key": "return"}]})["text"]
        return said, [e["value"] for e in self.mac.browser("events") if e["type"] == "search"]

    def test_a_search_in_1_answer(self):
        said, searched = self.search("notebook")
        self.assertIn("All 3 steps are done.", said)
        self.assertEqual(searched, ["notebook"])

    def test_a_task_from_outside_waits_for_a_go_before_return(self):
        self.run_ = tv.Run("search", "api", "Claude", self.engine.settings)
        self.run_.state = "running"
        self.engine.hub.run = self.run_
        self.engine.tools.execute(self.run_, "see", {})
        said, searched = self.search("notebook")
        self.assertIn("stopped after 2 of 3 steps", said)
        self.assertIn("waits for the owner's yes", said)
        self.assertEqual(searched, [])

    def test_a_suggestion_in_the_box_ends_it_before_return(self):
        said, searched = self.search("espresso")
        self.assertIn("stopped after 2 of 3 steps, because the field shows more than was typed", said)
        self.assertEqual(searched, [])

    def test_letters_that_didnt_arrive_end_it_before_return(self):
        with mock.patch.object(self.mac.own, "write"), mock.patch.object(self.mac, "_send_own", return_value=True):
            said, searched = self.search("notebook")
        self.assertIn("stopped after 1 of 3 steps, because the screen doesn't show which field the keyboard is in", said)
        self.assertEqual(searched, [])


if __name__ == "__main__":
    unittest.main()
