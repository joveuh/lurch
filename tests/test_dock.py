"""Tests that Lurch's Python never gets an icon of its own in the Dock.

On 2026-12-24 the owner saw a rocket named "Python" in their Dock. Python from Homebrew or Apple is an app bundle, and
the server signed up as that app once it had listed the screen's windows and then asked which app has the keyboard.

Run everything with:  python3 -m unittest discover -s tests
"""
import ctypes
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# Imports the server in a process of its own, then reads what that process's bundle now says about itself.
ASK = """
import ctypes, sys
sys.path.insert(0, sys.argv[1])
import lurch
cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
ref = ctypes.c_void_p
cf.CFBundleGetMainBundle.restype = ref
cf.CFStringCreateWithCString.restype, cf.CFStringCreateWithCString.argtypes = ref, [ref, ctypes.c_char_p, ctypes.c_uint32]
cf.CFBundleGetValueForInfoDictionaryKey.restype, cf.CFBundleGetValueForInfoDictionaryKey.argtypes = ref, [ref, ref]
cf.CFStringGetCString.argtypes = [ref, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
key = cf.CFStringCreateWithCString(None, b"LSUIElement", 0x08000100)
value, text = cf.CFBundleGetValueForInfoDictionaryKey(cf.CFBundleGetMainBundle(), key), ctypes.create_string_buffer(16)
print(text.value.decode() if value and cf.CFStringGetCString(value, text, 16, 0x08000100) else "nothing")
"""


class Background(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin", "only a Mac has a Dock")
    def test_a_process_that_imports_the_server_is_a_background_one(self):
        said = subprocess.run([sys.executable, "-c", ASK, str(ROOT)], capture_output=True, text=True, timeout=60)
        self.assertEqual(said.stdout.strip(), "1", said.stderr)

    def test_it_marks_the_bundle_in_memory_and_lets_go_of_the_words(self):
        cf = mock.MagicMock()
        cf.CFStringCreateWithCString.side_effect = lambda _, text, __: text
        with mock.patch.object(tv.sys, "platform", "darwin"), mock.patch.object(ctypes, "CDLL", return_value=cf):
            tv.stay_out_of_dock()
        cf.CFDictionarySetValue.assert_called_once_with(cf.CFBundleGetInfoDictionary.return_value, b"LSUIElement", b"1")
        self.assertEqual(cf.CFRelease.call_args_list, [mock.call(b"LSUIElement"), mock.call(b"1")])

    def test_it_does_nothing_off_a_mac_and_never_stops_the_start(self):
        with mock.patch.object(tv.sys, "platform", "linux"), mock.patch.object(ctypes, "CDLL") as load:
            tv.stay_out_of_dock()
        load.assert_not_called()
        with mock.patch.object(tv.sys, "platform", "darwin"), \
                mock.patch.object(ctypes, "CDLL", side_effect=OSError("no such library")):
            tv.stay_out_of_dock()


class SelfTestQuestions(unittest.TestCase):
    def test_the_server_asks_them_only_when_the_self_test_says_so(self):
        for value, wanted in (("1", ["windows", "keyboard"]), ("", [])):
            asked = []
            with mock.patch.dict(tv.os.environ, {"LURCH_DOCK_CHECK": value}), \
                    mock.patch.object(tv, "screen_windows", lambda: asked.append("windows")), \
                    mock.patch.object(tv, "keyboard_owner", lambda: asked.append("keyboard")), \
                    mock.patch.object(tv, "Engine", side_effect=KeyboardInterrupt):     # no server is started
                with self.assertRaises(KeyboardInterrupt):
                    tv.cmd_serve(mock.Mock(port=0, dry_run=True))
            self.assertEqual(asked, wanted)


if __name__ == "__main__":
    unittest.main()
