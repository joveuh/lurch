"""Tests for getting to a page or a window that is already open.

On 2026-12-23 the owner said that a page was open in a browser window. The model brought that window to the front, was
still shown the one before, minimized "the front window", which was the page's own, and opened the page a second time.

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
from pretend_windows import BRAVE, COPILOT, MAIN, NEWS, WindowsMac, window  # noqa: E402
from test_lurch import Base, FrontPeekaboo, call, say  # noqa: E402

SITE = "https://copilot.microsoft.com/"
SAID = "Ask Copilot for a name for a cat. It's already open in Brave."


class Mac(Base):
    def mac(self, *windows, **more):
        self.backend = WindowsMac(*windows, **more)
        self.engine.backend = self.backend
        self.engine.tools = tv.ScreenTools(self.hub, self.backend)

    def go(self, *script, command=SAID):
        self.model.script = [*script, say("ok")]
        self.engine.start(command)
        self.wait_done()

    def told(self, tool):
        """The last answer to this tool, as the model read it."""
        found, names = "", {}
        for message in self.model.requests[-1]["messages"]:
            for c in message.get("tool_calls") or []:
                names[c["id"]] = c["function"]["name"]
            if message["role"] == "tool" and names.get(message.get("tool_call_id")) == tool:
                found = message["content"]
        return found if isinstance(found, str) else json.dumps(found)

    def did(self):
        return [tool for tool, _ in self.backend.calls]


class OpenPageTests(Mac):
    def test_the_open_page_comes_to_the_front_with_nothing_minimized_or_opened_again(self):
        self.mac(window(11, NEWS), window(12, COPILOT))
        self.go(call("open_app", name="Brave"), call("open_app", name="Brave", window=12))
        self.assertEqual((self.backend.front_window()["id"], self.did()), (12, ["open_app", "open_app"]))
        self.assertIn(f'In front now: window 12 "{COPILOT}"', self.told("open_app"))

    def test_opening_an_app_by_name_says_which_windows_it_has(self):
        self.mac(window(11, NEWS), window(12, COPILOT), window(13, "Weather", docked=True))
        self.go(call("open_app", name="Brave"))
        told = self.told("open_app")
        self.assertIn(f'In front now: window 11 "{NEWS}". Brave Browser also has: 12 "{COPILOT}"; 13 "Weather" (in the Dock or hidden).', told)
        self.assertNotIn("still shows another window", told)

    def test_an_app_with_1_window_adds_nothing(self):
        self.mac(window(11, NEWS))
        self.go(call("open_app", name="Brave"))
        self.assertNotIn("In front now", self.told("open_app"))

    def test_a_look_that_still_shows_the_window_before_is_taken_again(self):
        for looks, warned in ((1, False), (5, True)):
            self.mac(window(11, NEWS), window(12, COPILOT), stuck=looks)
            self.go(call("open_app", name="Brave", window=12))
            self.assertEqual("The look below still shows another window" in self.told("open_app"), warned, looks)
            self.assertEqual(self.backend.front_window()["id"], 12)

    def test_a_window_in_the_dock_is_listed_and_comes_back(self):
        self.mac(window(11, NEWS), window(12, COPILOT, docked=True))
        self.go(call("windows"), call("open_app", name="Brave", window=12))
        self.assertIn(f"Not on the screen now, in the Dock or hidden (number, app, title):\n12  Brave Browser  {COPILOT}", self.told("windows"))
        self.assertEqual(self.backend.front_window()["id"], 12)

    def test_minimizing_says_which_window_went_and_how_to_get_it_back(self):
        self.mac(window(12, COPILOT), window(11, NEWS))
        self.go(call("minimize_window", app="Brave"), command="minimize the Brave window, please")
        self.assertIn(f'That was window 12 "{COPILOT}". To bring it back, call open_app with its number', self.told("minimize_window"))

    def test_the_log_holds_the_number_of_the_window(self):
        self.mac(window(11, NEWS), window(12, COPILOT))
        self.go(call("open_app", name="Brave"), call("open_app", name="Brave", window=12), call("minimize_window", app="Brave"))
        self.assertEqual([(line["tool"], line.get("window")) for line in self.log_lines()],
                         [("open_app", None), ("open_app", 12), ("minimize_window", 12)])
        self.assertNotIn(COPILOT, (Path(self.tmp) / "actions.log").read_text())

    def test_a_blocked_browser_is_neither_listed_nor_reached(self):
        self.mac(window(11, NEWS), window(12, COPILOT, docked=True, app="Google Chrome"))
        self.settings.update({"blocked_apps": ["Google Chrome"]})
        # the wait, so that open_address comes with no look at the screen since it may have changed
        self.go(call("windows"), call("open_app", name="Google Chrome", window=12), call("wait", seconds=0),
                call("open_address", address=SITE, app="Brave"))
        self.assertNotIn(COPILOT, json.dumps(self.model.requests[-1]["messages"][1:]).replace(SAID, ""))
        self.assertTrue(next(w for w in self.backend.all if w["id"] == 12)["docked"])


class AddressTests(Mac):
    def test_a_page_in_another_window_is_pointed_at_and_not_opened(self):
        self.mac(window(11, NEWS), window(12, COPILOT))
        for command in (SAID, "Ask Copilot for a name for a cat."):
            self.backend.calls = []
            self.go(call("open_address", address=SITE), command=command)
            self.assertIn(f'looks open already: window 12 "{COPILOT}". Go there: call open_app with Brave Browser and window 12.',
                          self.told("open_address"))
            self.assertEqual((self.did(), self.run_lines()[-1]["tool_errors"]), ([], 0))

    def test_sent_again_it_opens(self):
        self.mac(window(11, NEWS), window(12, COPILOT))
        self.go(call("open_address", address=SITE), call("open_address", address=SITE))
        self.assertEqual(self.did(), ["open_address"])

    def test_a_page_in_a_tab_behind_is_pointed_at_by_its_id(self):
        self.mac(window(11, NEWS, COPILOT))
        self.go(call("see"), call("open_address", address=SITE), call("click", on="A2", label=COPILOT))
        self.assertIn(f'in a tab of the window in front. Click A2, "{COPILOT}".', self.told("open_address"))
        self.assertEqual((self.did(), self.backend.title_of(self.backend.front_window())), (["click"], COPILOT))

    def test_when_no_title_fits_what_the_owner_says_is_open_the_windows_are_named(self):
        self.mac(window(11, NEWS), window(12, "Weather", COPILOT))
        self.go(call("see"), call("open_address", address=SITE))
        told = self.told("open_address")
        self.assertIn('11 "Harbour News: the ferry is back" of Brave Browser; 12 "Weather" of Brave Browser', told)
        self.assertIn("look for the page among the tabs", told)
        self.assertIn("the other tabs can't be listed", told)        # the prompt says never to go through the windows
        self.assertEqual(self.did(), [])

    def test_when_every_tab_has_been_looked_at_it_opens(self):
        self.mac(window(11, NEWS))
        self.go(call("see"), call("open_address", address=SITE))
        self.assertEqual(self.did(), ["open_address"])

    def test_a_search_opens_at_once_and_so_does_a_page_that_is_not_open(self):
        self.mac(window(11, NEWS), window(12, "Amazon.ca: kettles"))
        for address in ("https://www.amazon.ca/s?k=kettle", "https://example.com"):
            self.backend.calls = []
            self.go(call("open_address", address=address), command="find me a kettle")
            self.assertEqual(self.did(), ["open_address"], address)

    def test_a_new_copy_of_the_page_in_front_opens_after_a_look_at_it(self):
        self.mac(window(12, COPILOT))
        self.go(call("see"), call("open_address", address=SITE), command="Start a new chat in Copilot.")
        self.assertEqual(self.did(), ["open_address"])

    def test_a_plain_command_opens_it_with_no_model(self):
        self.settings.update({"quick_commands": True})
        self.mac(window(11, NEWS), window(12, COPILOT))
        self.go(command="open copilot.microsoft.com in Brave")
        self.assertEqual((self.did(), self.model.requests), (["open_address"], []))


class BehindAnotherWindowOfTheSameApp(Mac):
    """The owner is at work in 1 window of Brave, and open_app gave it back to them after opening another."""

    def test_the_window_that_was_opened_is_named_first_and_never_offered_again(self):
        self.mac(window(11, NEWS), window(12, COPILOT))
        act = self.backend.act

        def gives_back(tool, args):
            said = act(tool, args)
            self.backend._to_front(next(w for w in self.backend.all if w["id"] == 11))
            self.backend.looked_at, self.backend.stale = 12, 99         # each look shows the window Lurch works in
            return said
        self.backend.act, self.backend.work_window = gives_back, lambda: 12
        for args in ({"window": 12}, {}):
            with self.subTest(args=args):
                self.go(call("see"), call("open_app", name=BRAVE, **args))
                told = self.told("open_app")
                self.assertIn(f'You work in: window 12 "{COPILOT}". Brave Browser also has: 11 "{NEWS}".', told)
                self.assertNotIn("In front now", told)
                self.assertNotIn("The look below still shows another window", told)


class WordTests(unittest.TestCase):
    def test_what_says_that_something_is_open(self):
        for text in ("It's already open in Brave.", "The page is open in one of the tabs", "I have the list open in Chrome",
                     "you'll see the page is open there", "Notes is still open"):
            self.assertTrue(tv.ALREADY_OPEN_RE.search(text), text)
        for text in ("Open Brave.", "open a new tab", "If it isn't already open, open it", "It's not open", "have Brave open a new tab",
                     "the shop is open to everyone", "I opened an account"):
            self.assertFalse(tv.ALREADY_OPEN_RE.search(text), text)

    def test_a_title_that_names_the_site(self):
        for title, address in ((COPILOT, SITE), ("(3) Feed | LinkedIn", "https://www.linkedin.com"), ("Amazon.ca: kettles", "https://amazon.ca"),
                               ("Best Buy Canada", "https://www.bestbuy.ca"), ("Plan - Google Docs", "https://docs.google.com"),
                               ("BBC - Home", "https://www.bbc.co.uk")):
            self.assertTrue(tv.titled_for(title, address), title)
        for title, address in (("GitHub Copilot", SITE), (NEWS, SITE), ("", SITE), ("I purchased it", "https://chase.com"),
                               ("127 hours", "http://127.0.0.1:30100"), ("Local host", "http://localhost:30100")):
            self.assertFalse(tv.titled_for(title, address), title)


class PeekabooTests(unittest.TestCase):
    """What Peekaboo is asked, with a stand-in for it."""

    def opened(self, on_screen, restored=True):
        mac, sent, desk = FrontPeekaboo(tv.Settings(), Path(tempfile.mkdtemp()) / "shots"), [], list(on_screen)

        def action(argv):
            sent.append(argv[:4])
            if argv[1] == "restore" and not restored:
                raise tv.ToolError("not minimized")
            if argv[1] == "focus":
                desk[:] = [12, *(n for n in desk if n != 12)]
        with mock.patch.object(mac, "_action", action), mock.patch.object(mac, "_wake_page"), \
                mock.patch.object(mac, "desk", lambda: [{"id": n} for n in desk]):
            mac.act("open_app", {"name": BRAVE, "window": 12})
        return sent

    def test_only_a_window_that_is_off_the_screen_is_taken_out_of_the_dock_first(self):
        focus, restore = ["window", "focus", "--window-id", "12"], ["window", "restore", "--window-id", "12"]
        self.assertEqual(self.opened([11, 12]), [focus])
        self.assertEqual(self.opened([11]), [restore, focus])
        self.assertEqual(self.opened([11], restored=False), [restore, focus])       # hidden, or on another desktop


class ToolListTests(unittest.TestCase):
    def test_with_1_screen_a_window_can_be_named_and_no_screen_is_mentioned(self):
        tools = {t["name"]: t for t in tv.offered_tools(1)}
        self.assertIn("window", tools["open_app"]["schema"]["properties"])
        self.assertNotIn("screen", tools["windows"]["description"])
        self.assertNotIn("move_window", tools)
        self.assertIn("number, screen, app", {t["name"]: t for t in tv.offered_tools(2)}["windows"]["description"])

    def test_the_instructions_say_it(self):
        for words in ("Never minimize, hide or close a window to get at another one.", "find it and work there: never open it again"):
            self.assertIn(words, tv.SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
