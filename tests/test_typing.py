"""Tests for typing where Peekaboo refuses to, such as a long note.

On 2026-12-23 typing in Notes failed 4 times out of 4. `peekaboo type --snapshot` types nothing when the middle of the
text field lies outside the window, and a field as long as its text soon has it there. It gives up as well when an
app takes longer than a fraction of a second to answer. Here Peekaboo and macOS are stand-ins, so nothing is typed.

Run everything with:  python3 -m unittest discover -s tests
"""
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

NOTES, MAIL = 42, 99
WINDOW = [0, 30, 1000, 800]
KEYS = ["--input-strategy", "synthOnly", "--accept-dispatched", "--json"]
IN_THE_WINDOW = ["type", "--snapshot", "S", *KEYS]
IN_FRONT = ["type", "--foreground", *KEYS]
RETURN = ["press", "return", "--foreground", "--json"]
SELECT_ALL = ["press", "cmd+a", "--foreground", "--json"]
# Peekaboo 4.9.12's own words, the first 2 from Notes on 2026-12-23
REFUSED = "The screen tool failed: Invalid input: Invalid target: "
FOCUS = REFUSED + ("Exact-window keyboard focus is not on the target window at dispatch. Background keystrokes follow "
                   "the application's own keyboard focus and cannot be aimed at a window that does not hold it")
LONG = REFUSED + "The focused element frame is outside the exact target window bounds."
GREW = REFUSED + "Exact focused-element receipt is stale: The focused element frame changed."
SLOW = REFUSED + "The exact target window could not be verified: AXWindows failed with AX error -25204."
PARTLY = ("The screen tool failed: Type outcome is indeterminate: input may have been delivered; do not retry blindly. "
          "At least 3 input unit(s) were emitted. Delivery detail: ")


class Notes(tv.PeekabooBackend):
    """A window of Notes that was just looked at, and a Peekaboo that writes down what it is told."""
    settle = 0.0

    def __init__(self, folder):
        super().__init__(tv.Settings(), Path(folder) / "shots")
        self._window, self.now = WINDOW, NOTES
        self.look()

    def look(self, refusal=None):
        """A new look, after which Peekaboo types, or refuses to with these words."""
        self._process, self.snapshot, self.refusal = (NOTES, "/System/Applications/Notes.app"), "S", refusal
        self.sent, self.text = [], []
        self._work = {"id": None, "pid": NOTES, "bundle": self._process[1], "app": "Notes", "title": "", "frame": WINDOW}

    def front_app(self):
        self._process = (self.now, "")
        return "Notes" if self.now == NOTES else "Mail"

    def _takes(self, command, flag):
        return True

    def _run(self, argv, tail=None, **_):
        self.sent.append(argv)
        if "--snapshot" in argv and self.refusal:
            raise self.refusal
        self.text += (tail or [])[1:]
        return "{}"


class Typing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tv-test-")
        self.addCleanup(folder.cleanup)
        self.mac, self.front = Notes(folder.name), tuple(WINDOW)
        patch = mock.patch.object(tv, "front_frame", side_effect=lambda pid: self.front if pid else None)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_field_that_fits_in_its_window_is_typed_in_once(self):
        self.mac.act("type_text", {"text": "milk", "press_return": True})
        self.assertEqual((self.mac.sent, self.mac.text), ([IN_THE_WINDOW, RETURN], ["milk"]))

    def test_a_long_note_or_a_slow_app_gets_plain_key_presses(self):
        for words in (LONG, FOCUS, GREW, SLOW):
            with self.subTest(words=words):
                self.mac.look(tv.ToolError(words))
                self.mac.act("type_text", {"text": "- milk", "press_return": True})
                self.assertEqual((self.mac.sent, self.mac.text), ([IN_THE_WINDOW, IN_FRONT, RETURN], ["- milk"]))

    def test_what_a_search_field_held_is_selected_once_before_the_letters(self):
        """The step is told to replace, so cmd+a goes out first: the letters then take the place of what was there."""
        self.mac.act("type_text", {"text": "rye", "press_return": True, "replace": True})
        self.assertEqual((self.mac.sent, self.mac.text), ([SELECT_ALL, IN_THE_WINDOW, RETURN], ["rye"]))
        self.mac.look(tv.ToolError(LONG))               # and when the letters need a second way in, not a second time
        self.mac.act("type_text", {"text": "rye", "replace": True})
        self.assertEqual(self.mac.sent, [SELECT_ALL, IN_THE_WINDOW, IN_FRONT])

    def test_a_field_that_is_empty_by_now_gets_no_select_all(self):
        empty = {"role": "AXTextField", "secret": False, "frame": (10, 40, 300, 20), "window": tuple(WINDOW), "text": "",
                 "at": (0, 0), "takes": False}
        with mock.patch.object(tv, "focused_field", return_value=empty):
            self.mac.act("type_text", {"text": "rye", "replace": True})
        self.assertEqual(self.mac.sent, [IN_THE_WINDOW])

    def test_nothing_is_typed_twice(self):
        """After a try that may have typed something, another one could write the same words again."""
        for failure in (tv.ToolError(PARTLY + FOCUS), tv.ToolError(PARTLY + LONG), tv.Unconfirmed(LONG),
                        tv.ToolError("The screen tool failed: Element went away")):
            with self.subTest(failure=str(failure)):
                self.mac.look(failure)
                with self.assertRaises(tv.ToolError) as caught:
                    self.mac.act("type_text", {"text": "milk", "press_return": True})
                if "went away" in str(failure):
                    self.assertIs(caught.exception, failure)
                else:                               # how much of it arrived can't be read here, so it says that
                    self.assertIsInstance(caught.exception, tv.Unconfirmed)
                    self.assertIn("Typing stopped partway. " + ("At least 3" if PARTLY in str(failure) else "Up to 4")
                                  + " of the 4 characters went out, meant for the window of Notes",
                                  str(caught.exception))
                self.assertEqual(self.mac.sent, [IN_THE_WINDOW])                    # and no Return either

    def test_nothing_is_typed_into_a_window_that_wasnt_looked_at(self):
        for now, front, says in (
                (MAIL, tuple(WINDOW), "Mail is in front"),                      # another app came to the front
                (None, tuple(WINDOW), "Mail is in front"),                      # macOS doesn't say which process it is
                (NOTES, (300, 200, 400, 260), "another window of Notes is in front"),       # such as a question
                (NOTES, None, "another window of Notes is in front")):          # Notes doesn't answer
            with self.subTest(now=now, front=front):
                self.mac.look(tv.ToolError(FOCUS))
                self.mac.now, self.front = now, front
                with self.assertRaises(tv.ToolError) as caught:
                    self.mac.act("type_text", {"text": "milk", "press_return": True})
                self.assertEqual(str(caught.exception), f"Since your latest look something has changed: {says}. So "
                                                        "nothing was typed. Call see, then go on from what it shows.")
                self.assertEqual(self.mac.sent, [])


