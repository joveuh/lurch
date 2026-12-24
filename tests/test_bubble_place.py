"""Where the Mac app puts its bubble: the rules and a window that is never put on screen, compiled from the app's own
files. The app's self-test runs the same checks."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch  # noqa: E402,F401

SOURCES = Path(__file__).resolve().parent.parent / "macapp" / "Sources"
RUN = """import Cocoa
var failed = 0
BubbleChecks.run(in: URL(fileURLWithPath: CommandLine.arguments[1])) { good, text, detail in
    print((good ? "PASS " : "FAIL ") + text + (good ? "" : ": " + detail))
    if !good { failed += 1 }
}
exit(failed == 0 ? 0 : 1)
"""


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "needs a Mac with swiftc")
class BubblePlace(unittest.TestCase):
    def test_the_bubble_keeps_off_lurchs_spot_and_goes_back_to_its_owners_place(self):
        with tempfile.TemporaryDirectory(prefix="tv-test-") as folder:
            main = Path(folder) / "main.swift"
            main.write_text(RUN, encoding="utf-8")
            program = Path(folder) / "check"
            built = subprocess.run(["swiftc", "-o", str(program), str(SOURCES / "BubblePosition.swift"),
                                    str(SOURCES / "BubblePanel.swift"), str(SOURCES / "BubbleChecks.swift"), str(main)],
                                   capture_output=True, text=True, timeout=600)
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
            ran = subprocess.run([str(program), folder], capture_output=True, text=True, timeout=120)
            self.assertEqual(ran.returncode, 0, (ran.stdout + ran.stderr)[-3000:])
            self.assertIn("PASS it moves off the spot Lurch is about to act on", ran.stdout)


if __name__ == "__main__":
    unittest.main()
