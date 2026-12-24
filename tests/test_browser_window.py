"""Tests for a link in one app that opens a page in a browser window somewhere else.

On 2026-12-23 a link in another app opened a profile in 1 of 2 Brave windows. Peekaboo's 5 looks at Brave all showed the
other window, and nothing told the model so. It answered that it couldn't control the browser window.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
import pretend_windows  # noqa: E402
from pretend_windows import BRAVE, MAIN, NEWS, WindowsMac, window  # noqa: E402
from test_lurch import FrontPeekaboo, call, say  # noqa: E402
from test_open_page import Mac  # noqa: E402

LIST, PROFILE, POST = "People", "Max Zoe | Profile", "Submit a post"
PAGES = {LIST: [("link", "Open profile of Max Zoe"), ("button", "Refresh")],
         PROFILE: [("button", "Invite to connect"), ("text area", "Message")], POST: [("text area", "Post body")]}
OPEN = call("click", on="A5", label="Open profile of Max Zoe")


class LinkMac(WindowsMac):
    """A link in the list opens a new tab in the browser window with the number `opens_in`. `comes` says whether macOS
    brings that window to the front, and `late` how many questions about the windows go by before the page is there."""
    settle = 0.05
    QUICK_WAIT = 0.0
    FRONT_POLL = 0.01
    opens_in, comes, late, waiting = 12, False, 0, None

    def _open(self):
        w = next(w for w in self.all if w["id"] == self.opens_in)
        w["tabs"].append(PROFILE)
        w["front"] = len(w["tabs"]) - 1
        if self.comes:
            self._to_front(w)

    def desk(self):
        if self.waiting is not None:
            self.waiting -= 1
            if self.waiting <= 0:
                self.waiting = None
                self._open()
        return super().desk()

    def act(self, tool, args):
        here = {e["id"]: e["label"] for e in self.elements()}
        if tool == "click" and here.get(args.get("on")) == "Open profile of Max Zoe":
            self.calls.append((tool, dict(args)))
            if self.comes and self.stuck:                    # the looks go on showing the other browser window
                other = next(w for w in self.all if w["app"] == BRAVE and w["id"] != self.opens_in)
                self.looked_at, self.stale = other["id"], self.stuck
            if self.late:
                self.waiting = self.late
            else:
                self._open()
            return "Done."
        return super().act(tool, args)


class LinkTests(Mac):
    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(pretend_windows.PAGES, PAGES)
        patch.start()
        self.addCleanup(patch.stop)

    def mac(self, *windows, comes=False, late=0, **more):
        self.backend = LinkMac(window(5, LIST, app="Atlas"), *windows, **more)
        self.backend.comes, self.backend.late = comes, late
        self.engine.backend = self.backend
        self.engine.tools = tv.ScreenTools(self.hub, self.backend)

    def go(self, *script, command="Open the profile of Max and start a message."):
        super().go(call("see"), *script, command=command)

    def test_a_page_that_opens_in_a_window_behind_is_named(self):
        self.mac(window(12, NEWS), screens=[MAIN])
        self.go(OPEN)
        told = self.told("click")
        self.assertIn(f'has changed since: window 12 "{PROFILE}" of Brave Browser. If this step opened a page there, go to '
                      "it: call open_app with Brave Browser and window 12.", told)
        self.assertIn("Frontmost app: Atlas", told)

    def test_on_another_screen_it_says_which(self):
        self.mac(window(12, NEWS, frame=(1600, 60, 1200, 800)))
        self.go(OPEN)
        self.assertIn("of Brave Browser, on screen 2 (not built in, to the right of the main one)", self.told("click"))

    def test_the_page_can_then_be_worked_in(self):
        self.mac(window(11, POST), window(12, NEWS, frame=(1600, 60, 1200, 800)))
        self.go(OPEN, call("open_app", name=BRAVE, window=12), call("click", on="A7", label="Message"),
                call("type_text", text="Hello Max"))
        self.assertEqual(self.backend.said, {PROFILE: "Hello Max"})

    def test_a_page_in_a_minimized_window_is_looked_for_in_the_dock(self):
        self.mac(window(12, NEWS, docked=True), screens=[MAIN])
        self.go(OPEN, call("windows"), call("open_app", name=BRAVE, window=12))
        self.assertIn(f'may be in a browser window in the Dock or hidden: 12 "{PROFILE}" of Brave Browser.', self.told("click"))
        self.assertIn(f"Not on the screen now, in the Dock or hidden (number, app, title):\n12  Brave Browser  {PROFILE}",
                      self.told("windows"))
        self.assertIn("button  Invite to connect", self.told("open_app"))

    def test_a_slow_page_is_waited_for(self):
        self.mac(window(12, NEWS), late=12)
        self.go(OPEN)
        self.assertIn(f'window 12 "{PROFILE}"', self.told("click"))

    def test_a_page_that_comes_to_the_front_needs_no_words(self):
        self.mac(window(12, NEWS), comes=True)
        self.go(OPEN)
        told = self.told("click")
        self.assertIn("button  Invite to connect", told)
        self.assertNotIn("has changed since", told)

    def test_a_window_with_no_title_is_no_opened_page(self):
        """On 2026-12-24 the list of suggestions under an address bar counted as a changed browser window."""
        self.mac(window(12, NEWS), screens=[MAIN])
        self.backend._open = lambda: self.backend.all.insert(1, window(13, ""))
        self.go(OPEN)
        self.assertNotIn("has changed since", self.told("click"))

    def test_a_look_at_the_wrong_one_of_2_browser_windows_says_so(self):
        self.mac(window(11, POST), window(12, NEWS), comes=True, stuck=99)       # what happened on 2026-12-23
        self.go(OPEN, call("open_app", name=BRAVE), call("move_window", screen=2))
        click, opened = self.told("click"), self.told("open_app")
        self.assertIn(f'has changed since: window 12 "{PROFILE}"', click)
        self.assertIn(f'In front now: window 12 "{PROFILE}"', opened)
        look = self.told("move_window")
        self.assertIn("text area  Post body", look)
        self.assertIn(f'This is window 11 "{POST}", 1 of 2 windows of Brave Browser.', look)
        self.assertIn("The look below still shows another window", opened)
        self.assertIn("The look below shows another window, because the one that moved isn't in front.", self.told("move_window"))

    def test_what_a_browser_changes_in_a_title_by_itself_is_no_new_page(self):
        titles = iter(["(3) Feed - Brave", "(4) Feed - High memory usage - 1.2 GB - Brave", "Feed - Brave"])
        self.mac(window(12, "Feed - Brave"), screens=[MAIN])
        real = self.backend.title_of
        self.backend.title_of = lambda w: next(titles, "Feed - Brave") if w["id"] == 12 else real(w)
        tools, run = self.engine.tools, tv.Run("x", "mic", "x", self.settings)
        seen = [tools._pages(run)[12].replace(" - brave", "").strip("() ") for _ in range(3)]
        self.assertEqual(seen, ["feed"] * 3)

    def test_a_click_that_changes_nothing_adds_nothing_with_no_browser_about(self):
        self.mac(screens=[MAIN])
        self.go(call("click", on="A6", label="Refresh"))
        self.assertTrue(self.told("click").startswith("Done (dry run, nothing was really pressed).\n\nThe screen now:"))


class PeekabooLookTests(unittest.TestCase):
    """Which window Peekaboo is asked for, with a stand-in for it that always picks window 11 by itself."""

    def setUp(self):
        self.asked, self.fails = [], False
        self.mac = FrontPeekaboo(tv.Settings(), Path(tempfile.mkdtemp()) / "shots")
        self.mac.front, self.mac._process = BRAVE, (77, None)
        for name, stand_in in (("_run", self.run_), ("_wake_page", lambda wait=False: None), ("_takes", lambda *a: True)):
            patch = mock.patch.object(self.mac, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(tv, "front_document", return_value=None)
        patch.start()
        self.addCleanup(patch.stop)

    def run_(self, argv, *_, **__):
        number = int(argv[argv.index("--window-id") + 1]) if "--window-id" in argv else 11
        self.asked.append(number if "--window-id" in argv else None)
        if self.fails and "--window-id" in argv:
            raise tv.ToolError("The screen tool failed: no such window")
        return json.dumps({"success": True, "data": {
            "snapshot_id": f"S{number}", "ui_elements": [{"id": "b1", "role": "AXButton", "label": f"Button of {number}"}],
            "coordinate_context": {"logical_bounds": [[0, 30], [900, 800]], "window": {"window_id": number}}}})

    def see(self, *desk):
        self.mac.desk = lambda: [{"id": n, "pid": pid, "app": BRAVE, "title": title, "frame": [0, 30, 900, 800]}
                                 for n, pid, title in desk]
        return self.mac.see()

    def test_the_window_really_in_front_is_looked_at(self):
        seen = self.see((12, 77, PROFILE), (11, 77, POST))
        self.assertEqual((seen["number"], self.asked, self.mac.snapshot), (12, [None, 12], "S12"))
        self.assertIn("Button of 12", seen["text"])

    def test_a_look_at_the_right_window_is_taken_once(self):
        seen = self.see((5, 60, "of another app"), (11, 77, POST), (12, 77, PROFILE))
        self.assertEqual((seen["number"], self.asked), (11, [None]))

    def test_a_sheet_with_no_title_changes_nothing(self):
        self.assertEqual((self.see((13, 77, ""), (11, 77, POST))["number"], self.asked), (11, [None]))

    def test_a_window_that_cannot_be_looked_at_is_asked_for_once(self):
        self.fails = True
        for _ in range(2):
            seen = self.see((12, 77, PROFILE), (11, 77, POST))
            self.assertEqual((seen["number"], self.mac.snapshot), (11, "S11"))
        self.assertEqual(self.asked.count(12), 2)            # the quick way, then Peekaboo's own, in the first look alone
        self.fails, self.mac._no_look = False, {12: tv.time.time() - 31}
        self.assertEqual(self.see((12, 77, PROFILE), (11, 77, POST))["number"], 12)       # and a while later once more

    def test_a_peekaboo_that_names_no_window_is_left_alone(self):
        with mock.patch.object(self.mac, "_number_in", return_value=None):
            self.see((12, 77, PROFILE), (11, 77, POST))
        self.assertEqual(self.asked, [None])


if __name__ == "__main__":
    unittest.main()
