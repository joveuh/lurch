"""Tests for real mouse clicks and scrolls, which web pages in Chrome, Brave and similar apps need.

On 2026-12-23 at 00:30 the owner's clicks and scrolls in a Brave page did nothing: an app built on Chromium lists its
buttons and links to other programs, but lets none of them be pressed through macOS. In these tests Peekaboo and
macOS are stand-ins, so the real mouse pointer never moves.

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
from test_lurch import Base, call, say  # noqa: E402
from test_review3 import Gate  # noqa: E402

BRAVE, BUBBLE, SLACK = 42, 77, 99
WINDOW = [0, 30, 1000, 800]
MOUSE = ["--global", "--foreground", "--input-strategy", "synthOnly", "--json"]
PAGE = {"b1": ("AXButton", [100, 200, 80, 40]),
        "edge": ("AXLink", [900, 400, 400, 40]),                # its right part is cut off by the window
        "row": ("AXGroup", [100, 500, 600, 100]),
        "send": ("AXButton", [350, 520, 100, 60]),              # in the middle of the row
        "below": ("AXButton", [100, 2000, 80, 40]),
        "item": ("AXMenuItem", [100, 850, 200, 20])}            # an open menu, longer than the window
REFUSED = "The screen tool failed: No pressable accessibility element was found"


def window(pid, frame, **elements):
    return {"pid": pid, "frame": frame, "elements": list(elements.values())}


def inside(frame, point):
    return frame[0] <= point[0] <= frame[0] + frame[2] and frame[1] <= point[1] <= frame[1] + frame[3]


class Mac(tv.PeekabooBackend):
    """A screen with windows on it, the top one first, and a Peekaboo that writes down what it is told."""
    settle = 0.0
    BUBBLE_WAIT = 0.2

    def __init__(self, folder):
        super().__init__(tv.Settings(), Path(folder) / "shots")
        self._process = (BRAVE, "/Applications/Brave Browser.app")
        self._window, self._frames = WINDOW, {key: frame for key, (_, frame) in PAGE.items()}
        self.snapshot = "S"
        self.screen = [window(BRAVE, [0, 30, 1000, 900], **PAGE)]
        self.mouse, self.sent, self.fails, self.ways = (5, 5), [], {}, []

    def front_app(self):
        return "Brave Browser"

    def open_apps(self):
        return {"Brave Browser": BRAVE, "Slack": SLACK, "Lurch": BUBBLE}

    def installed_apps(self):
        return ["Safari", "Notes", "Photo Booth"]

    def pointer(self):
        return self.mouse

    def make_way(self, on):
        self.ways.append(on)
        return True

    def _takes(self, command, flag):
        return True

    def _run(self, argv, **_):
        self.sent.append(argv)
        failure = self.fails.get(argv[0] + " " + argv[1])
        if failure:
            raise failure
        if argv[0] in ("move", "click") and "--at" in argv:
            self.mouse = tuple(int(n) for n in argv[2].split(","))
        return "{}"

    def on_top(self, point):
        return next((w["pid"] for w in self.screen if inside(w["frame"], point)
                     and not (w["pid"] == BUBBLE and self.ways[-1:] == [True])), None)

    def at_point(self, pid, point):
        mine = next((w for w in self.screen if w["pid"] == pid), {"elements": []})
        found = sorted((e for e in mine["elements"] if inside(e[1], point)), key=lambda e: e[1][2] * e[1][3])
        return [(role, tuple(frame)) for role, frame in found]


class Screen(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tv-test-")
        self.addCleanup(folder.cleanup)
        self.mac = Mac(folder.name)
        for name, stand_in in (("on_top", lambda point: self.mac.on_top(point)),
                               ("at_point", lambda pid, point: self.mac.at_point(pid, point)),
                               ("front_frame", lambda pid: tuple(WINDOW) if pid else None),
                               ("built_on_chromium", lambda bundle: "Brave" in (bundle or ""))):
            patch = mock.patch.object(tv, name, side_effect=stand_in)
            patch.start()
            self.addCleanup(patch.stop)

    def refusal(self, tool, **args):
        with self.assertRaises(tv.ToolError) as caught:
            self.mac.act(tool, args)
        return str(caught.exception)


class Clicks(Screen):
    def test_in_a_page_it_is_1_real_click_in_the_middle_of_what_shows(self):
        self.mac.act("click", {"on": "b1"})
        self.mac.act("click", {"on": "edge"})
        self.assertEqual(self.mac.sent, [["click", "--at", "140,220", *MOUSE], ["click", "--at", "950,420", *MOUSE]])
        self.assertEqual(self.mac.ways, [])                     # the bubble wasn't in the way, so it stayed

    def test_a_mac_app_is_still_pressed_without_the_mouse(self):
        self.mac._process = (BRAVE, "/System/Applications/Notes.app")
        self.mac.act("click", {"on": "b1"})
        self.assertEqual(self.mac.sent, [["click", "--on", "b1", "--snapshot", "S", "--json"]])

    def test_what_macos_cant_press_gets_the_mouse_in_any_app(self):
        self.mac._process = (BRAVE, "/System/Applications/Notes.app")
        for words in (REFUSED, "The screen tool failed: The selected element did not report AXFocused=true"):
            self.mac.sent, self.mac.fails = [], {"click --on": tv.ToolError(words)}
            self.mac.act("click", {"on": "b1"})
            self.assertEqual([argv[1:3] for argv in self.mac.sent], [["--on", "b1"], ["--at", "140,220"]])
        self.mac.sent, self.mac.fails = [], {"click --on": tv.ToolError("Element went away")}
        self.assertEqual(self.refusal("click", on="b1"), "Element went away")
        self.mac.fails = {"click --on": tv.Unconfirmed("It was dispatched, but not confirmed")}
        self.refusal("click", on="b1")
        self.assertEqual([argv[1] for argv in self.mac.sent], ["--on", "--on"])         # and no mouse after either

    def test_a_window_on_top_is_never_clicked(self):
        self.mac.screen.insert(0, window(SLACK, [90, 190, 300, 200]))
        self.assertEqual(self.refusal("click", on="b1"),
                         "A window of Slack lies over that spot, so nothing was clicked. Scroll until the spot is clear "
                         "of it, then click again.")
        self.assertIn("A window of Slack", self.refusal("click", at=(140, 220)))
        self.assertEqual(self.mac.sent, [])
        self.assertEqual(self.mac.ways, [True, False] * 2)      # the bubble came back each time

    def test_a_window_of_a_program_that_is_in_no_list_of_apps_is_named_all_the_same(self):
        self.mac.screen.insert(0, window(999, [90, 190, 300, 200]))
        for app, program, name in (("/System/Library/CoreServices/Notification Center.app", "", "Notification Center"),
                                   (None, "/usr/libexec/screencaptureui", "screencaptureui"),
                                   (None, "", "another app")):
            with mock.patch.object(tv, "bundle_of", return_value=app), \
                    mock.patch.object(tv, "program_of", return_value=program):
                self.assertIn(f"A window of {name} lies over that spot", self.refusal("click", on="b1"), name)

    def test_the_bubble_steps_aside_for_the_click_and_comes_back(self):
        self.mac.screen.insert(0, window(BUBBLE, [90, 190, 300, 200]))
        self.mac.act("click", {"on": "b1"})
        self.mac.act("click", {"at": (140, 220)})
        self.assertEqual([argv[2] for argv in self.mac.sent], ["140,220"] * 2)
        self.assertEqual(self.mac.ways, [True, False] * 2)

    def test_it_comes_back_when_the_click_fails_too(self):
        self.mac.screen.insert(0, window(BUBBLE, [90, 190, 300, 200]))
        self.mac.fails = {"click --at": tv.ToolError("no")}
        self.assertEqual(self.refusal("click", on="b1"), "no")
        self.assertEqual(self.mac.ways, [True, False])

    def test_a_bubble_that_stays_put_is_never_clicked(self):
        self.mac.screen.insert(0, window(BUBBLE, [90, 190, 300, 200]))
        self.mac.make_way = lambda on: True                     # the page is busy, so it doesn't hear of it
        self.assertIn("A window of Lurch lies over that spot", self.refusal("click", on="b1"))
        self.assertEqual(self.mac.sent, [])

    def test_something_that_is_covered_in_part_is_clicked_where_it_shows(self):
        self.mac.screen.insert(0, window(SLACK, [500, 390, 460, 200]))
        self.mac.act("click", {"on": "edge"})                   # its middle is covered, its right end isn't
        self.assertEqual([argv[2] for argv in self.mac.sent], ["980,410"])

    def test_a_page_that_moved_is_not_clicked(self):
        self.mac._frames["b1"] = [100, 260, 80, 40]             # where the look had it
        self.assertEqual(self.refusal("click", on="b1"),
                         "Something else is at that place now, so nothing was clicked. Call see, then click it where it "
                         "is now. If the new list still has it there, click its place in the picture with x and y.")
        self.assertEqual(self.mac.sent, [])

    def test_the_log_hears_what_is_there_now(self):
        self.mac._frames["b1"] = [360, 505, 80, 90]             # Send has come to that place, in its row
        with self.assertRaises(tv.ToolError) as caught:
            self.mac.act("click", {"on": "b1"})
        self.assertEqual(caught.exception.detail, "meant [360, 505, 80, 90]; AXButton [350, 520, 100, 60]; "
                                                  "AXGroup [100, 500, 600, 100]")
        self.assertNotIn("AXButton", str(caught.exception))     # which is what the model reads

    def test_a_click_on_a_row_never_lands_on_a_button_in_it(self):
        self.mac.act("click", {"on": "row"})
        self.assertEqual([argv[2] for argv in self.mac.sent], ["220,525"])              # beside Send, not on it
        self.mac.screen[0]["elements"].append(("AXButton", [110, 505, 580, 90]))        # now a button fills the row
        self.assertIn("nothing was clicked", self.refusal("click", on="row"))
        self.assertEqual(len(self.mac.sent), 1)

    def test_nothing_is_clicked_when_macos_doesnt_say_what_is_there(self):
        for process, top in ((BRAVE, None), (None, None), (None, BRAVE)):
            self.mac._work = {"id": None, "pid": process, "bundle": "/Applications/Brave Browser.app",
                              "app": "Brave Browser", "title": "", "frame": WINDOW}
            with mock.patch.object(self.mac, "on_top", return_value=top):
                self.assertIn("nothing was clicked", self.refusal("click", on="b1"))
                self.assertIn("nothing was clicked", self.refusal("click", at=(140, 220)))
        with mock.patch.object(self.mac, "at_point", return_value=[]):
            self.assertIn("nothing was clicked", self.refusal("click", on="b1"))
        self.assertEqual(self.mac.sent, [])

    def test_a_button_that_wasnt_on_the_list_is_never_clicked(self):
        self.mac.screen[0]["elements"].append(("AXButton", [150, 210, 400, 300]))       # a chat window over the page
        self.assertEqual(self.refusal("click", at=(400, 300)),
                         "The window isn't the way it was in the latest picture, so nothing was clicked. Call see, then "
                         "try again.")
        self.mac.screen[0]["elements"][-1] = ("AXButton", [90, 190, 300, 200])          # and now around the button
        self.mac._frames["word"] = [120, 210, 20, 20]
        self.mac.screen[0]["elements"].append(("AXStaticText", [120, 210, 20, 20]))
        self.mac.screen[0]["elements"].remove(PAGE["b1"])
        self.assertIn("nothing was clicked", self.refusal("click", on="word"))
        self.assertEqual(self.mac.sent, [])
        self.mac._frames["new"] = [90, 190, 300, 200]           # the next look lists it, so the safety check knows it
        self.mac.act("click", {"on": "word"})
        self.mac.act("click", {"at": (300, 300)})
        self.assertEqual([argv[2] for argv in self.mac.sent], ["130,220", "300,300"])

    def test_what_is_out_of_view_is_scrolled_to_first(self):
        self.mac.screen[0]["elements"] = [PAGE["b1"]]
        self.assertEqual(self.refusal("click", on="below"),
                         "That is outside the part of the window that shows, so nothing was clicked. Scroll to it, then "
                         "click it.")

    def test_an_open_menu_can_reach_past_its_window(self):
        self.mac.act("click", {"on": "item"})
        self.assertEqual([argv[2] for argv in self.mac.sent], ["200,860"])

    def test_an_unclear_click_is_sent_once(self):
        self.mac.fails = {"click --at": tv.Unconfirmed("It was dispatched, but not confirmed.")}
        with self.assertRaises(tv.Unconfirmed) as caught:
            self.mac.act("click", {"on": "b1"})
        self.assertIn("It may well have landed, so don't click again", str(caught.exception))
        self.assertEqual(len(self.mac.sent), 1)

    def test_an_old_peekaboo_says_that_it_cant(self):
        with mock.patch.object(self.mac, "_takes", side_effect=lambda command, flag: flag != "--input-strategy"):
            self.assertEqual(self.refusal("click", on="b1"),
                             "This Peekaboo can't send a real mouse click, so nothing was clicked.")


class WhatAClickIsJudgedBy(Gate):
    """The safety check goes by the button that a real mouse click presses, not only by what the model picked."""

    def setUp(self):
        super().setUp()
        self.asked = self.auto_answer("go")

    def ask(self, on, *elements):
        """What the cards asked before a click on this one."""
        self.backend.app = "Brave Browser"
        self.backend.elements = lambda: [{"id": key, "role": role, "label": label, "value": "", "frame": frame}
                                         for key, role, label, frame in elements]
        label = next(e[2] for e in elements if e[0] == on)
        self.model.script, before = [call("see"), call("click", on=on, label=label), say("Done.")], len(self.asked)
        self.engine.start("click it")
        self.wait_done()
        self.assertEqual([tool for tool, _ in self.backend.calls], ["click"], self.last_tool_results())
        self.backend.calls.clear()
        return [card["text"].split("?")[0] + "?" for card in self.asked[before:]]

    def test_a_word_or_a_picture_in_a_button_is_that_button(self):
        self.assertEqual(self.ask("t", ("b", "button", "Send now", [100, 100, 200, 40]), ("t", "text", "now", [150, 110, 60, 20])),
                         ['Click "Send now" in Brave Browser?'])
        self.assertEqual(self.ask("i", ("b", "button", "Connect", [100, 100, 200, 40]), ("i", "image", "plus", [110, 110, 20, 20])),
                         ['Click "Connect" in Brave Browser?'])
        self.assertEqual(self.ask("t", ("b", "link", "Open profile", [100, 100, 200, 40]), ("t", "text", "Jane", [150, 110, 60, 20])), [])

    def test_a_button_that_fills_the_same_place_counts_too(self):
        self.assertEqual(self.ask("r", ("r", "link", "Jane Doe", [100, 100, 200, 40]), ("b", "button", "Delete", [101, 100, 199, 40])),
                         ['Click "Delete" in Brave Browser?'])

    def test_a_button_inside_a_long_link_is_judged_by_its_own_name(self):
        self.assertEqual(self.ask("b", ("card", "link", "Jane posted: send me a note", [0, 0, 600, 300]),
                                  ("b", "button", "Like", [20, 250, 60, 30])), [])

    def test_a_go_for_such_a_click_still_finds_it(self):
        self.settings.update({"auto_mode": False})
        self.assertEqual(self.ask("t", ("b", "button", "Send now", [100, 100, 200, 40]), ("t", "text", "now", [150, 110, 60, 20])),
                         ['Click "Send now" in Brave Browser?'])


class Pointer(Screen):
    def look(self):
        answer = {"data": {"snapshot_id": "S", "coordinate_context": {"logical_bounds": WINDOW}, "ui_elements": [
            {"id": "b1", "role_description": "button", "label": "Open", "bounds": PAGE["b1"][1]}]}}
        with mock.patch.object(self.mac, "_run", return_value=json.dumps(answer)):
            return self.mac.see(None)["text"]

    def test_a_scroll_turns_the_wheel_over_the_middle_of_the_window(self):
        for _ in range(2):
            self.mac.act("scroll", {"direction": "down"})
        self.assertEqual([argv[:3] for argv in self.mac.sent], [["move", "--at", "500,430"], ["scroll", "--direction", "down"],
                                                               ["scroll", "--direction", "down"]])     # already there

    def turns(self, **args) -> str:
        self.mac.begin()                        # the window in front, at the size it has now
        self.mac.act("scroll", {"direction": "down", **args})
        sent = self.mac.sent[-1]
        return sent[sent.index("--amount") + 1]

    def test_a_scroll_in_a_browser_never_passes_what_no_look_showed(self):
        """1 turn of the wheel moved a page in Brave by 200 points, so 5 turns went past what a window of 939 shows."""
        for high, amount, turns in ((939, 5, 3), (939, 2, 1), (939, 15, 9), (600, 5, 2), (1440, 5, 5), (300, 5, 1)):
            with mock.patch.object(tv, "front_frame", return_value=(0, 30, 1000, high)):
                self.assertEqual(self.turns(amount=amount), str(turns), (high, amount))
            if amount == 5 and high >= 500:
                self.assertLess(turns * self.mac.WHEEL_TURN, high - 115)      # 115 is the browser's own bars
        with mock.patch.object(tv, "front_frame", return_value=(0, 30, 1000, 939)):
            self.assertEqual(self.turns(), "3")                               # what a model or "scroll down" leaves out

    def test_a_scroll_in_a_mac_app_is_as_far_as_before(self):
        self.mac._process = (BRAVE, "/System/Applications/Notes.app")
        with mock.patch.object(self.mac, "front_app", return_value="Notes"):
            self.assertEqual(self.turns(), "5")

    def test_a_scroll_looks_for_a_place_nothing_lies_over(self):
        self.mac.screen.insert(0, window(BUBBLE, [400, 300, 300, 200]))
        self.mac.act("scroll", {"direction": "up"})
        self.assertEqual(self.mac.sent[0][:3], ["move", "--at", "500,630"])
        self.mac.sent, self.mac.screen[0]["frame"] = [], [0, 0, 1000, 900]
        self.mac.act("scroll", {"direction": "up"})
        self.assertEqual([argv[0] for argv in self.mac.sent], ["move", "scroll"])
        self.assertEqual(self.mac.ways, [False, True, False])   # it covered the whole window, so it stepped aside
        self.mac.sent, self.mac.screen[0]["pid"] = [], SLACK
        self.assertIn("A window of Slack lies over your window, so nothing was scrolled.",
                      self.refusal("scroll", direction="up"))
        self.assertEqual(self.mac.sent, [])

    def test_only_the_owners_own_pointer_means_this_one(self):
        self.mac.mouse = (140, 220)
        self.assertIn("Mouse pointer: over b1", self.look())
        self.mac.act("click", {"on": "b1"})
        self.assertNotIn("Mouse pointer", self.look())          # Lurch put it there
        self.mac.mouse = (120, 210)
        self.assertIn("Mouse pointer: over b1", self.look())    # and now the owner moved it


class MisheardNames(Screen):
    def test_the_answer_names_the_app_that_sounds_like_it(self):
        self.mac.fails = {"app launch": tv.ToolError("The screen tool failed: Application 'Wave' not found")}
        for said, want in (("Wave", "Brave Browser"), ("Wave Browser", "Brave Browser"), ("Note", "Notes"),
                           ("Photo Boot", "Photo Booth")):
            self.assertEqual(self.refusal("open_app", name=said), f"No app is called {said}. {want} sounds most like it.")
        self.assertEqual(self.refusal("open_app", name="Zoom Info"),
                         "No app is called Zoom Info. These are open: Brave Browser, Slack, Lurch.")

    def test_another_failure_keeps_its_own_words(self):
        self.mac.fails = {"app launch": tv.ToolError("The screen tool took too long.")}
        self.assertEqual(self.refusal("open_app", name="Notes"), "The screen tool took too long.")


class MakingWay(Base):
    def test_the_desktop_apps_page_hears_of_it_at_once(self):
        backend = tv.DryRunBackend()
        self.assertFalse(backend.make_way(True))                # in a browser tab there is no bubble to move
        engine = tv.Engine(settings=self.settings, backend=backend, port=0, app_key="k")
        self.addCleanup(engine.stop)
        before = engine.hub.state()
        self.assertFalse(before["bubble_aside"])
        self.assertTrue(backend.make_way(True))
        self.assertTrue(engine.hub.state()["bubble_aside"])
        self.assertGreater(engine.hub.state()["seq"], before["seq"])
        backend.make_way(False)
        self.assertFalse(engine.hub.state()["bubble_aside"])


class WhatMacosSays(unittest.TestCase):
    """The questions themselves, put to stand-ins for macOS's 2 libraries."""

    def test_it_reads_what_is_at_a_point_and_lets_go_of_every_answer(self):
        made, given = [], []

        def new(value=None):
            made.append(value)
            return len(made)                                    # a reference is the place of what it stands for, plus 1
        page = {"AXRole": "AXWebArea", "AXPosition": (0, 30), "AXSize": (1000, 800)}
        link = {"AXRole": "AXLink", "AXPosition": (100, 200), "AXSize": (80, 40), "AXParent": page}
        helper = {"AXWindow": {"pid": BRAVE}, "pid": 4242}      # a page's contents live in another process
        ax, cf = mock.MagicMock(), mock.MagicMock()

        def give(out, value):
            given.append(new(value))
            out._obj.value = given[-1]
            return 0

        def read(element, name, out):
            known = made[element - 1]
            return give(out, known[made[name - 1]]) if known and made[name - 1] in known else -25212

        def number_pair(value, kind, out):
            out._obj[0], out._obj[1] = made[value - 1]
            return True

        def words(value, text, size, encoding):
            text.value = made[value - 1].encode()
            return True

        def pid_of(element, out):
            out._obj.value = made[element - 1]["pid"]
            return 0
        ax.AXUIElementCreateApplication.side_effect = lambda pid: new({"app": pid})
        ax.AXUIElementCreateSystemWide.side_effect = lambda: new({"app": None})
        guesses = [page, link, link]                            # what the app answers, 1 for each question

        def at(root, x, y, out):
            return give(out, guesses.pop(0) if made[root - 1]["app"] else helper)
        ax.AXUIElementCopyElementAtPosition.side_effect = at
        ax.AXUIElementCopyAttributeValue.side_effect = read
        ax.AXUIElementGetPid.side_effect = pid_of
        ax.AXValueGetValue.side_effect = number_pair
        cf.CFStringCreateWithCString.side_effect = lambda _, name, encoding: new(name.decode())
        cf.CFStringGetCString.side_effect = words
        cf.CFGetTypeID.side_effect = lambda value: isinstance(made[value - 1], str)
        cf.CFStringGetTypeID.return_value = True
        with mock.patch("ctypes.CDLL", side_effect=lambda path: ax if "ApplicationServices" in path else cf):
            self.assertEqual(scratch_home.REAL["on_top"]((140, 220)), BRAVE)
            self.assertEqual(scratch_home.REAL["at_point"](BRAVE, (140, 220)),
                             [("AXLink", (100, 200, 80, 40)), ("AXWebArea", (0, 30, 1000, 800))])
        self.assertEqual(guesses, [])                           # the first answer was a guess, and 2 agreed after it
        self.assertEqual(sorted(c.args[0] for c in cf.CFRelease.call_args_list), list(range(1, len(made) + 1)))

    def test_no_answer_is_never_an_error(self):
        with mock.patch("ctypes.CDLL", side_effect=OSError("no such library")):
            self.assertIsNone(scratch_home.REAL["on_top"]((1, 1)))
            self.assertEqual(scratch_home.REAL["at_point"](BRAVE, (1, 1)), [])
            self.assertIsNone(tv.front_frame(BRAVE))


if __name__ == "__main__":
    unittest.main()