class WhatTheLogSays(Base):
    def test_a_failed_step_says_what_it_was_aimed_at_and_never_what_was_typed(self):
        self.model.script = [call("see"), call("click", on="B1", label="New Note"), call("type_text", text="oat milk"),
                             say("ok")]
        with mock.patch.object(self.backend, "act", side_effect=tv.ToolError("It went away")):
            self.engine.start("go")
            self.wait_done()
        self.assertEqual([(line["target"], line["outcome"]) for line in self.log_lines()],
                         [("New Note in Notes", "failed: It went away"),
                          ("8 characters in Notes", "failed: It went away")])

    def test_what_only_a_developer_needs_stays_in_the_log(self):
        moved = tv.ToolError("It went away")
        moved.detail = "meant [100, 260, 80, 40]"
        self.model.script = [call("see"), call("click", on="B1", label="New Note"), say("ok")]
        with mock.patch.object(self.backend, "act", side_effect=moved):
            self.engine.start("go")
            self.wait_done()
        self.assertEqual(self.log_lines()[-1]["outcome"], "failed: It went away [meant [100, 260, 80, 40]]")
        self.assertTrue(self.last_tool_results()[-1].startswith("It went away. The screen as it is now is below"),
                        self.last_tool_results()[-1])


if __name__ == "__main__":
    unittest.main()


class Fields(tv.DryRunBackend):
    """A browser page with a search field that still holds the last search, a form field and a text area."""
    SCREENS = {"Safari": [("T1", "text field", "Address and search bar"), ("T2", "search text field", "Search the shop"),
                          ("T3", "text field", "First name"), ("T4", "text entry area", "Message"),
                          ("T5", "text entry area", "Search"), ("B1", "button", "Reload")]}

    def __init__(self):
        super().__init__()
        self.app = "Safari"
        self.values.update(T1="corner-shop.example/search?q=oat+milk", T2="oat milk", T3="Ivy", T4="Dear Max,",
                           T5="oat milk")


class WhatTheFieldHeld(Base):
    """On 2026-12-24 a second search word was typed after the first one, in a field that still held it."""

    def setUp(self):
        super().setUp()
        self.backend = self.engine.backend = self.engine.tools.backend = Fields()

    def type_into(self, field, label, **more):
        self.backend.keyboard = None
        self.model.script = [call("see"), call("click", on=field, label=label), call("type_text", text="rye", **more),
                             say("ok")]
        self.engine.start("search for rye")
        self.wait_done()
        return self.last_tool_results()[-1]

    def test_typing_in_a_search_field_or_an_address_bar_replaces_what_it_held(self):
        for field, label, was in (("T2", "Search the shop", "oat milk"), ("T5", "Search", "oat milk"),
                                  ("T1", "Address and search bar", "corner-shop.example/search?q=oat+milk")):
            with self.subTest(field=field):
                answer = self.type_into(field, label)
                self.assertEqual(self.backend.values[field], "rye")
                self.assertIn(f'The field held "{was}", and your text took its place.', answer)

    def test_a_step_that_says_add_keeps_what_the_search_field_held(self):
        answer = self.type_into("T2", "Search the shop", add=True)
        self.assertEqual(self.backend.values["T2"], "oat milkrye")
        self.assertNotIn("took its place", answer)

    def test_another_field_of_1_line_keeps_its_text_and_the_answer_says_what_it_held(self):
        answer = self.type_into("T3", "First name")
        self.assertEqual(self.backend.values["T3"], "Ivyrye")
        self.assertIn('The field already held "Ivy", and your text was added to it.', answer)

    def test_a_text_area_keeps_the_owners_words_and_nothing_is_said(self):
        answer = self.type_into("T4", "Message")
        self.assertEqual(self.backend.values["T4"], "Dear Max,rye")
        self.assertNotIn("held", answer)

    def test_a_look_that_names_the_field_with_the_keyboard_is_enough(self):
        """No click first: the look says where the keyboard is, as it does after cmd+l or when a page opens."""
        self.backend.keyboard = "T2"
        self.model.script = [call("see"), call("type_text", text="rye"), say("ok")]
        self.engine.start("search for rye")
        self.wait_done()
        self.assertEqual(self.backend.values["T2"], "rye")

    def test_an_empty_search_field_is_typed_in_as_before(self):
        self.backend.values["T2"] = ""
        answer = self.type_into("T2", "Search the shop")
        self.assertEqual(self.backend.values["T2"], "rye")
        self.assertNotIn("held", answer)
