"""Tests for the Mac that Lurch and its owner use at the same time: 1 keyboard, 1 pointer, 1 window in front.

On 2026-12-23 typing into a new note failed 3 times, because the owner was typing in another window meanwhile. Here
macOS, Peekaboo and the owner are stand-ins. The stand-in writes down which window every key press, click and turn of
the wheel lands in, so each test can say that none of Lurch's reached the wrong one. Nothing is typed or clicked.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402
import lurch as tv  # noqa: E402
import real_shared_keyboard  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

NOTES, CHAT, LURCH, SLACK, TIMER = 11, 22, 33, 44, 55
APPS = {NOTES: "Notes", CHAT: "Chat", LURCH: "Lurch", SLACK: "Slack", TIMER: "Timer"}
ENDLESS = "a" * 5000                            # typing for 100 seconds: no busy Mac makes a test outlast it
CHROMIUM = (SLACK,)
NOTE, OTHER = 101, 201                      # the window Lurch works in, and the owner's
FIELD = (20, 100, 400, 300)                 # the text field of each window
BUTTON = (450, 100, 80, 40)
UNSURE = "The screen tool failed: Type outcome is indeterminate: At least 3 input unit(s) were emitted."


def inside(frame, point):
    return frame[0] <= point[0] <= frame[0] + frame[2] and frame[1] <= point[1] <= frame[1] + frame[3]


class Board:
    """The owner's clipboard. `held` is what is on it."""

    def __init__(self, words):
        self.held, self.number, self.closed = self.of(words), 1, False

    @staticmethod
    def of(words):
        return [[("public.utf8-plain-text", words.encode()), ("public.rtf", b"bold " + words.encode())]]

    def count(self):
        return self.number

    def read(self):
        return None if self.closed else self.held

    def write(self, held):
        self.held, self.number = held, self.number + 1
        return self.number

    def words(self):
        return self.held[0][0][1].decode()


class SharedMac(tv.PeekabooBackend):
    """Windows, the front one first, with a text field and a button in each. `landed` is every input of Lurch's:
    its kind, the window it reached, and what it was. `theirs` is the same for the owner."""
    settle = QUICK_WAIT = 0.0
    PAUSE, OWNER_WAIT, LAUNCH_WAIT, BUBBLE_WAIT, PAGE_LONGEST = 0.12, 0.5, 0.4, 0.1, 0.1

    def __init__(self, folder):
        super().__init__(tv.Settings(), Path(folder) / "shots")
        self.screen = [self.window(NOTE, NOTES, "Groceries"), self.window(OTHER, CHAT, "Team")]
        self.away: list[dict] = []              # minimized, hidden or on another desktop
        self.landed, self.theirs, self.asked, self.told = [], [], [], []
        self.last = {}                          # when each kind of input last came, whoever it came from
        self.plan: list[tuple] = []             # (when, what the owner does), soonest first
        self.during: dict[str, object] = {}     # what happens as a Peekaboo command begins, once
        self.secret = self.holder = None        # who has Secure Input on, and a panel that has the keyboard
        self.inserts = self.presses = True      # whether macOS puts text in and presses buttons without the keyboard
        self.prefers, self.deaf = None, False   # the window a look with no target shows, and whether one with a target fails
        self.cut_after = None                   # letters that go out before `during` happens
        self.mouse, self.covers, self.aside = (900, 900), [], False
        self.tell = self.told.append
        self.board, self.COPY_WAIT, self.PASTE_WAIT = Board("the owner's"), 0.1, 0.0

    @staticmethod
    def window(number, pid, title="", frame=(0, 30, 600, 500), **more):
        return {"id": number, "pid": pid, "app": APPS[pid], "title": title, "frame": frame, "text": "", "at": (0, 0),
                "role": "AXTextArea", "secret": False, **more}

    # -- the owner
    def owner(self, *kinds):
        for kind in kinds:
            self.last[kind] = time.time()

    def owner_clicks_into(self, number):
        self.front(number)
        self.owner("buttons")

    def owner_types(self, letters, after=0.0, every=0.05):
        """These letters, 1 after the other. Each lands in the window that is in front at that moment."""
        self.plan += [(time.time() + after + every * n, letter) for n, letter in enumerate(letters)]

    def catch_up(self):
        while self.plan and self.plan[0][0] <= time.time():
            when, letter = self.plan.pop(0)
            self.last["keys"] = when
            self.theirs.append((self.screen[0]["id"], letter))

    # -- macOS
    def front(self, number):
        there = next(w for w in self.screen if w["id"] == number)
        self.screen.remove(there)
        self.screen.insert(0, there)

    def by_id(self, number):
        return next((w for w in self.screen if w["id"] == number), None)

    def front_app(self):
        self.catch_up()
        pid = self.screen[0]["pid"]
        self._process = (pid, f"/Applications/{APPS[pid]}.app")
        return APPS[pid]

    def desk(self):
        self.catch_up()
        return [{k: w[k] for k in ("id", "pid", "app", "title", "frame")} for w in self.screen]

    def open_apps(self):
        return {w["app"]: w["pid"] for w in self.screen + self.away}

    def windows(self, app):
        return [{"id": w["id"], "app": app, "title": w["title"], "shown": w in self.screen}
                for w in self.screen + self.away if w["pid"] == app]

    def pointer(self):
        return self.mouse

    def make_way(self, on):
        self.aside = on
        return True

    def of(self, pid):
        return next((w for w in self.screen if w["pid"] == pid), None)

    def answers(self):
        def ago(events, states=(1,)):
            self.catch_up()
            kind = next(k for k, v in tv.Hands.EVENTS.items() if v == events)
            return time.time() - self.last.get(kind, 0.0)

        def field(pid):
            w = self.of(pid)
            return w and {"role": w["role"], "secret": w["secret"], "frame": FIELD, "window": w["frame"],
                          "text": w["text"], "at": w["at"], "takes": True}

        def insert(pid, frame, text):
            if self.inserts and pid not in CHROMIUM:
                self.put_in(self.of(pid), text)
            return self.inserts or pid in CHROMIUM          # Chromium says yes and does nothing

        def press(pid, points, frame, window, known):
            if self.presses:
                self.asked.append(["AXPress", self.of(pid)["id"]])
                self.happens("AXPress")
            return "done" if self.presses else "no"

        def on_top(point):
            if self.covers and not self.aside and any(inside(c, point) for c in self.covers):
                return LURCH
            return next((w["pid"] for w in self.screen if inside(w["frame"], point)), None)
        return {"seconds_since": ago, "focused_field": field, "insert_text": insert, "press_at": press, "on_top": on_top,
                "at_point": lambda pid, point: [("AXButton", BUTTON)] if inside(BUTTON, point) else [("AXGroup", FIELD)],
                "front_frame": lambda pid: self.of(pid) and self.of(pid)["frame"],
                "secure_input": lambda: self.secret, "keyboard_owner": lambda: self.holder,
                "bundle_of": lambda pid: f"/Applications/{APPS[pid]}.app", "ask_app_role": lambda pid: True,
                "built_on_chromium": lambda bundle: "Slack" in (bundle or ""), "front_document": lambda pid: None,
                "displays": lambda: [(0, 0, 1500, 900)],
                "screens": lambda: [{"frame": [0, 0, 1500, 900], "main": True, "builtin": True}]}

    @staticmethod
    def put_in(w, text):
        start, length = w["at"]
        w["text"] = w["text"][:start] + text + w["text"][start + length:]
        w["at"] = (start + len(text), 0)

    # -- Peekaboo
    def _takes(self, command, flag):
        return True

    def happens(self, command):
        self.catch_up()
        event = self.during.pop(command, None)
        if event:
            event()

    def _run(self, argv, timeout=40.0, tail=None, until=None):
        self.asked.append(list(argv))
        option = {argv[i]: argv[i + 1] for i in range(len(argv) - 1)}
        what = " ".join(argv[:2]) if argv[0] in ("window", "app", "menu") else argv[0]
        aim = int(option.get("--window-id", 0))
        if what != "type":
            self.happens(what)
        if what == "window focus":
            if not self.by_id(aim):
                raise tv.ToolError("The screen tool failed: window not found")
            self.front(aim)
        elif what in ("type", "press") and aim and self.screen[0]["id"] != aim:
            self.front(aim) if self.by_id(aim) else None        # `--foreground --window-id` brings it to the front first
        if what == "type":
            if "--snapshot" in argv and self.screen[0]["id"] != self.pinned:
                raise tv.ToolError("The screen tool failed: Exact-window keyboard focus is not on the target window")
            for n, letter in enumerate(tail[-1]):
                if n == (self.cut_after or 0):
                    self.happens("type")
                self.landed.append(("key", self.screen[0]["id"], letter))
                self.put_in(self.screen[0], letter)
            self.last["keys"] = time.time()
        elif what == "press":
            self.landed += [("key", self.screen[0]["id"], argv[1])] * int(option.get("--count", 1))
            if argv[1] in ("cmd+c", "cmd+x") and self.screen[0].get("selected"):
                self.board.write(Board.of(self.screen[0]["selected"]))
            elif argv[1] == "cmd+v":
                self.put_in(self.screen[0], self.board.words())
            self.last["keys"] = time.time()
        elif what in ("click", "move"):
            if "--on" in argv:
                raise tv.ToolError("The screen tool failed: No pressable accessibility element was found")
            self.mouse = tuple(int(n) for n in option["--at"].split(","))
            self.last["buttons" if what == "click" else "moves"] = time.time()
            if what == "click":
                hit = next(w for w in self.screen if inside(w["frame"], self.mouse))
                self.landed.append(("click", hit["id"], self.mouse))
                self.front(hit["id"])
        elif what == "scroll":
            self.landed.append(("wheel", next(w for w in self.screen if inside(w["frame"], self.mouse))["id"], ""))
        elif what == "menu click":
            self.landed.append(("menu", self.of(next(p for p, a in APPS.items() if a == option["--app"]))["id"], ""))
        elif what == "app launch":
            pid = next(p for p, a in APPS.items() if a == argv[2])
            if not self.of(pid):
                self.screen.append(self.window(900 + pid, pid))
            self.front(self.of(pid)["id"])
        elif what == "set-value":
            self.of(NOTES)["text"] = tail[-1]
        elif what == "see":
            if aim and self.deaf:
                raise tv.ToolError("The screen tool failed: the window can't be captured")
            w = self.by_id(aim or self.prefers) or self.screen[0]
            self.pinned = w["id"]
            return json.dumps({"data": {
                "snapshot_id": "S", "window_title": w["title"], "application_name": w["app"],
                "coordinate_context": {"window": {"window_id": w["id"]}, "logical_bounds": [list(w["frame"][:2]), list(w["frame"][2:])]},
                "ui_elements": [{"id": "t1", "role_description": "text area", "label": "Body",
                                 "bounds": [list(FIELD[:2]), list(FIELD[2:])]},
                                {"id": "b1", "role_description": "button", "label": "Done",
                                 "bounds": [list(BUTTON[:2]), list(BUTTON[2:])]}]}})
        return "{}"


