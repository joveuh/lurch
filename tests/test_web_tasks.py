"""Tests for whole tasks in web pages: the answer card, and the sample pages on the pretend screen.

On 2026-12-23 the owner's answer in the bubble ended in "Could you reload the ...", with no way to read the rest.
The page tests need jsdom: set LURCH_WEBTEST to a folder where `npm install jsdom` was run.

Run everything with:  python3 -m unittest discover -s tests
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from pretend_screen import PretendMac  # noqa: E402
from test_bubble import WEB  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

HERE = Path(__file__).resolve().parent
NODE = bool(WEB and Path(WEB, "node_modules", "jsdom").exists() and shutil.which("node"))
NEEDS_JSDOM = "set LURCH_WEBTEST to a folder where `npm install jsdom` was run"


class AnswerCardTests(unittest.TestCase):
    def test_an_answer_is_never_cut(self):
        hub = tv.Hub(tv.Settings())
        card = hub.add_card("answer", "A long answer. " * 100)
        self.assertEqual(card.text, ("A long answer. " * 100).strip())
        self.assertIsNone(card.more)


class ScrollEndTests(Base):
    """At the end of a list of people, Claude said the page "won't scroll" and that about 3 more were out of reach."""

    def scroll(self, moves: bool) -> str:
        self.backend.settle = 0.01
        self.backend.app = "Safari"
        self.backend.frames = {"L1": [10, 100, 80, 20]}
        act = self.backend.act

        def turn(tool, args):
            if moves:
                self.backend.frames["L1"] = [10, 40, 80, 20]
            return act(tool, args)
        self.backend.act = turn
        self.model.script = [call("see"), call("scroll", direction="down"), say("ok")]
        self.engine.start("find the last person", via="handy")
        self.wait_done()
        return self.last_tool_results()[-1]

    def test_a_scroll_that_moves_nothing_says_it_is_the_end(self):
        self.assertIn("Nothing moved, so this is probably the end that way.", self.scroll(moves=False))

    def test_a_scroll_that_moves_the_page_says_nothing_of_it(self):
        self.assertNotIn("Nothing moved", self.scroll(moves=True))


class SuggestionPromptTests(unittest.TestCase):
    def test_claude_is_told_how_to_drop_a_suggestion_in_a_search_box(self):
        self.assertIn("press delete once: that drops the suggestion", tv.SYSTEM_PROMPT)


class TypingWithMoreToDoTests(unittest.TestCase):
    def test_typing_into_a_named_box_and_clicking_goes_to_the_model(self):
        for text in ("type espresso in the Test Shop search box and click the Search button",
                     "type lurch into the search bar", "type hello and click Send button"):
            self.assertIsNone(tv.parse_quick(text), text)

    def test_text_that_only_talks_about_clicking_is_still_typed(self):
        for text in ("type we can click later", "type bread and butter", "type the box is in the hall"):
            self.assertEqual(tv.parse_quick(text)["steps"][0][0], "type_text", text)


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class PretendScreenTests(unittest.TestCase):
    """The pretend screen that tests/whole_tasks.py runs on, driven by Lurch's own screen tools."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        settings = tv.Settings()
        self.mac = PretendMac(settings, Path(folder) / "shots", WEB)
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        self.engine = tv.Engine(settings=settings, backend=self.mac, port=0)
        self.run_ = tv.Run("try it", "api", "Claude", settings)
        self.engine.hub.run = self.run_

    def open(self, page):
        self.mac.browser("reset", url="http://127.0.0.1:36621/" + page)
        self.use("see")

    def use(self, tool, **args):
        return self.engine.tools.execute(self.run_, tool, args)["text"]

    def click(self, name):
        found = next(key for key, label in self.run_.labels.items() if label == name)
        return self.use("click", on=found, label=name)

    def got(self, kind):
        return [e for e in self.mac.browser("events") if e["type"] == kind]

    def test_a_search_arrives_whole_although_the_box_fills_in_a_suggestion(self):
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        self.use("type_text", text="espresso maker", press_return=True)
        self.assertEqual([e["value"] for e in self.got("search")], ["espresso maker"])

    def test_text_written_into_that_box_as_peekaboo_does_it_would_stop_at_the_first_letter(self):
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        self.assertEqual(self.mac.browser("type", text="espresso maker", keys=False), "indeterminate")

    def test_a_click_under_the_cookie_banner_is_refused_until_the_banner_is_gone(self):
        self.open("shop.html?q=espresso")
        self.assertIn("nothing was clicked", self.click("Aroma Compact Espresso Maker"))
        self.use("see")                                   # a refused step leaves no list to click from
        self.click("Reject all")
        self.click("Aroma Compact Espresso Maker")
        self.assertIn("open-p1", [e["id"] for e in self.got("click")])

    def test_a_profile_opens_in_a_new_tab_and_takes_the_copied_message(self):
        self.open("outreach.html")
        self.click("Copy the message")                     # the last of them: Zed, who has not been contacted
        self.click("Open profile")
        name = next(label for label in self.run_.labels.values() if label.startswith("Message to "))
        self.click(name)
        self.use("hotkey", keys="cmd,v")
        self.assertIn("would love to connect", [e["value"] for e in self.got("input")][-1])
        self.assertEqual(len(self.mac.browser("state")["tabs"]), 2)

    def test_a_window_half_off_the_screen_is_moved_onto_it_before_the_click(self):
        self.mac.browser("reset", url="http://127.0.0.1:36621/outreach.html", windowX=600)
        self.use("see")
        self.assertIn("Done.", self.click("Open profile"))
        self.assertEqual(self.mac.browser("frame")[0], 0)
        self.assertEqual(len(self.mac.browser("state")["tabs"]), 2)

    def test_a_drop_down_menu_lists_its_choices(self):
        self.open("shop.html?q=espresso&banner=off")
        self.click("Sort by")
        self.assertIn("menu item  Avg. Customer Review", self.use("see"))
        self.click("Avg. Customer Review")
        self.assertEqual([e["sort"] for e in self.got("state")][-1], "rating")


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class LongAnswerPageTests(Base):
    def test_the_bubble_shows_a_600_character_answer_whole(self):
        answer = ("The sample answer goes on. " * 30)[:586] + "the last word."
        self.assertEqual(len(answer), 600)
        self.model.script = [say(answer)]
        shutil.copy(HERE / "web" / "long_answer_page.test.mjs", Path(WEB) / "long_answer_page.test.mjs")
        proc = subprocess.run(["node", "long_answer_page.test.mjs", self.engine.base_url], cwd=WEB,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("long answer page: all checks passed", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
