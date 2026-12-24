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
        self.assertEqual(self.last_tool_results()[-1], "It went away")


if __name__ == "__main__":
    unittest.main()