class Shared(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tv-test-")
        self.addCleanup(folder.cleanup)
        self.mac = SharedMac(folder.name)
        for name, stand_in in self.mac.answers().items():
            patch = mock.patch.object(tv, name, side_effect=stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.mac.begin()
        self.mac.see()
        self.mac.asked.clear()

    def refusal(self, tool, kind=tv.ToolError, **args):
        with self.assertRaises(kind) as caught:
            self.mac.act(tool, args)
        return str(caught.exception)

    def only_in(self, number=NOTE):
        """Every input of Lurch's reached this window, and no other."""
        self.assertEqual({where for _, where, _ in self.mac.landed} - {number}, set())

    def keys(self) -> list:
        return [what for kind, _, what in self.mac.landed if kind == "key"]

    def text(self, number=NOTE) -> str:
        return self.mac.by_id(number)["text"]

    def in_front(self) -> int:
        return self.mac.screen[0]["id"]


class TypingBesideTheOwner(Shared):
    def test_text_goes_in_without_the_keyboard_when_the_owner_is_in_another_window(self):
        self.mac.by_id(NOTE).update(text="eggs\n", at=(5, 0))
        self.mac.owner_clicks_into(OTHER)
        self.mac.owner_types("hello " * 20, every=0.01)                 # and they never stop
        self.mac.act("type_text", {"text": "oat milk"})
        self.assertEqual(self.text(), "eggs\noat milk")                 # what was there stays
        self.assertEqual((self.mac.landed, self.in_front()), ([], OTHER))

    def test_real_keys_wait_for_a_pause_and_the_owner_gets_their_window_back(self):
        for app in ("the field refuses", "press_return"):
            with self.subTest(app=app):
                self.mac.inserts = app == "press_return"
                self.mac.by_id(NOTE).update(text="eggs", at=(4, 0))
                self.mac.landed.clear(), self.mac.told.clear()
                self.mac.owner_clicks_into(OTHER)
                self.mac.owner_types("see you", every=0.02)
                self.mac.act("type_text", {"text": ", milk", "press_return": app == "press_return"})
                self.assertEqual(self.keys(), ["cmd+v"] + ["return"] * (app == "press_return"))
                self.only_in()
                self.assertEqual(self.text(), "eggs, milk")
                self.assertEqual({where for where, _ in self.mac.theirs}, {OTHER})
                self.assertEqual(self.in_front(), OTHER)
                self.assertEqual(self.mac.told, ["Waiting for a pause in your typing", None])
                self.assertGreater(self.mac.waited, 0.1)

    def test_an_owner_who_never_pauses_is_never_interrupted(self):
        self.mac.inserts = False
        self.mac.by_id(NOTE)["text"] = "eggs"                           # so writing the field anew is out as well
        self.mac.owner_clicks_into(OTHER)
        self.mac.owner_types(ENDLESS, every=0.02)
        for tool, args in (("type_text", {"text": "milk"}), ("press", {"key": "return"}), ("hotkey", {"keys": "cmd,w"}),
                           ("scroll", {}), ("menu_click", {"app": "Notes", "path": "File > Close"}),
                           ("open_app", {"name": "Notes"})):
            with self.subTest(tool=tool):
                said = self.refusal(tool, **args)
                self.assertIn("The owner is using the keyboard or the mouse right now, so nothing was ", said)
                self.assertIn("If that fails too, do not try again", said)
        self.assertEqual((self.mac.landed, self.in_front()), ([], OTHER))
        self.assertEqual({where for where, _ in self.mac.theirs}, {OTHER})

    def test_an_app_that_ignores_the_text_gets_real_keys(self):
        self.mac.screen = [self.mac.window(301, SLACK, "General"), self.mac.window(OTHER, CHAT)]
        self.mac.begin()
        self.mac.see()
        self.mac.owner_clicks_into(OTHER)
        self.mac.act("type_text", {"text": "on my way"})
        self.assertEqual((self.text(301), self.text(OTHER)), ("on my way", ""))
        self.only_in(301)

    def test_a_field_of_1_line_is_written_with_set_value(self):
        self.mac.inserts = False
        self.mac.by_id(NOTE).update(role="AXTextField", text="old ", at=(4, 0))
        self.mac.owner_clicks_into(OTHER)
        self.mac.act("type_text", {"text": "name"})
        self.assertEqual((self.text(), self.mac.landed, self.mac.asked[-1][:3]),
                         ("old name", [], ["set-value", "--on", "t1"]))

    def test_nothing_is_put_into_a_password_field(self):
        self.mac.by_id(NOTE)["secret"] = True
        self.mac.owner_clicks_into(OTHER)
        self.assertIn("password field", self.refusal("type_text", text="abc"))
        self.assertEqual((self.text(), self.mac.landed), ("", []))

    def test_the_owner_comes_back_to_their_typing_as_the_window_moves(self):
        """They stop for a moment, Lurch's window comes up, and their next letter is due. That 1 letter can't be held
        back, so nothing is typed after it, they get their window back, and the model is told to look."""
        self.mac.inserts = False
        self.mac.by_id(NOTE)["text"] = "eggs"
        self.mac.owner_clicks_into(OTHER)
        self.mac.during["window focus"] = lambda: self.mac.owner_types("x")
        said = self.refusal("type_text", text="milk")
        self.assertIn("The owner began to type or click again, so nothing was typed. A letter or a Return of theirs may "
                      'have landed in "Groceries" of Notes.', said)
        self.assertEqual((self.mac.landed, self.in_front()), ([], OTHER))


class Clock:
    """A clock of the test's own, which moves only when somebody waits, so a busy Mac doesn't move what happens past
    a limit of Lurch's. `due` is what happens once it gets to a time, soonest first."""

    def __init__(self):
        self.now, self.due = time.time(), []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        while self.due and self.due[0][0] <= self.now:
            self.due.pop(0)[1]()

    def after(self, seconds, what):
        self.due.append((self.now + seconds, what))
        self.due.sort(key=lambda each: each[0])


class ATextGoesInWhole(Shared):
    """On 2026-12-24 a text of 243 letters took 29 seconds, letter by letter. The owner's clipboard is borrowed for it."""

    def refuses(self, late=None):
        """A field that takes no paste, or 1 that takes what is on the clipboard this many seconds later, by a clock
        that moves only when Lurch waits."""
        if late is not None:
            clock = Clock()
            for name in ("time", "sleep"):
                patch = mock.patch.object(time, name, getattr(clock, name))
                patch.start()
                self.addCleanup(patch.stop)

        def paste():
            put_in, self.mac.put_in = self.mac.put_in, lambda *_: setattr(self.mac, "put_in", put_in)
            if late is not None:
                clock.after(late, lambda: put_in(self.mac.by_id(NOTE), self.mac.board.words()))
        self.mac.during["press"] = paste

    def test_it_is_1_paste_and_the_owners_clipboard_is_as_it_was(self):
        before, put = self.mac.board.held, []
        write = self.mac.board.write
        with mock.patch.object(self.mac.board, "write", side_effect=lambda held: (put.append(held), write(held))[1]):
            self.assertEqual(self.mac.act("type_text", {"text": "a line, and 1 more\nbelow", "press_return": True}), "Done.")
        self.assertEqual((self.text(), self.keys()), ("a line, and 1 more\nbelow", ["cmd+v", "return"]))
        self.assertEqual((self.mac.board.held, self.mac.by_letters), (before, ""))
        self.assertEqual([[kind for kind, _ in item] for item in put[0]],           # plain, and marked for clipboard histories
                         [["public.utf8-plain-text", "org.nspasteboard.TransientType", "org.nspasteboard.ConcealedType"]])

    def test_what_the_owner_copies_meanwhile_stays(self):
        self.mac.during["press"] = lambda: self.mac.board.write(Board.of("newer"))
        self.refusal("type_text", tv.Unconfirmed, text="milk", press_return=True)
        self.assertEqual((self.mac.board.words(), "return" in self.keys()), ("newer", False))

    def test_a_field_that_refuses_a_paste_is_typed_in_and_the_answer_says_so(self):
        self.mac.by_id(NOTE).update(role="AXTextField")
        self.refuses()
        said = self.mac.act("type_text", {"text": "milk", "press_return": True})
        self.assertEqual((self.text(), self.keys()), ("milk", ["cmd+v", *"milk", "return"]))
        self.assertIn("typed letter by letter, because the field didn't take it as a paste", said)
        self.assertEqual((self.mac.by_letters, self.mac.board.words()), ("the field didn't take it as a paste", "the owner's"))

    def test_an_area_that_goes_on_reading_as_empty_gets_no_second_text_until_the_step_comes_again(self):
        """Some editors draw their own text and always say they are empty: then letters after the paste would double it."""
        self.refuses()
        said = self.refusal("type_text", tv.Unconfirmed, text="milk", press_return=True)
        self.assertIn("still reads as empty, as some editors always do, so Return wasn't pressed", said)
        self.assertEqual(self.keys(), ["cmd+v"])
        self.mac.act("type_text", {"text": "milk", "press_return": True})
        self.assertEqual((self.text(), self.keys()), ("milk", ["cmd+v", *"milk", "return"]))

    def test_a_paste_that_lands_after_the_clipboard_went_back_is_never_sent(self):
        """It holds the owner's own words then. Return would send them."""
        self.mac.PASTE_WAIT = 0.2
        self.refuses(late=0.3)
        said = self.refusal("type_text", tv.Unconfirmed, text="milk", press_return=True)
        self.assertIn("It may be what the owner had on their clipboard", said)
        self.assertEqual((self.text(), self.keys()), ("the owner's", ["cmd+v"]))

    def test_what_a_search_field_held_makes_way_and_the_same_word_goes_in_again(self):
        run = self.mac._run

        def selects(argv, tail=None, **more):
            said = run(argv, tail=tail, **more)
            if argv[:2] == ["press", "cmd+a"]:
                self.mac.by_id(NOTE)["at"] = (0, len(self.text()))
            return said
        self.mac._run = selects
        for held, text in (("milk", "eggs"), ("oat milk", "milk"), ("milk", "milk")):
            with self.subTest(held=held, text=text):
                self.mac.by_id(NOTE).update(role="AXTextField", text=held, at=(len(held), 0))
                self.mac.landed.clear()
                self.mac.act("type_text", {"text": text, "replace": True})
                self.assertEqual((self.text(), self.keys()), (text, ["cmd+a", "cmd+v"]))

    def test_a_paste_that_the_owners_click_took_along_is_told_and_goes_out_again(self):
        """They click in the very moment of the paste. Peekaboo brings Lurch's window back first; Lurch's own keys can't."""
        self.mac.during["press"] = lambda: self.mac.owner_clicks_into(OTHER)
        said = self.mac.act("type_text", {"text": "milk"})
        self.assertEqual((self.text(), self.mac.board.words()), ("milk", "the owner's"))
        self.assertEqual("Up to 4 letters may have landed in the owner's window" in said, self.text(OTHER) == "milk")

    def test_a_password_field_gets_nothing(self):
        self.mac.by_id(NOTE)["secret"] = True
        self.assertIn("password field", self.refusal("type_text", text="abc"))
        self.assertEqual((self.keys(), self.mac.board.number), ([], 1))

    def test_with_no_text_field_the_keys_are_pressed(self):
        """A calculator, or a page that takes single letters as commands: a paste would do something else there."""
        with mock.patch.object(tv, "focused_field", return_value=None):
            said = self.mac.act("type_text", {"text": "7*6"})
        self.assertEqual((self.keys(), self.mac.board.number), ([*"7*6"], 1))
        self.assertIn("letter by letter, because no text field that can be read has the keyboard", said)

    def test_a_line_break_at_the_end_is_a_return(self):
        self.mac.act("type_text", {"text": "milk\n"})
        self.assertEqual((self.text(), self.keys()), ("milk", ["cmd+v", "return"]))


class TypingThatIsCutShort(Shared):
    """Letter by letter, which is what is left when the owner's clipboard can't be kept."""
    LONG = "".join(f"line {n} of the list, " for n in range(24))       # 3 parts

    def setUp(self):
        super().setUp()
        self.mac.board.closed = True

    def test_a_long_text_goes_on_where_the_owner_cut_in(self):
        self.mac._run(["see"])
        self.mac.snapshot = None                                        # so it goes out in parts
        types, parts = self.mac._keys, []

        def after_a_part(argv, tail=None):
            types(argv, tail=tail)
            parts.append(tail[-1])
            if len(parts) == 1:
                self.mac.owner_clicks_into(OTHER)
        with mock.patch.object(self.mac, "_keys", side_effect=after_a_part):
            self.mac.act("type_text", {"text": self.LONG})
        self.assertEqual(self.text(), self.LONG)                        # each letter once
        self.assertEqual((self.text(OTHER), "".join(parts)), ("", self.LONG))
        self.only_in()
        self.assertEqual(self.in_front(), OTHER)

    def test_letters_that_strayed_are_counted_and_never_taken_back(self):
        """A click in the middle of a part: Peekaboo has the part already, so its last letters land beside it."""
        self.mac.snapshot, self.mac.cut_after = None, 150
        self.mac.during["type"] = lambda: (self.mac.owner_clicks_into(OTHER), self.mac.owner_types(ENDLESS, every=0.02))
        said = self.refusal("type_text", tv.Unconfirmed, text=self.LONG)
        strayed = len(self.text(OTHER))
        self.assertGreater(strayed, 0)
        self.assertEqual(self.text(), self.LONG[:150])
        self.assertIn(f"the first 150 of the {len(self.LONG)} characters are in \"Groceries\" of Notes", said)
        self.assertIn(f"Up to {strayed} letters may have landed in the owner's window", said)
        self.assertNotIn("delete", self.keys())

    def test_the_owner_hears_of_stray_letters_when_the_rest_went_well_too(self):
        self.mac.snapshot, self.mac.cut_after = None, 150
        self.mac.during["type"] = lambda: self.mac.owner_clicks_into(OTHER)
        said = self.mac.act("type_text", {"text": self.LONG})
        strayed = len(self.text(OTHER))
        self.assertEqual((self.text(), strayed > 0), (self.LONG, True))
        self.assertIn(f"Up to {strayed} letters may have landed in the owner's window", said)

    def test_what_cant_be_read_is_never_typed_again(self):
        with mock.patch.object(tv, "focused_field", return_value=None):
            self.mac.during["type"] = lambda: self.mac.owner_clicks_into(OTHER)
            with mock.patch.object(self.mac, "_letters", side_effect=tv.CutShort(UNSURE)) as letters:
                said = self.refusal("type_text", tv.Unconfirmed, text="oat milk")
        self.assertEqual(letters.call_count, 1)
        self.assertIn('At least 3 of the 8 characters went out, meant for "Groceries" of Notes', said)

    def test_return_stays_away_when_the_owner_left_after_the_text(self):
        letters = self.mac._letters

        def then_they_leave(text, fresh):
            letters(text, fresh)
            self.mac.owner_clicks_into(OTHER)
            self.mac.owner_types(ENDLESS, every=0.02)
        with mock.patch.object(self.mac, "_letters", side_effect=then_they_leave):
            said = self.refusal("type_text", tv.Unconfirmed, text="milk", press_return=True)
        self.assertEqual((self.text(), "return" in self.keys()), ("milk", False))
        self.assertIn("Return wasn't pressed", said)
        self.only_in()

    def test_a_row_of_key_presses_stops_when_the_owner_leaves(self):
        press, sent = self.mac._keys, []

        def once(argv, tail=None):
            press(argv, tail)
            sent.append(argv)
            if len(sent) == 2:
                self.mac.owner_clicks_into(OTHER)
        with mock.patch.object(self.mac, "_keys", side_effect=once):
            self.assertIn("2 of the 9 key presses went out. Then Chat is in front",
                          self.refusal("press", tv.Unconfirmed, key="delete", count=9))
        self.assertEqual(self.keys(), ["delete"] * 2)
        self.only_in()


class WhoHasTheKeyboard(Shared):
    KEYS = (("type_text", {"text": "milk", "press_return": True}), ("press", {"key": "return"}), ("hotkey", {"keys": "cmd,w"}),
            ("hotkey", {"keys": "cmd,q"}))

    def test_a_question_that_came_up_by_itself_gets_no_key(self):
        """No key press or click of the owner's, and another window has the keyboard: a question, a sheet, an alert."""
        for pid in (NOTES, CHAT):
            self.mac.screen.insert(0, self.mac.window(150, pid, "Delete this note?", (100, 200, 300, 120)))
            for tool, args in self.KEYS:
                with self.subTest(pid=pid, tool=tool):
                    self.assertIn("Since your latest look something has changed", self.refusal(tool, **args))
            del self.mac.screen[0]
        self.assertEqual(self.mac.landed, [])

    def test_after_a_look_the_question_is_the_window_it_works_in(self):
        self.mac.screen.insert(0, self.mac.window(150, NOTES, "Delete this note?", (100, 200, 300, 120)))
        self.mac.see()
        self.mac.act("press", {"key": "return"})
        self.assertEqual(self.mac.landed, [("key", 150, "return")])

    def test_a_shortcut_that_closes_or_quits_reaches_only_its_own_window(self):
        self.mac.owner_clicks_into(OTHER)
        for tool, args in self.KEYS[1:]:
            self.mac.act(tool, args)
        self.assertEqual(self.mac.landed, [("key", NOTE, key) for key in ("return", "cmd+w", "cmd+q")])
        self.assertEqual(self.in_front(), OTHER)

    def test_another_window_of_the_same_app_is_the_owners_too(self):
        self.mac.screen.append(self.mac.window(102, NOTES, "Diary", (700, 30, 600, 500)))
        self.mac.owner_clicks_into(102)
        self.mac.act("press", {"key": "delete"})
        self.assertEqual((self.mac.landed, self.in_front()), ([("key", NOTE, "delete")], 102))

    def test_a_menu_command_acts_on_lurchs_window(self):
        self.mac.owner_clicks_into(OTHER)
        self.mac.act("menu_click", {"app": "Notes", "path": "File > Close"})
        self.assertEqual((self.mac.landed, self.in_front()), ([("menu", NOTE, "")], OTHER))

    def test_with_lurchs_own_window_in_front_the_keys_still_go_to_the_note(self):
        self.mac.screen.append(self.mac.window(301, LURCH, "Settings"))
        self.mac.owner_clicks_into(301)
        self.mac.act("press", {"key": "return"})
        self.assertEqual((self.mac.landed, self.in_front()), ([("key", NOTE, "return")], 301))

    def test_a_floating_panel_that_holds_the_keyboard_gets_no_key(self):
        self.mac.holder = SLACK
        self.assertIn("a floating panel", self.refusal("press", key="return"))
        self.assertEqual(self.mac.landed, [])

    def test_a_window_that_is_closed_or_put_away_is_named_and_gets_nothing(self):
        gone = self.mac.by_id(NOTE)
        self.mac.owner_clicks_into(OTHER)
        self.mac.screen.remove(gone)
        for away, says in (([gone], "is in the Dock, hidden or on another desktop"), ([], "is closed")):
            self.mac.away = away
            for tool, args in (*self.KEYS, ("scroll", {})):
                with self.subTest(tool=tool, says=says):
                    said = self.refusal(tool, **args)
                    self.assertIn(f'Your window, "Groceries" of Notes, {says}', said)
                    self.assertIn("Call open_app", said)
            with self.assertRaises(tv.ToolError):
                self.mac.see()
        self.assertEqual((self.mac.landed, self.in_front()), ([], OTHER))

    def test_a_window_on_another_screen_is_reached_like_any_other(self):
        self.mac.by_id(NOTE)["frame"] = (-1500, 30, 600, 500)
        self.mac.owner_clicks_into(OTHER)
        self.mac.act("press", {"key": "return"})
        self.assertEqual(self.mac.landed, [("key", NOTE, "return")])

    def test_secure_input_holds_every_key_and_says_who_has_it(self):
        self.mac.owner_clicks_into(OTHER)
        self.mac.secret = CHAT
        for tool, args in self.KEYS:
            with self.subTest(tool=tool):
                said = self.refusal(tool, **args)
                self.assertIn("A password field in Chat holds the keyboard", said)
        self.assertEqual((self.mac.landed, self.in_front()), ([], OTHER))
        self.assertIn("Waiting for a password field", self.mac.told)
        self.mac.act("type_text", {"text": "milk"})                     # this way needs no key press
        self.assertEqual((self.text(), self.mac.landed), ("milk", []))

    def test_stop_ends_the_wait(self):
        self.mac.owner_clicks_into(OTHER)
        self.mac.owner_types(ENDLESS, every=0.02)
        self.mac.should_stop = lambda: True
        with self.assertRaises(tv.Stopped):
            self.mac.act("press", {"key": "return"})
        self.assertEqual(self.mac.landed, [])


class ClickingBesideTheOwner(Shared):
    def test_a_button_is_pressed_behind_the_owners_window(self):
        self.mac.owner_clicks_into(OTHER)
        self.mac.owner_types("hello " * 20, every=0.01)
        self.mac.act("click", {"on": "b1"})
        self.assertEqual((self.mac.asked, self.mac.landed, self.in_front()), ([["AXPress", NOTE]], [], OTHER))

    def test_an_app_that_comes_up_for_its_button_goes_back_behind(self):
        self.mac.owner_clicks_into(OTHER)
        self.mac.during["AXPress"] = lambda: self.mac.front(NOTE)
        self.mac.act("click", {"on": "b1"})
        self.assertEqual(self.in_front(), OTHER)

    def test_the_mouse_is_left_alone_while_it_is_in_the_owners_hand(self):
        self.mac.presses = False
        with mock.patch.object(self.mac, "catch_up", side_effect=lambda: self.mac.owner("moves")):
            for tool, args in (("click", {"on": "b1"}), ("scroll", {})):
                self.assertIn("The owner is using the keyboard or the mouse", self.refusal(tool, **args))
        self.assertEqual((self.mac.landed, self.mac.mouse), ([], (900, 900)))
        self.mac.last.clear()
        self.mac.act("click", {"on": "b1"})
        self.assertEqual(self.mac.landed, [("click", NOTE, (490, 120))])

    def test_a_click_under_the_owners_window_brings_lurchs_up_first(self):
        self.mac.presses = False
        self.mac.owner_clicks_into(OTHER)                               # it lies over the whole of the note
        self.mac.act("click", {"on": "b1"})
        self.assertEqual((self.mac.landed, self.in_front()), ([("click", NOTE, (490, 120))], OTHER))

    def test_the_wheel_turns_over_lurchs_window_only(self):
        self.mac.by_id(OTHER)["frame"] = (700, 30, 600, 500)            # side by side: nothing has to come forward
        self.mac.owner_clicks_into(OTHER)
        self.mac.act("scroll", {"direction": "down"})
        self.assertEqual(self.mac.landed, [("wheel", NOTE, "")])
        self.assertNotIn("window", [argv[0] for argv in self.mac.asked])
        self.mac.by_id(OTHER)["frame"] = (0, 30, 600, 500)              # and now it lies over it
        self.mac.owner_clicks_into(OTHER)
        self.mac.act("scroll", {"direction": "down"})
        self.assertEqual((self.mac.landed, self.in_front()), ([("wheel", NOTE, "")] * 2, OTHER))

    def test_the_bubble_steps_aside_for_the_wheel(self):
        self.mac.covers = [(0, 0, 1500, 900)]
        self.mac.act("scroll", {"direction": "down"})
        self.assertEqual((self.mac.landed, self.mac.aside), ([("wheel", NOTE, "")], False))


class OpeningBesideTheOwner(Shared):
    def test_a_slow_app_starts_behind_and_comes_up_at_a_pause(self):
        """The owner's Return never lands in the window that Lurch opens."""
        self.mac.stays = True                   # the owner said "open Timer" and nothing else
        self.mac.owner_clicks_into(OTHER)
        started = []

        def behind(argv, **_):
            started.append(argv)
            time.sleep(0.05)
            self.mac.screen.append(self.mac.window(955, TIMER, "Timer"))
        self.mac.owner_types("see you\n", every=0.03)
        with mock.patch.object(tv.subprocess, "run", side_effect=behind):
            self.assertEqual(self.mac.act("open_app", {"name": "Timer"}), "Done.")
        self.assertEqual(started, [["open", "-g", "-a", "Timer"]])
        self.assertEqual("".join(k for where, k in self.mac.theirs if where == OTHER), "see you\n")
        self.assertEqual((self.in_front(), self.mac.where()), (955, "Timer"))

    def test_an_owner_at_work_gets_their_window_back_and_their_next_sentence_too(self):
        """They rested for a second, a browser came up and stayed, and what they typed next went into it."""
        self.mac.screen.append(self.mac.window(955, TIMER, "Timer"))
        cases = {"went there and typed": lambda: (self.mac.owner_clicks_into(OTHER), self.mac.owner_types("see", every=0.02)),
                 "went there to read": lambda: self.mac.owner_clicks_into(OTHER),
                 "typed there, and macOS didn't show their click apart from Lurch's": lambda: (
                     self.mac.front(OTHER), self.mac.see(), self.mac.owner_types("see", every=0.02))}
        for name, goes in cases.items():
            for args in ({"name": "Timer"}, {"name": "Timer", "window": 955}):
                with self.subTest(name, args=args):
                    time.sleep(0.2)             # until the owner's next key can be told from Lurch's last one
                    self.mac.front(NOTE)
                    self.mac.theirs.clear(), self.mac.landed.clear()
                    self.mac.begin()
                    goes()
                    self.mac.catch_up()
                    said = self.mac.act("open_app", args)
                    self.assertEqual(said, "Timer is open, behind the owner's window, because they are at work there. You can "
                                           "work in it from here.")
                    self.mac.owner_types("you")
                    time.sleep(0.2)
                    self.mac.catch_up()
                    self.assertEqual({where for where, _ in self.mac.theirs}, {OTHER})
                    self.assertEqual((self.in_front(), self.mac.where()), (OTHER, "Timer"))
                    self.mac.act("press", {"key": "tab"})
                    self.assertEqual(self.mac.landed, [("key", 955, "tab")])

    def test_with_nobody_at_the_keyboard_it_opens_the_plain_way(self):
        with mock.patch.object(tv.subprocess, "run") as run:
            self.mac.act("open_app", {"name": "Timer"})
        run.assert_not_called()

    def test_an_owner_who_types_as_it_comes_up_gets_their_window_back(self):
        self.mac.owner_clicks_into(OTHER)
        self.mac.screen.append(self.mac.window(955, TIMER, "Timer"))
        self.mac.during["app launch"] = lambda: self.mac.plan.append((time.time() + 0.01, "x"))
        launch = self.mac._see_it_open
        with mock.patch.object(self.mac, "_see_it_open", side_effect=lambda name: (time.sleep(0.02), launch(name))[1]):
            said = self.mac.act("open_app", {"name": "Timer"})
        self.assertIn("Timer is open, behind the owner's window, because they were typing just then.", said)
        self.assertEqual((self.in_front(), self.mac.where()), (OTHER, "Timer"))
        self.mac.act("press", {"key": "tab"})
        self.assertEqual(self.mac.landed, [("key", 955, "tab")])

    def test_done_means_the_app_is_in_front(self):
        self.mac.screen.append(self.mac.window(955, TIMER, "Timer"))
        with mock.patch.object(self.mac, "_action"), mock.patch.object(self.mac, "_running", return_value="Timer"):
            said = self.refusal("open_app", tv.Unconfirmed, name="Timer")
        self.assertIn("Timer was opened, but Notes is in front", said)


class AnAppThatDidntComeUp(Shared):
    """On 2026-12-23 `open_app` said done for Brave, Finder was in front, and the Select All that followed went there. A
    Delete after it would have moved the owner's files to the Trash."""
    WIPE = (("hotkey", {"keys": "cmd,a"}), ("press", {"key": "delete"}), ("hotkey", {"keys": "cmd,delete"}))

    def setUp(self):
        super().setUp()
        self.mac.screen = [self.mac.window(OTHER, CHAT), self.mac.window(NOTE, NOTES)]      # Chat stands for Finder
        self.mac.begin()

    def opened(self, *windows):
        """Peekaboo calls it done, and Timer isn't in front."""
        self.mac.screen += windows
        with mock.patch.object(self.mac, "_action"), mock.patch.object(self.mac, "_running", return_value="Timer"):
            return self.refusal("open_app", tv.Unconfirmed, name="Timer")

    def test_with_no_window_of_it_no_key_goes_out(self):
        self.assertIn("Timer was opened, but Chat is in front", self.opened())
        for turn in range(2):
            for tool, args in self.WIPE:
                self.assertIn("Timer shows no window, so nothing was done.", self.refusal(tool, **args))
            with self.assertRaises(tv.ToolError):                       # and no look takes Chat for it
                self.mac.see()
        self.assertEqual((self.mac.landed, self.mac.where()), ([], "Timer"))

    def test_with_a_window_behind_the_keys_reach_that_one(self):
        self.opened(self.mac.window(955, TIMER, "Timer"))
        self.assertEqual(self.mac.see()["app"], "Timer")
        for tool, args in self.WIPE:
            self.mac.act(tool, args)
        self.only_in(955)
        self.assertEqual(self.keys(), ["cmd+a", "delete", "cmd+delete"])

    def test_a_window_that_comes_a_moment_later_is_found(self):
        self.opened()
        self.mac.screen.append(self.mac.window(955, TIMER, "Timer"))
        self.assertEqual((self.mac.see()["app"], self.mac.work_window()), ("Timer", 955))

    def test_when_it_comes_up_in_front_a_moment_later_the_keys_reach_it(self):
        for looks in (True, False):
            with self.subTest(looks=looks):
                self.mac.landed.clear()
                self.mac.screen = [self.mac.window(OTHER, CHAT), self.mac.window(NOTE, NOTES)]
                self.mac.begin()
                self.opened()
                self.mac.screen.insert(0, self.mac.window(955, TIMER, "Timer"))
                if looks:
                    self.assertEqual(self.mac.see()["app"], "Timer")
                for tool, args in self.WIPE:
                    self.mac.act(tool, args)
                self.only_in(955)
                self.assertEqual((self.in_front(), self.mac.where()), (955, "Timer"))

    def test_another_app_that_pushes_in_front_afterwards_is_never_taken_for_it(self):
        """It was in front for a moment. Then other apps came up, 1 after the other, with no key or click of anybody's."""
        self.mac.screen.append(self.mac.window(955, TIMER, "Timer"))
        self.assertEqual(self.mac.act("open_app", {"name": "Timer"}), "Done.")
        for other in (OTHER, NOTE):
            self.mac.front(other)
            self.assertEqual((self.mac.where(), self.mac.see()["app"]), ("Timer", "Timer"))
        for tool, args in self.WIPE:
            self.mac.act(tool, args)
        self.only_in(955)


class TheOwnersClipboard(Shared):
    def copy(self, words="a line of the page", **more):
        self.mac.by_id(NOTE)["selected"] = words
        return self.mac.act("hotkey", {"keys": "cmd,c", "clipboard": "copies", **more})

    def test_a_copy_of_lurchs_is_gone_from_it_at_once(self):
        before = self.mac.board.held
        self.assertIn("The owner's clipboard is as it was", self.copy())
        self.assertEqual(self.mac.board.held, before)                   # its formatting too

    def test_a_paste_borrows_it_and_reaches_lurchs_window_only(self):
        self.copy()
        self.mac.by_id(NOTE)["at"] = (0, 0)
        self.mac.owner_clicks_into(OTHER)
        before = self.mac.board.held
        self.mac.act("hotkey", {"keys": "cmd,v", "clipboard": "pastes"})
        self.assertEqual((self.text(), self.text(OTHER)), ("a line of the page", ""))
        self.only_in()
        self.assertEqual((self.mac.board.held, self.in_front()), (before, OTHER))

    def test_a_paste_that_isnt_sent_leaves_it_alone(self):
        self.copy()
        self.mac.landed.clear()
        time.sleep(0.2)                         # as after any step: the owner's next key can be told from Lurch's
        number = self.mac.board.number
        self.mac.owner_clicks_into(OTHER)
        self.mac.owner_types(ENDLESS, every=0.02)
        self.assertIn("nothing was pressed", self.refusal("hotkey", keys="cmd,v", clipboard="pastes"))
        self.mac.plan.clear()
        self.mac.last.clear()
        self.mac.holder = SLACK                                         # and a panel that has the keyboard
        self.refusal("hotkey", keys="cmd,v", clipboard="pastes")
        self.assertEqual((self.mac.landed, self.mac.board.number, self.mac.board.words()), ([], number, "the owner's"))

    def test_it_goes_back_when_the_paste_fails(self):
        self.copy()
        with mock.patch.object(self.mac, "_keys", side_effect=tv.Unconfirmed("It may have gone out")):
            self.refusal("hotkey", keys="cmd,v", clipboard="pastes")
        self.assertEqual(self.mac.board.words(), "the owner's")

    def test_what_the_owner_copies_while_lurch_waits_to_click_is_what_goes_back(self):
        newer = Board.of("newer")

        def pause(*_, **__):
            self.mac.board.held = newer                                 # the owner copied during the wait
        with mock.patch.object(self.mac, "_until_pause", side_effect=pause), \
                mock.patch.object(self.mac, "_click", side_effect=lambda *_: self.mac.board.write(Board.of("the page's"))):
            self.assertIn("is yours", self.mac.act("click", {"on": "b1", "clipboard": "copies"}))
        self.assertEqual((self.mac.board.words(), self.mac._clip), ("newer", Board.of("the page's")))

    def test_a_clipboard_that_is_emptied_first_and_filled_a_moment_later_is_waited_for(self):
        def slow(*_):
            self.mac.board.write([])
            threading.Timer(0.04, lambda: setattr(self.mac.board, "held", Board.of("the page's"))).start()
        self.mac.COPY_WAIT = 10                 # the wait ends when the words are there; a busy Mac can bring them late
        with mock.patch.object(self.mac, "_click", side_effect=slow):
            self.assertIn("is yours", self.mac.act("click", {"on": "b1", "clipboard": "copies"}))
        self.assertEqual((self.mac.board.words(), self.mac._clip), ("the owner's", Board.of("the page's")))

    def test_what_the_owner_copies_during_a_paste_stays(self):
        self.copy()
        self.mac.during["press"] = lambda: self.mac.board.write(Board.of("newer"))
        self.mac.act("hotkey", {"keys": "cmd,v", "clipboard": "pastes"})
        self.assertEqual(self.mac.board.words(), "newer")

    def test_one_that_cant_be_kept_is_never_touched(self):
        """Reading it would raise a question of macOS's, or it holds too much."""
        self.mac.board.closed = True
        self.assertIn("can't be kept safe right now, so nothing was copied or pasted. Call see", self.refusal("hotkey", keys="cmd,c",
                                                                                          clipboard="copies"))
        self.assertEqual((self.mac.landed, self.mac.board.number), ([], 1))

    def test_an_empty_copy_and_a_paste_without_one_are_said(self):
        self.assertIn("Nothing was put on the clipboard. Select something first.", self.mac.act("hotkey", {"keys": "cmd,c", "clipboard": "copies"}))
        self.assertIn("this pasted what the owner had on the clipboard",
                      self.mac.act("hotkey", {"keys": "cmd,v", "clipboard": "pastes"}))
        self.assertEqual((self.text(), self.mac.board.number), ("the owner's", 1))

    def test_the_owners_next_letters_never_land_in_what_lurch_pasted(self):
        self.copy("eggs")
        self.mac.PASTE_WAIT = 0.4
        self.mac.by_id(NOTE).update(text="", at=(0, 0))
        self.mac.owner_clicks_into(OTHER)
        self.mac.during["press"] = lambda: self.mac.owner_types("see you", after=0.15, every=0.02)
        self.mac.act("hotkey", {"keys": "cmd,v", "clipboard": "pastes"})
        self.mac.catch_up()
        self.assertEqual(self.text(), "eggs")
        self.assertEqual({where for where, _ in self.mac.theirs}, {OTHER})
        self.assertEqual((self.in_front(), self.mac.board.words()), (OTHER, "the owner's"))

    def test_the_next_command_knows_nothing_of_the_copy(self):
        self.copy()
        self.mac.begin()
        self.assertIn("what the owner had", self.mac.act("hotkey", {"keys": "cmd,v", "clipboard": "pastes"}))

    def test_which_steps_use_it(self):
        for tool, args, label, use in (
                ("hotkey", {"keys": "cmd,c"}, None, "copies"), ("hotkey", {"keys": "cmd,x"}, None, "copies"),
                ("hotkey", {"keys": "cmd,shift,v"}, None, "pastes"), ("hotkey", {"keys": "cmd,a"}, None, None),
                ("menu_click", {"path": "Edit > Copy"}, None, "copies"), ("menu_click", {"path": "Edit > Paste"}, None, "pastes"),
                ("click", {"on": "b1"}, "Copy link", "copies"), ("click", {"on": "b1"}, "Copyright", None),
                ("click", {"on": "b1"}, "Copy of Budget", None),
                ("press", {"key": "return"}, None, None)):
            self.assertEqual(tv.clipboard_use(tool, args, label), use, (tool, args, label))

    def test_a_copy_that_the_owner_asked_for_is_theirs(self):
        for words, theirs in (("copy the address of this page", True), ("put it on my clipboard", True),
                              ("copy the second line", True), ("copy that and paste it in my note", False),
                              ("add the phone number to my note", False),
                              ("invite the next person with the copied message", False), ("what does this page say", False)):
            self.assertEqual(tv.wants_copy([words]), theirs, words)


@unittest.skipUnless(sys.platform == "darwin", "a clipboard is a Mac's")
class MacosClipboard(unittest.TestCase):
    """macOS's own clipboard code, on a clipboard with a name of its own. The owner's is never touched."""

    def test_every_kind_of_what_it_holds_comes_back(self):
        board = scratch_home.REAL["Clipboard"](f"lurch.test.{uuid.uuid4().hex}")
        held = [[("public.utf8-plain-text", "café 😀".encode()), ("public.rtf", b"{\\rtf1 a\x00b}")], [("public.png", bytes(range(256)))]]
        try:
            number = board.write(held)
            back = board.read()
            self.assertEqual((len(back), board.count()), (len(held), number))
            for put, there in zip(held, back):          # macOS adds kinds of its own to some, and not the same in each version
                self.assertEqual([kind for kind in there if kind in put], put)
            with mock.patch.object(type(board), "MOST", 100):
                self.assertIsNone(board.read())
        finally:
            board.write([])
        self.assertEqual(board.read(), [])


class LookingBesideTheOwner(Shared):
    def test_a_look_shows_lurchs_window_and_says_who_is_in_front(self):
        self.mac.owner_clicks_into(OTHER)
        seen = self.mac.see()
        self.assertEqual(self.mac.asked[-1][self.mac.asked[-1].index("--window-id") + 1], str(NOTE))
        self.assertEqual((seen["app"], self.mac.where()), ("Notes", "Notes"))
        self.assertIn("Chat is in front of it now, and the owner may be using that one. Go on here", seen["text"])

    def test_the_command_is_about_the_window_it_was_given_in(self):
        self.mac.front(OTHER)
        self.mac.begin()
        time.sleep(0.01)
        self.mac.owner_clicks_into(NOTE)                                # while the model still thinks
        self.assertEqual(self.mac.see()["app"], "Chat")

    def test_a_window_the_step_opened_is_gone_along_with(self):
        self.mac.screen.insert(0, self.mac.window(955, TIMER, "Timer"))
        self.assertEqual((self.mac.see()["app"], self.mac.work_window()), ("Timer", 955))


class PretendScreen(real_shared_keyboard.Screen):
    """What the test for the real screen asks of one, on the stand-in Mac."""

    def text(self, window):
        return self.mac.by_id(window)["text"]

    def owner_types(self, letters):
        self.mac.owner_clicks_into(OTHER)
        for letter in letters:
            self.mac.put_in(self.mac.by_id(OTHER), letter)
            self.mac.owner("keys")
            time.sleep(0.005)

    def put_away(self, window):
        self.mac.away = [self.mac.by_id(window)]
        self.mac.screen.remove(self.mac.away[0])


class TheTestForTheRealScreen(Shared):
    def test_its_steps_run_and_pass_on_the_stand_in(self):
        press = self.mac._run

        def as_textedit(argv, tail=None, **more):
            """The 2 keys whose effect those steps read."""
            said, w = press(argv, tail=tail, **more), self.mac.screen[0]
            if argv[:2] == ["press", "return"]:
                self.mac.put_in(w, "\n")
            elif argv[:2] == ["press", "cmd+a"]:
                w["at"] = (0, len(w["text"]))
            elif argv[0] == "type":
                time.sleep(0.3)                         # long enough for the owner to cut in
            return said
        lines = []
        with mock.patch.object(self.mac, "_run", side_effect=as_textedit):
            failed = real_shared_keyboard.Checks(self.mac, PretendScreen(self.mac, NOTE, OTHER), lines.append).run()
        self.assertEqual((failed, len(lines)), ([], 11), "\n".join(lines))

    def test_it_never_starts_by_itself(self):
        with mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: False)), self.assertRaises(SystemExit):
            real_shared_keyboard.main()
        with mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), mock.patch("builtins.print"), \
                mock.patch("builtins.input", return_value=""), mock.patch.object(tv, "PeekabooBackend") as backend:
            self.assertEqual(real_shared_keyboard.main(), 1)
        backend.assert_not_called()


