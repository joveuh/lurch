"""Gives a test process a home folder of its own. Every test file imports this before it imports the server.

On 2026-12-21 a test run renamed the owner's real settings folder. Importing this file moves HOME and the
app's own settings folder to an empty scratch folder, for this process and for every program a test starts.
On 2026-12-23 the owner found notifications on the real Mac that test runs had posted. So `osascript`, which posts
them, is a stand-in here: it writes down what it was asked, in OSASCRIPT_CALLS, and does nothing.
test_seal.py checks both, and that no test file imports the server first.
The questions about the owner's keyboard, mouse and windows go to the real Mac, where somebody may be typing right
now. So they get no answer here, and a test that needs one puts its own in place. The real ones are in REAL.
On 2026-12-24 a test that opens "Chrome" passed on the Mac it was written on and failed on GitHub's, where 2 installed
apps fit that name. So no app is installed here, and a test that needs some names them.
"""
import atexit
import os
import shutil
import tempfile

import webtest_folder  # noqa: F401  refuses a project folder in LURCH_WEBTEST, for every test file

SCRATCH_HOME = tempfile.mkdtemp(prefix="tv-scratch-home-")
atexit.register(shutil.rmtree, SCRATCH_HOME, True)
os.environ["HOME"] = SCRATCH_HOME
os.environ["LURCH_HOME"] = os.path.join(SCRATCH_HOME, "settings")
os.environ.pop("TARS_VOICE_HOME", None)          # its older name, which the server still reads

OSASCRIPT_CALLS = os.path.join(SCRATCH_HOME, "osascript-calls")
_programs = os.path.join(SCRATCH_HOME, "programs")
os.mkdir(_programs)
with open(os.path.join(_programs, "osascript"), "w", encoding="utf-8") as _file:
    _file.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{OSASCRIPT_CALLS}"\nexit 1\n')
os.chmod(os.path.join(_programs, "osascript"), 0o700)
os.environ["PATH"] = _programs + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")

import lurch  # noqa: E402  the home folder above has to be there first

REAL = {name: getattr(lurch, name) for name in ("seconds_since", "secure_input", "keyboard_owner", "focused_field",
                                                "insert_text", "press_at", "screen_windows", "front_frame", "on_top", "at_point", "Clipboard",
                                                "unseen_processes", "press_shortcut", "leave_menu", "window_tabs", "press_tab")}
lurch.seconds_since = lambda events, states=(1,): None
lurch.secure_input = lurch.keyboard_owner = lambda: None
lurch.focused_field = lambda pid: None
lurch.insert_text = lambda pid, frame, text: False
lurch.window_tabs = lambda pid: []
lurch.press_tab = lambda pid, number, place, title: False
lurch.press_at = lambda pid, points, frame, window, known: None
lurch.screen_windows = lambda: []
lurch.front_frame = lurch.on_top = lambda *_: None
lurch.at_point = lambda pid, point: []
lurch.unseen_processes = lambda: {}
lurch.press_shortcut = lambda pid, keys: False
lurch.leave_menu = lambda pid, path: (True, None, "", [])
lurch.PeekabooBackend.APP_FOLDERS = ()


class NoClipboard:
    """In place of the owner's clipboard: nothing on it is read, and nothing is put there."""

    def count(self):
        return None

    def read(self):
        return None

    def write(self, held):
        raise AssertionError("a test wrote to the clipboard of the Mac it runs on")


lurch.Clipboard = NoClipboard
