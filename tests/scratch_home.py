"""Gives a test process a home folder of its own. Every test file imports this before it imports the server.

On 2026-12-21 a test run renamed the owner's real settings folder. Importing this file moves HOME and the
app's own settings folder to an empty scratch folder, for this process and for every program a test starts.
On 2026-12-23 the owner found notifications on the real Mac that test runs had posted. So `osascript`, which posts
them, is a stand-in here: it writes down what it was asked, in OSASCRIPT_CALLS, and does nothing.
test_seal.py checks both, and that no test file imports the server first.
"""
import atexit
import os
import shutil
import tempfile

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
