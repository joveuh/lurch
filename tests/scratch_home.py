"""Gives a test process a home folder of its own. Every test file imports this before it imports the server.

On 2026-12-21 a test run renamed the owner's real settings folder. Importing this file moves HOME and the
app's own settings folder to an empty scratch folder, for this process and for every program a test starts.
test_seal.py checks that no test file imports the server first.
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
