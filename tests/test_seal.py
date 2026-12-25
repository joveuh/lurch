"""No test may reach the settings folder, the login items, the apps or the screen of the person who runs the tests."""
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scratch_home import OSASCRIPT_CALLS, SCRATCH_HOME  # noqa: E402
import lurch as tv  # noqa: E402

SCRIPT = str(Path(tv.__file__).resolve())
FOLDER_NAME = "LURCH_HOME"
AGENTS_NAME = "LURCH_AGENTS"


class SealTests(unittest.TestCase):
    def test_the_real_home_folder_is_out_of_reach_even_without_the_variable(self):
        real = Path(pwd.getpwuid(os.getuid()).pw_dir)
        kept = os.environ.pop(FOLDER_NAME)
        try:
            folder = tv.home_dir()
        finally:
            os.environ[FOLDER_NAME] = kept
        self.assertEqual(folder, Path(SCRATCH_HOME) / tv.IDENTITY["home_folder"])
        self.assertNotEqual(Path.home(), real)

    def test_a_program_a_test_starts_is_sealed_too(self):
        module = Path(SCRIPT).stem
        code = f"import sys; sys.path.insert(0, {str(Path(SCRIPT).parent)!r}); import {module} as t; print(t.home_dir())"
        env = {k: v for k, v in os.environ.items() if k != FOLDER_NAME}
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(out.stdout.strip(), str(Path(SCRATCH_HOME) / tv.IDENTITY["home_folder"]), out.stderr)

    def test_every_test_file_takes_the_scratch_home_before_the_server(self):
        module = Path(SCRIPT).stem
        files = sorted(Path(__file__).resolve().parent.glob("test_*.py"))
        self.assertGreater(len(files), 5)
        for file in files:
            text = file.read_text(encoding="utf-8")
            seal = re.search(r"^(?:from scratch_home import|import scratch_home)", text, flags=re.M)
            server = re.search(rf"^(?:import {module}|from {module} import|import test_|from test_)", text, flags=re.M)
            self.assertTrue(seal, f"{file.name} never imports scratch_home")
            self.assertTrue(server, f"{file.name} never imports the server")
            self.assertLess(seal.start(), server.start(), f"{file.name} imports the server before scratch_home")


class InstalledAppTests(unittest.TestCase):
    """Which apps are installed decides what a name means, and that differs from Mac to Mac."""

    def test_no_test_sees_the_apps_of_the_mac_it_runs_on(self):
        self.assertEqual(tv.PeekabooBackend(tv.Settings(), Path(SCRATCH_HOME) / "shots").installed_apps(), [])


class NotificationTests(unittest.TestCase):
    """macOS shows what `osascript` posts on the real screen, and keeps it."""

    def test_a_notification_from_a_test_or_a_program_it_starts_reaches_only_the_stand_in(self):
        self.assertTrue(shutil.which("osascript").startswith(SCRATCH_HOME))
        words = f"seal {os.getpid()}"
        tv.PeekabooBackend(tv.Settings(), Path(SCRATCH_HOME) / "shots").notify(f"{words} here")
        code = (f"import sys; sys.path.insert(0, {str(Path(SCRIPT).parent)!r}); import {Path(SCRIPT).stem} as t; "
                f"t.PeekabooBackend(t.Settings(), t.home_dir() / 'shots').notify('{words} there')")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        calls = Path(OSASCRIPT_CALLS).read_text(encoding="utf-8")
        self.assertIn(f"{words} here", calls)
        self.assertIn(f"{words} there", calls)

    def test_every_program_that_runs_a_real_model_has_notifications_off(self):
        folder = Path(__file__).resolve().parent
        # bench_model.py only says what --model means, and the programs that call it are the ones that run it
        programs = [p for p in [*folder.glob("*.py"), *(folder.parent / "tools").glob("*.py")]
                    if not p.name.startswith("test_") and p.name != "bench_model.py"
                    and re.search(r'"claude_model"|model_settings\(', p.read_text(encoding="utf-8"))]
        self.assertGreater(len(programs), 3)
        for program in programs:
            self.assertIn('"notify": False', program.read_text(encoding="utf-8"), program.name)


class ImportedServerTests(unittest.TestCase):
    """The older settings folder is renamed by the program only, never by code that imports the server."""

    def pretend_home(self):
        home = Path(tempfile.mkdtemp(prefix="old-folder-", dir=SCRATCH_HOME))
        old = home / tv.IDENTITY["legacy_home_folders"][0]
        old.mkdir()
        (old / "token").write_text("kept\n")
        return home, old

    def run_python(self, home, *argv):
        env = {k: v for k, v in os.environ.items() if k != FOLDER_NAME}
        env["HOME"] = str(home)
        out = subprocess.run([sys.executable, *argv], capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()

    def test_importing_the_server_leaves_the_older_folder_alone_and_reads_it(self):
        home, old = self.pretend_home()
        code = (f"import sys; sys.path.insert(0, {str(Path(SCRIPT).parent)!r}); import {Path(SCRIPT).stem} as t; "
                "print(t.home_dir()); print(t.load_token())")
        self.assertEqual(self.run_python(home, "-c", code).splitlines(), [str(old), "kept"])
        self.assertEqual([p.name for p in home.iterdir()], [old.name])

    def test_the_program_itself_renames_it_once(self):
        home, old = self.pretend_home()
        self.assertEqual(self.run_python(home, SCRIPT, "token"), "kept")
        self.assertFalse(old.exists())
        self.assertEqual((home / tv.IDENTITY["home_folder"] / "token").read_text(), "kept\n")


class LoginItemTests(unittest.TestCase):
    def test_a_login_item_folder_chosen_by_hand_never_reaches_launchctl(self):
        # launchctl starts the server outside the test, with the owner's real home folder
        folder = Path(tempfile.mkdtemp(prefix="login-items-", dir=SCRATCH_HOME))
        (folder / "launchctl").write_text(f'#!/bin/sh\necho "$@" >> "{folder}/calls"\n')
        (folder / "launchctl").chmod(0o700)
        env = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", AGENTS_NAME: str(folder / "agents")}
        for state in ("on", "status", "off"):
            out = subprocess.run([sys.executable, SCRIPT, "autostart", state], capture_output=True, text=True,
                                 timeout=30, env=env)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertFalse((folder / "calls").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