class LooksAtTheWrongWindow(Shared):
    """With a browser window on each of 2 screens, a look with no target showed the one that wasn't in front."""

    def setUp(self):
        super().setUp()
        self.mac.screen.insert(0, self.mac.window(102, NOTES, "Diary", (700, 30, 600, 500)))
        self.mac.prefers = NOTE

    def test_the_look_is_taken_again_of_the_window_in_front(self):
        self.assertEqual((self.mac.see()["window"], self.mac.work_window()), ("Diary", 102))
        self.mac.act("press", {"key": "return"})
        self.assertEqual(self.mac.landed, [("key", 102, "return")])

    def test_when_that_fails_the_keys_go_to_the_window_that_was_shown(self):
        self.mac.deaf = True
        self.assertEqual((self.mac.see()["window"], self.mac.work_window()), ("Groceries", NOTE))
        self.mac.act("press", {"key": "return"})
        self.assertEqual((self.mac.landed, self.in_front()), ([("key", NOTE, "return")], 102))
        self.assertNotIn("the owner may be using", self.mac.see()["text"])
        self.mac.deaf, self.mac._no_look = False, {}                    # a while later it can be looked at
        self.assertEqual((self.mac.see()["window"], self.mac.work_window()), ("Diary", 102))

    def test_a_sheet_of_the_window_that_was_shown_takes_the_keys(self):
        self.mac.screen[0].update(title="", frame=(100, 100, 300, 120))
        self.mac.see()
        self.mac.act("press", {"key": "return"})
        self.assertEqual(self.mac.landed, [("key", 102, "return")])


