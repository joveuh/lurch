"""Tests for opening a web address without typing it, for typing with real keys, and for a step with an unclear result.

On 2026-12-22 the owner asked 5 times for a website in Brave and Chrome. Each time the address was typed into the
address bar, the browser filled in a suggestion after the first letter, and Peekaboo stopped there.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, FrontPeekaboo, call, say, question  # noqa: E402

SEARCH = "https://www.amazon.ca/s?k=espresso+maker"


class AddressTests(unittest.TestCase):
    def test_a_web_address_is_opened_as_it_was_given(self):
        for given, opened in ((SEARCH, SEARCH), ("amazon.ca", "https://amazon.ca"), (" example.com:8443/a ", "https://example.com:8443/a"),
                              ("https://www.google.com/search?q=latte maker", "https://www.google.com/search?q=latte%20maker"),
                              ("localhost:30100/x", "http://localhost:30100/x"), ("http://127.0.0.1:30100", "http://127.0.0.1:30100")):
            self.assertEqual(tv.web_address(given), opened)

    def test_what_is_no_web_address_or_hides_where_it_goes_is_refused(self):
        for given in ("javascript:alert(1)", "javascript:1", "data:text/html,x", "file:///etc/passwd", "chrome://settings",
                      "x-apple.systempreferences:com.apple", "tel:5551234", "https://amazon.ca@example.com", "https://a:b@example.com",
                      "amazon", "https://amazon", "https://", "https://x.com:99999/", "https://exa\nmple.com", 'https://x.com/"',
                      "-a Terminal", "--args", "", None, 7, "https://x.com/" + "a" * 2000):
            self.assertIsNone(tv.web_address(given), given)

    def test_a_person_reads_the_site_and_nothing_more(self):
        self.assertEqual(tv.site_of(SEARCH), "amazon.ca")
        self.assertEqual(tv.describe("open_address", {"address": SEARCH, "app": "Safari"}, None, None), "Opening amazon.ca")


class StepTests(Base):
    def run_with(self, *script, command="find me an espresso maker"):
        self.model.script = list(script)
        self.engine.start(command)
        self.wait_done()

    def test_it_opens_in_the_browser_in_front_or_else_in_the_usual_one(self):
        for front, browser in (("Google Chrome", "Google Chrome"), ("Notes", "Safari")):
            self.backend.app = front
            self.run_with(call("open_address", address=SEARCH), say("Amazon is open."))
            self.assertEqual(self.backend.calls[-1], ("open_address", {"address": SEARCH, "app": browser}))
            self.assertIn(f"Frontmost app: {browser}", self.last_tool_results()[0])          # the new screen comes along
            self.assertEqual(self.cards("confirm"), [])

    def test_a_short_name_means_the_whole_browser(self):
        for named, browser in (("Brave", "Brave Browser"), ("chrome", "Google Chrome"), ("Safari Technology Preview",) * 2):
            self.run_with(call("open_address", address="amazon.ca", app=named), say("ok"))
            self.assertEqual(self.backend.calls[-1][1]["app"], browser)

    def test_nothing_opens_in_an_app_that_is_no_browser_or_is_off_limits(self):
        self.settings.update({"blocked_apps": ["Safari"]})
        self.run_with(call("open_address", address=SEARCH, app="Terminal"), call("open_address", address=SEARCH),
                      call("open_address", address="javascript:alert(1)"), say("ok"))
        self.assertEqual(self.backend.calls, [])
        told = " | ".join(text for request in self.model.requests for text in [json.dumps(request)])
        for words in ("Terminal isn't a browser I know", "Safari is off limits", "open_address needs a web address"):
            self.assertIn(words, told)

    def test_the_log_names_the_site_and_leaves_out_what_was_searched_for(self):
        self.run_with(call("open_address", address=SEARCH), say("ok"))
        self.assertEqual([line["target"] for line in self.log_lines() if line["tool"] == "open_address"], ["amazon.ca in Safari"])
        self.assertNotIn("espresso", (Path(self.tmp) / "actions.log").read_text())

    def test_it_waits_for_a_go_only_when_every_step_does_or_that_browser_does(self):
        def judged(front="Notes", app="Safari"):
            return tv.decide("open_address", {"address": SEARCH, "app": app}, settings=self.settings, front_app=front, element_label=None)[0]
        self.assertEqual([judged(front) for front in ("Notes", "Terminal", None)], ["allow"] * 3)
        self.settings.update({"always_ask_apps": ["Brave Browser"]})
        self.assertEqual((judged(app="Safari"), judged(app="Brave Browser")), ("allow", "ask"))
        self.settings.update({"auto_mode": False})
        asked = self.auto_answer("go")
        self.run_with(call("open_address", address=SEARCH), say("ok"))
        self.assertEqual([question(card) for card in asked], ["Open amazon.ca in Safari?"])
        self.assertEqual(len(self.backend.calls), 1)

    def test_a_site_said_out_loud_opens_with_no_model_at_all(self):
        self.settings.update({"quick_commands": True})
        self.engine.start("All right, Hain, why don't you open Brave browser tab and go to Amazon.ca?", via="mic")
        self.wait_done()
        self.assertEqual(self.backend.calls, [("open_address", {"address": "https://amazon.ca", "app": "Brave Browser"})])
        self.assertEqual((self.model.requests, self.cards()), ([], []))


# --------------------------------------------------------------------------- what macOS is asked

FAKE_OPEN = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, sys
    from pathlib import Path
    here = Path(__file__).parent
    (here / "opened.json").write_text(json.dumps(sys.argv[1:]))
    if sys.argv[2] == "Nowhere":
        sys.exit("Unable to find application named 'Nowhere'")
    if sys.argv[2] != "Stays Behind":
        (here / "front.txt").write_text(sys.argv[2])
''')


class Arriving(FrontPeekaboo):
    """The browser is in front once the pretend `open` has run."""

    def front_app(self):
        path = Path(self.OPEN[0]).parent / "front.txt"
        return path.read_text() if path.exists() else "Notes"


class MacTests(Base):
    def setUp(self):
        super().setUp()
        self.open = Path(self.tmp) / "open"
        self.open.write_text(FAKE_OPEN)
        self.open.chmod(0o755)
        self.mac = Arriving(self.settings, Path(self.tmp) / "shots")
        self.mac.OPEN = [str(self.open)] + tv.PeekabooBackend.OPEN[1:]

    def test_the_address_goes_to_the_browser_and_the_step_ends_when_it_is_in_front(self):
        self.assertEqual(tv.PeekabooBackend.OPEN[0], "open")
        self.assertEqual(self.mac.act("open_address", {"address": SEARCH, "app": "Brave Browser"}), "Done.")
        self.assertEqual(json.loads((Path(self.tmp) / "opened.json").read_text()), ["-a", "Brave Browser", SEARCH])

    def test_a_browser_that_is_not_installed_is_said_in_macos_own_words(self):
        with self.assertRaises(tv.ToolError) as failed:
            self.mac.act("open_address", {"address": SEARCH, "app": "Nowhere"})
        self.assertEqual(str(failed.exception), "The address couldn't be opened in Nowhere. Unable to find application named 'Nowhere'")
        self.assertNotIsInstance(failed.exception, tv.Unconfirmed)

    def test_a_browser_that_never_comes_to_the_front_is_unclear(self):
        with self.assertRaises(tv.Unconfirmed) as failed:
            self.mac.act("open_address", {"address": SEARCH, "app": "Stays Behind"})
        self.assertEqual(str(failed.exception), "The address went to Stays Behind, but Notes is in front.")

    def test_the_usual_browser_is_the_one_macos_names(self):
        for says, code, name in (("/Applications/Brave Browser.app\n", 0, "Brave Browser"), ("", 1, None), ("\n", 0, None)):
            answer = subprocess.CompletedProcess([], code, says, "")
            with mock.patch.object(tv.shutil, "which", return_value="/usr/bin/osascript"), \
                    mock.patch.object(tv.subprocess, "run", return_value=answer):
                self.assertEqual(self.mac.default_browser(), name)


# --------------------------------------------------------------------------- a step whose result nobody knows

class UnclearTests(Base):
    def unclear_once(self):
        """The first step goes out with an unclear result, and the ones after it work."""
        act, left = self.backend.act, [1]

        def once(tool, args):
            if left:
                left.pop()
                raise tv.Unconfirmed("The screen tool failed: The selected element did not report AXFocused=true.")
            return act(tool, args)
        self.backend.act = once

    def test_the_model_sees_the_screen_right_away_and_goes_on_from_there(self):
        self.unclear_once()
        self.model.script = [call("see"), call("click", on="T1", label="Note body"), call("type_text", text="milk"), say("ok")]
        self.engine.start("add milk to my note")
        self.wait_done()
        told = json.dumps(self.model.requests[2])
        self.assertIn("It isn't clear whether that worked. The selected element did not report AXFocused=true. Check the screen below", told)
        self.assertEqual(told.count("The screen now:"), 1)
        self.assertEqual(self.backend.calls, [("type_text", {"text": "milk"})])           # no look of its own in between
        self.assertEqual((self.run_lines()[-1]["tool_errors"], self.cards()[0]["text"]), (0, "ok"))
        self.assertEqual([line["outcome"].split(":")[0] for line in self.log_lines()], ["unclear", "done"])

    def test_the_keyboard_is_not_taken_to_be_where_an_unclear_click_was_meant_to_put_it(self):
        for focus, held in ((None, 1), ("search", 0)):                 # unknown after the click; or the look says where it is
            self.backend.app, self.backend.focus, self.backend.calls = "Safari", focus, []
            self.unclear_once()
            asked = self.auto_answer("cancel")
            self.model.script = [call("see"), call("click", on="T1", label="Address and search bar"), call("press", key="return"), say("ok")]
            self.engine.start("go there")
            self.wait_done()
            self.assertEqual(len(asked), held, focus)


class ListTests(unittest.TestCase):
    FIELDS = [{"id": "e1", "role": "text field", "label": "Search", "value": "", "frame": [10, 20, 200, 30]},
              {"id": "e2", "role": "button", "label": "Go", "value": "", "frame": [220, 20, 40, 30]}]

    def test_the_list_says_which_field_has_the_keyboard(self):
        def line(frame):
            return next((ln for ln in tv.screen_text("Safari", self.FIELDS, focused=frame).splitlines() if ln.startswith("Keyboard")), None)
        self.assertEqual(line({"role": "AXTextField", "frame": [[10, 20], [200, 30]]}), "Keyboard: in e1  text field  Search.")
        self.assertIsNone(line({"role": "AXButton", "frame": [[220, 20], [40, 30]]}))          # a button takes no typing
        self.assertIsNone(line({"role": "AXTextField", "frame": [[0, 0], [5, 5]]}))
        self.assertIsNone(line(None))

    def test_an_open_menu_that_reaches_past_the_window_stays_in_the_list(self):
        below = {"value": "", "frame": [10, 900, 80, 20]}
        shown = tv.screen_text("Notes", [{"id": "m1", "role": "menu item", "label": "Rename", **below},
                                         {"id": "b1", "role": "button", "label": "Hidden", **below}], window=[0, 0, 800, 600])
        self.assertIn("m1  menu item  Rename", shown)
        self.assertNotIn("Hidden", shown)


if __name__ == "__main__":
    unittest.main()