class TheOwnersHands(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0                       # a clock of the tests' own: a busy Mac takes longer than these moments
        clock = mock.patch.object(tv.time, "time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def test_lurchs_own_input_isnt_the_owners(self):
        ago = {"keys": 100.0, "buttons": 100.0, "moves": 100.0}
        with mock.patch.object(tv, "seconds_since",
                               side_effect=lambda events: ago[next(k for k, v in tv.Hands.EVENTS.items() if v == events)]):
            hands = tv.Hands()
            hands.begin()
            start = time.time()
            with hands.sending("keys"):
                ago["keys"] = 0.0
            self.assertFalse(hands.acted_since(start - 1))
            ago["buttons"] = 0.0                                        # a click, while Lurch typed
            self.assertTrue(hands.acted_since(start - 1))
            self.assertFalse(hands.acted_since(start - 1, "keys"))

    def test_what_gave_the_command_doesnt_count(self):
        with mock.patch.object(tv, "seconds_since", return_value=0.01):
            hands = tv.Hands()
            hands.begin()
            with mock.patch.object(tv, "seconds_since", return_value=0.05):
                self.assertFalse(hands.busy(1.0))
            self.assertFalse(hands.busy(1.0))
            self.now += 0.03
            self.assertTrue(hands.busy(1.0))

    def test_a_mac_that_wont_say_counts_as_nobody_there(self):
        with mock.patch.object(tv, "seconds_since", return_value=None):
            self.assertFalse(tv.Hands().busy(1.0, True))


class Elements:
    """An app's elements for `press_at`, each a dict, in place of macOS's accessibility."""

    def __init__(self, root):
        self.root = root

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def app(self, pid=None):
        return self.root

    def at(self, root, point):
        return root["at"]

    def get(self, element, name):
        return element.get(name) if element else None

    def role(self, element):
        return (element or {}).get("role", "")

    def frame(self, element):
        return (element or {}).get("frame")

    def takes(self, element, name):
        return name in element.get("takes", ())

    def put(self, element, name, value):
        element[name] = value
        return True

    def yes(self, element, name):
        return element.get(name) is True

    def press(self, element):
        element["pressed"] = element.get("pressed", 0) + 1
        return element.get("answer", 0)


class PressingWhatIsAtASpot(unittest.TestCase):
    WINDOW = (0, 30, 600, 500)

    def press(self, element, known=(BUTTON,), frame=BUTTON, window=WINDOW):
        with mock.patch.object(tv, "Accessibility", Elements({"at": element})):
            return scratch_home.REAL["press_at"](1, [(460, 110)], frame, window, list(known))

    def element(self, role="AXButton", frame=BUTTON, **more):
        there = {"role": "AXWindow", "frame": self.WINDOW}
        return {"role": role, "frame": frame, "AXWindow": there, "AXParent": there, **more}

    def test_a_button_is_pressed_once(self):
        button = self.element()
        self.assertEqual((self.press(button), button["pressed"]), ("done", 1))

    def test_the_words_in_a_button_press_the_button(self):
        button = self.element()
        words = self.element("AXStaticText", (460, 110, 40, 10), AXParent=button)
        self.assertEqual((self.press(words), button["pressed"], words.get("pressed")), ("done", 1, None))

    def test_what_no_look_showed_or_lies_in_another_window_is_never_pressed(self):
        for button, how in ((self.element(), {"known": ()}), (self.element(), {"window": (50, 60, 300, 200)}),
                            (self.element(frame=(455, 105, 20, 20)), {"known": (BUTTON, (455, 105, 20, 20))})):
            self.assertIsNone(self.press(button, **how))
            self.assertNotIn("pressed", button)

    def test_a_field_gets_the_cursor_and_no_press(self):
        field = self.element("AXTextField", takes=("AXFocused",))
        self.assertEqual((self.press(field), field["AXFocused"], field.get("pressed")), ("done", True, None))
        self.assertEqual(self.press(self.element("AXTextField")), "no")

    def test_a_button_that_refuses_or_hangs_isnt_called_done(self):
        self.assertEqual(self.press(self.element(answer=-25206)), "no")
        with self.assertRaises(tv.Unconfirmed):
            self.press(self.element(answer=-25204))


class WholeCommands(Base):
    """The screen tools and the engine, on the practice Mac."""

    def test_a_command_goes_on_in_its_app_while_the_owner_is_in_another(self):
        act = self.backend.act

        def then_they_leave(tool, args):
            said = act(tool, args)
            if tool == "click":
                self.backend.owner_goes_to("Mail")
            return said
        self.backend.act = then_they_leave
        self.model.script = [call("see"), call("click", on="B1", label="New Note"), call("type_text", text="oat milk"),
                             call("press", key="tab"), say("Noted.")]
        self.engine.start("add oat milk to my note")
        self.wait_done()
        self.assertEqual([app for _, app in self.backend.landed], ["Notes"] * 3)
        self.assertEqual(self.backend.typed, {"Notes": "oat milk"})
        self.assertEqual((self.backend.app, self.cards()[0]["text"]), ("Mail", "Noted."))

    def test_only_lurchs_own_copy_is_kept_off_the_clipboard(self):
        for words, use in (("carry the first line over to my note", {"clipboard": "copies"}), ("copy the first line", {})):
            self.backend.calls.clear()
            self.model.script = [call("see"), call("hotkey", keys="cmd,c"), say("ok")]
            self.engine.start(words)
            self.wait_done()
            self.assertEqual({k: v for k, v in self.backend.calls[0][1].items() if k == "clipboard"}, use, words)

    def test_the_status_line_says_what_it_waits_for_and_the_wait_costs_the_task_nothing(self):
        said, act, limits = [], self.backend.act, []

        def slow(tool, args):
            run = self.engine.tools.at_work
            limits.append((run.cap_deadline, run.waited, run))
            self.backend.tell("Waiting for a pause in your typing")
            said.append(self.hub.state()["status"])
            self.backend.tell(None)
            said.append(self.hub.state()["status"])
            self.backend.waited = 3.0
            return act(tool, args)
        self.backend.act = slow
        self.model.script = [call("see"), call("press", key="tab"), say("ok")]
        self.engine.start("press tab")
        self.wait_done()
        self.assertEqual(said[0], "Waiting for a pause in your typing")
        self.assertIn("tab", said[1].lower())
        deadline, waited, run = limits[0]
        self.assertAlmostEqual(run.cap_deadline - deadline, 3.0)
        self.assertGreaterEqual(run.waited - waited, 3.0)
        self.assertEqual(self.backend.tell, tv.Backend.tell)


if __name__ == "__main__":
    unittest.main()
