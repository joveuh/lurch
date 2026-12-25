"""What the desktop app needs from the server: its name from identity.json, the /app/ routes, the label of the
model that answers, speech to text from Handy and the shortcut field on the page. Standard library only."""
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base  # noqa: E402
from webtest_folder import REFUSED, WEB  # noqa: E402

needs_web = unittest.skipUnless(WEB and Path(WEB, "node_modules", "jsdom").exists() and shutil.which("node"),
                                REFUSED or "set LURCH_WEBTEST to a folder where `npm install jsdom` was run")


class NameTests(Base):
    def test_the_name_and_its_values_come_from_identity_json(self):
        on_disk = json.loads((ROOT / "identity.json").read_text(encoding="utf-8"))
        self.assertEqual(tv.IDENTITY, {key: on_disk[key] for key in tv.IDENTITY})
        self.assertEqual(tv.APP_NAME, on_disk["name"])

    def test_a_missing_or_broken_identity_file_falls_back(self):
        path = Path(self.tmp) / "identity.json"
        self.assertEqual(tv.load_identity(path), tv.IDENTITY_FALLBACK)
        for text in ("not json", "[1, 2]"):
            path.write_text(text)
            self.assertEqual(tv.load_identity(path), tv.IDENTITY_FALLBACK)
        path.write_text(json.dumps({"name": "Other Name", "bundle_id": "", "home_folder": "../up",
                                    "legacy_home_folders": [".old", "a/b", 3]}))
        got = tv.load_identity(path)
        self.assertEqual((got["name"], got["bundle_id"], got["home_folder"], got["legacy_home_folders"]),
                         ("Other Name", "local.voice-app", ".lurch", [".old"]))

    def test_it_never_works_on_its_own_window_under_the_new_name_or_the_old_ones(self):
        for app in (tv.APP_NAME, tv.IDENTITY["executable"], "LurchOverlay", "lurch-overlay",
                    "TARS Voice", "TarsOverlay", "tars-overlay"):
            self.assertTrue(tv.is_own_window(app, {}), app)
        for name in (tv.APP_NAME, "TARS Voice"):
            self.assertTrue(tv.is_own_window("Safari", {"window": name}, browsers=["Safari"]))
            regions = [{"label": f"{name} controls"}, {"label": f"{name} messages"}]
            self.assertTrue(tv.is_own_window("Mail", {"elements": regions}))
            self.assertTrue(tv.is_own_window("Mail", {"elements": [{"label": f"{name} command", "role": "text field"}]}))

    def test_the_pages_carry_the_name(self):
        for path in ("/", "/bubble"):
            status, page, _ = self.http("GET", path, token=False)
            self.assertEqual(status, 200)
            self.assertIn(f'data-app="{tv.APP_NAME}"', page)
            self.assertNotIn("__APP_NAME__", page)
            self.assertNotIn("__HOME_FOLDER__", page)
            self.assertNotIn("TARS Voice", page)


class HomeFolderTests(unittest.TestCase):
    """The rename of the settings folder, in a pretend home folder."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="tv-home-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        patches = (mock.patch.object(tv.Path, "home", return_value=self.home),
                   mock.patch.dict(tv.IDENTITY, {"home_folder": ".new-name",
                                                 "legacy_home_folders": [".older", ".old-name"]}),
                   mock.patch.object(tv, "RUN_AS_PROGRAM", True),
                   mock.patch.dict(os.environ))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("LURCH_HOME", None)
        (self.home / ".old-name").mkdir()
        (self.home / ".old-name" / "token").write_text("kept\n")

    def test_the_old_folder_is_renamed_once(self):
        self.assertEqual(tv.home_dir(), self.home / ".new-name")
        self.assertEqual((self.home / ".new-name" / "token").read_text(), "kept\n")
        self.assertFalse((self.home / ".old-name").exists())

    def test_an_existing_new_folder_is_left_alone(self):
        (self.home / ".new-name").mkdir()
        self.assertEqual(tv.home_dir(), self.home / ".new-name")
        self.assertTrue((self.home / ".old-name" / "token").exists())

    def test_nothing_is_renamed_when_the_folder_was_chosen_by_hand(self):
        os.environ["LURCH_HOME"] = str(self.home / "scratch")
        self.assertEqual(tv.home_dir(), self.home / "scratch")
        self.assertTrue((self.home / ".old-name" / "token").exists())
        self.assertFalse((self.home / ".new-name").exists())

    def test_a_folder_that_cannot_be_renamed_stays_in_use(self):
        with mock.patch.object(tv.Path, "rename", side_effect=OSError):
            self.assertEqual(tv.home_dir(), self.home / ".old-name")


class OldNameTests(unittest.TestCase):
    """What was saved or set under the app's earlier name keeps working."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tv-old-name-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        keep = mock.patch.dict(os.environ)
        keep.start()
        self.addCleanup(keep.stop)

    def saved(self, **values):
        path = self.tmp / "settings.json"
        path.write_text(json.dumps(values))
        return tv.Settings(path)

    def test_a_variable_under_the_old_name_is_read_until_the_new_one_is_set(self):
        os.environ.pop("LURCH_HOME", None)
        os.environ["TARS_VOICE_HOME"] = str(self.tmp / "old")
        self.assertEqual(tv.home_dir(), self.tmp / "old")
        os.environ["LURCH_HOME"] = str(self.tmp / "new")
        self.assertEqual(tv.home_dir(), self.tmp / "new")

    def test_the_apps_key_is_taken_out_under_both_names(self):
        os.environ["TARS_VOICE_APP_KEY"] = "o" * 40
        self.assertEqual(tv.take_app_key(), "o" * 40)
        os.environ.update({"TARS_VOICE_APP_KEY": "o" * 40, tv.APP_KEY_NAME: "n" * 40})
        self.assertEqual(tv.take_app_key(), "n" * 40)
        self.assertFalse({"TARS_VOICE_APP_KEY", tv.APP_KEY_NAME} & set(os.environ))

    def test_the_wake_word_is_the_apps_name_and_a_saved_old_default_gains_it(self):
        self.assertEqual(self.saved()["wake_words"], [tv.APP_NAME])
        self.assertEqual(self.saved(wake_words=["tars"])["wake_words"], [tv.APP_NAME, "tars"])
        self.assertEqual(self.saved(wake_words=["computer"])["wake_words"], ["computer"])
        self.assertEqual(self.saved(shortcut="ctrl+shift+space", voice_path="tars")["voice_path"], "app")

    def test_a_login_item_under_the_old_name_is_found_and_replaced(self):
        old, new = self.tmp / f"{tv.OLD_AGENT_LABEL}.plist", self.tmp / f"{tv.AGENT_LABEL}.plist"
        old.write_text("x")

        def autostart(state):
            out = subprocess.run([sys.executable, str(ROOT / "lurch.py"), "autostart", state], capture_output=True,
                                 text=True, timeout=30, env=dict(os.environ, LURCH_AGENTS=str(self.tmp)))
            self.assertEqual(out.returncode, 0, out.stderr)
            return out.stdout
        self.assertIn("is on", autostart("status"))
        autostart("on")
        self.assertEqual((old.exists(), new.exists()), (False, True))
        old.write_text("x")
        autostart("off")
        self.assertEqual((old.exists(), new.exists()), (False, False))


class AppRouteTests(Base):
    KEY = "k" * 40

    def setUp(self):
        super().setUp()
        self.engine.app_key = self.KEY

    def app(self, method, path, body=None, key=None, headers=None, raw=None):
        hdrs = dict(headers or {})
        hdrs[tv.APP_KEY_HEADER] = self.KEY if key is None else key
        status, text, _ = self.http(method, path, body, headers=hdrs, token=False, raw=raw)
        return status, json.loads(text)

    def test_start_gives_the_app_what_it_needs_with_the_right_key(self):
        status, got = self.app("GET", "/app/start")
        self.assertEqual(status, 200)
        self.assertEqual((got["name"], got["token"], got["shortcut"], got["dry_run"]),
                         (tv.APP_NAME, self.engine.token, "ctrl+option+space", True))

    def test_every_app_route_refuses_everyone_else(self):
        refused = (403, {"error": "only the desktop app can change this"})
        for method, path, body in (("GET", "/app/start", None), ("POST", "/app/shortcut", {"shortcut": "cmd+k"}),
                                   ("GET", "/app/other", None)):
            self.assertEqual(self.app(method, path, body, key="w" * 40), refused)
            self.assertEqual(self.app(method, path, body, key=""), refused)
            self.assertEqual(self.app(method, path, body, key="\u00ff" * 40), refused)
            for origin in (self.engine.base_url, "http://localhost:3000", "null", ""):
                self.assertEqual(self.app(method, path, body, headers={"Origin": origin}), refused, origin)
            self.assertEqual(self.app(method, path, body, headers={"Host": "example.com"}), refused)
            status, _, _ = self.http(method, path, body)                  # the page token is not the app's key
            self.assertEqual(status, 403)
        self.assertEqual(self.settings["shortcut"], "ctrl+option+space")

    def test_without_a_key_from_the_app_nothing_gets_in(self):
        self.engine.app_key = ""
        for key in ("", self.KEY):
            self.assertEqual(self.app("GET", "/app/start", key=key)[0], 403)
            self.assertEqual(self.app("POST", "/app/shortcut", {"shortcut": "cmd+k"}, key=key)[0], 403)

    def test_a_good_shortcut_is_saved_and_shown(self):
        status, got = self.app("POST", "/app/shortcut", {"shortcut": "Shift+Control+Space"})
        self.assertEqual((status, got), (200, {"ok": True, "shortcut": "ctrl+shift+space"}))
        _, text, _ = self.http("GET", "/voice/settings")
        self.assertEqual(json.loads(text)["shortcut"], "ctrl+shift+space")
        self.assertEqual(self.hub.state()["shortcut"], "ctrl+shift+space")
        saved = json.loads((Path(self.tmp) / "settings.json").read_text())
        self.assertEqual(saved["shortcut"], "ctrl+shift+space")

    def test_a_bad_shortcut_changes_nothing(self):
        for body, raw in (({"shortcut": "space"}, None), ({"shortcut": "ctrl+tab"}, None), ({}, None),
                          (None, b"not json")):
            status, got = self.app("POST", "/app/shortcut", body, raw=raw)
            self.assertEqual(status, 400)
            self.assertIn("The shortcut needs", got["error"])
        self.assertEqual(self.settings["shortcut"], "ctrl+option+space")

    def test_the_pages_route_still_cannot_change_the_shortcut(self):
        status, text, _ = self.http("POST", "/voice/settings", {"shortcut": "ctrl+shift+space"})
        self.assertEqual(status, 400)
        self.assertIn("shortcut can only be changed", text)
        self.assertEqual(self.settings["shortcut"], "ctrl+option+space")

    def test_health_says_which_app_and_whether_it_is_managed(self):
        for key, managed in ((self.KEY, True), ("", False)):
            self.engine.app_key = key
            got = json.loads(self.http("GET", "/voice/health", token=False)[1])
            self.assertEqual((got["app"], got["managed"]), (tv.APP_NAME, managed))
            self.assertNotIn(self.KEY, json.dumps(got))

    def test_the_key_is_read_once_and_a_short_one_is_ignored(self):
        for given, kept in ((self.KEY, self.KEY), ("a" * 32, "a" * 32), ("a" * 31, "")):
            with mock.patch.dict(os.environ, {tv.APP_KEY_NAME: given}):
                self.assertEqual(tv.take_app_key(), kept)
                self.assertNotIn(tv.APP_KEY_NAME, os.environ)
        self.assertEqual(tv.take_app_key(), "")


class AnsweringTests(Base):
    KEY = "k" * 40

    def said(self, **patch):
        self.settings.update(patch)
        return tv.answering(self.settings)

    def test_a_local_model_id_is_made_readable(self):
        for model_id, label in (("gemma-4-E4B-it-MLX-4bit", "Gemma 4 E4B (4bit)"),
                                ("gemma-4-E4B-it-MLX-8bit", "Gemma 4 E4B (8bit)"),
                                ("gemma-4-31B-it-MLX-8bit", "Gemma 4 31B (8bit)"),
                                ("Qwen3.5-9B-MLX-4bit", "Qwen3.5 9B (4bit)")):
            self.assertEqual(tv.model_label(model_id), label)
        for untidy in ("qwen-test", "gemma4:e2b", "mlx-community/Qwen3-4bit", "llama_3-MLX", "it-4bit", "x"):
            self.assertEqual(tv.model_label(untidy), untidy)

    def test_claude_is_named_with_its_model(self):
        for chosen, label in (("", "Claude"), ("opus", "Claude Opus"), ("sonnet", "Claude Sonnet"),
                              ("haiku", "Claude Haiku"), ("fable", "Claude (fable)")):
            self.assertEqual(self.said(source="claude", claude_model=chosen),
                             {"kind": "claude", "label": label, "where": "Anthropic"})

    def test_a_local_model_says_where_it_runs(self):
        picked = {"source": "omlx", "id": "gemma-4-E4B-it-MLX-4bit"}
        self.assertEqual(self.said(source="local", local_model=picked),
                         {"kind": "local", "label": "Gemma 4 E4B (4bit)", "where": "on this Mac"})
        self.assertEqual(self.said(local_model=None),
                         {"kind": "local", "label": "No local model picked", "where": ""})
        self.assertEqual(self.said(local_model={"source": "ollama", "id": "gpt-oss:120b-cloud"})["where"],
                         "on Ollama's servers")
        self.assertEqual(self.said(local_model=picked, omlx_url="http://192.0.2.1:8000")["where"],
                         "on another computer")

    def test_the_settings_the_state_and_the_app_all_carry_it(self):
        self.engine.app_key = self.KEY
        self.settings.update({"source": "claude", "claude_model": "opus"})
        want = {"kind": "claude", "label": "Claude Opus", "where": "Anthropic"}
        for path in ("/voice/settings", "/voice/state"):
            self.assertEqual(json.loads(self.http("GET", path)[1])["answering"], want, path)
        started = self.http("GET", "/app/start", headers={tv.APP_KEY_HEADER: self.KEY}, token=False)[1]
        self.assertEqual(json.loads(started)["answering"], want)

    def test_the_run_log_still_gets_the_full_name(self):
        self.settings.update({"local_model": {"source": "omlx", "id": "Qwen3.5-9B-MLX-4bit"}})
        self.assertEqual(self.engine.source_label(), "Qwen3.5-9B-MLX-4bit on oMLX")


def handy_model(model_id, name, downloaded=False, recommended=False, size=100, languages=("en",)):
    return {"id": model_id, "name": name, "size_mb": size, "is_downloaded": downloaded,
            "is_recommended": recommended, "accuracy_score": 0.7, "speed_score": 0.9,
            "supported_languages": list(languages)}


HERE_MODEL = "handy-computer/parakeet-v2-gguf/parakeet-v2-Q8_0.gguf"
AWAY_MODEL = "handy-computer/unified-en-gguf/unified-en-Q8_0.gguf"
LIST = [handy_model("org/zeta", "Zeta"), handy_model("org/many", "Many", recommended=True, languages=("en", "de")),
        handy_model(AWAY_MODEL, "Unified English", recommended=True, size=697),
        handy_model(HERE_MODEL, "Parakeet v2", downloaded=True, size=695)]


def recording(rate=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\0\0" * rate)
    return buffer.getvalue()


class StandInHandy(Base):
    """A server whose handy_bin is a stand-in script that lists models and "hears" 1 sentence."""

    def setUp(self):
        super().setUp()
        self.handy = Path(self.tmp) / "handy"
        self.handy.write_text(f'''#!/bin/sh
echo "$@" >> "{self.tmp}/handy-calls"
if [ "$1" = "--list-models" ]; then cat "{self.tmp}/models.json"
elif [ "$4" = "{AWAY_MODEL}" ]; then echo "error: load_model('$4') failed: Model not downloaded" >&2; exit 1
else printf 'model=x\\ntext: open the notes\\n'; fi
''')
        self.handy.chmod(0o700)
        self.list_is(LIST)
        self.settings.update({"handy_bin": str(self.handy)})

    def list_is(self, models):
        (Path(self.tmp) / "models.json").write_text(json.dumps(models))

    def calls(self):
        path = Path(self.tmp) / "handy-calls"
        return path.read_text().splitlines() if path.exists() else []

    def page(self, which):
        shutil.copy(ROOT / "tests" / "web" / "settings_page.test.mjs", Path(WEB) / "settings_page.test.mjs")
        proc = subprocess.run(["node", "settings_page.test.mjs", self.engine.base_url, which, self.engine.app_key],
                              cwd=WEB,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("settings page: all checks passed", proc.stdout)


class SpeechTests(StandInHandy):
    """Handy's models, through the server."""

    def speech(self):
        status, text, _ = self.http("GET", "/voice/speech-models")
        self.assertEqual(status, 200)
        return json.loads(text)

    def pick(self, model_id):
        status, text, _ = self.http("POST", "/voice/settings", {"speech_model": model_id})
        return status, json.loads(text)["problems"]

    def test_the_list_puts_downloaded_models_first_then_recommended_then_by_name(self):
        got = self.speech()
        self.assertEqual([m["name"] for m in got["models"]], ["Parakeet v2", "Many", "Unified English", "Zeta"])
        self.assertEqual(got["models"][0], {"id": HERE_MODEL, "name": "Parakeet v2", "size_mb": 695,
                                            "downloaded": True, "recommended": False, "accuracy_score": 0.7,
                                            "speed_score": 0.9})
        self.assertEqual((got["installed"], got["chosen"], got["install"], got["problem"]), (True, "", None, ""))
        self.assertEqual(got["now"], "Nothing turns speech into words yet.")

    def test_the_list_is_read_once_for_30_seconds(self):
        self.speech()
        self.speech()
        self.assertEqual(self.calls(), ["--list-models --json"])
        self.engine.speech.kept = (self.engine.speech.kept[0], time.time() - 31, self.engine.speech.kept[2])
        self.speech()
        self.assertEqual(len(self.calls()), 2)

    def test_with_nothing_downloaded_it_names_the_recommended_english_model(self):
        self.list_is([m for m in LIST if not m["is_downloaded"]])
        self.assertEqual(self.speech()["install"], {"name": "Unified English", "size_mb": 697})

    def test_without_handy_it_says_so_and_still_names_a_model(self):
        self.settings.update({"handy_bin": str(Path(self.tmp) / "gone")})
        got = self.speech()
        self.assertEqual((got["installed"], got["models"], got["install"]), (False, [], tv.SUGGESTED_SPEECH_MODEL))
        self.assertEqual(got["problem"], "Handy isn't installed on this Mac.")
        self.assertEqual(self.pick(HERE_MODEL), (400, ["Handy isn't installed on this Mac."]))

    def test_a_list_that_cannot_be_read_is_said(self):
        (Path(self.tmp) / "models.json").write_text("not json")
        got = self.speech()
        self.assertEqual((got["installed"], got["models"]), (True, []))
        self.assertEqual(got["problem"], "Handy didn't answer with its list of speech models.")

    def test_only_a_downloaded_model_can_be_picked(self):
        for wrong, words in (("org/made-up", "doesn't list"), (AWAY_MODEL, "isn't downloaded"),
                             ("--help", "isn't the id"), ("../x", "isn't the id"), ("a b", "isn't the id")):
            status, problems = self.pick(wrong)
            self.assertEqual(status, 400, wrong)
            self.assertIn(words, problems[0])
        self.assertEqual(self.settings["speech_model"], "")
        self.assertEqual(self.pick(HERE_MODEL), (200, []))
        self.assertEqual(self.settings["speech_model"], HERE_MODEL)
        self.assertEqual(self.speech()["now"], "Handy's Parakeet v2 model turns your speech into words, on this Mac.")
        self.assertEqual(self.pick(""), (200, []))

    def test_the_picked_model_wins_over_the_command_and_is_passed_to_handy(self):
        other = Path(self.tmp) / "other.sh"
        other.write_text("#!/bin/sh\necho from the command\n")
        other.chmod(0o700)
        self.settings.update({"transcribe_cmd": [str(other), "{wav}"]})
        self.assertEqual(self.engine.transcribe(recording()), "from the command")
        self.assertIn("A command in settings.json", self.speech()["now"])
        self.settings.update({"speech_model": HERE_MODEL})
        self.engine.speech.kept = None                           # its copy of the list is old: no reason to wait for a new one
        before = len(self.calls())
        self.assertEqual(self.engine.transcribe(recording()), "open the notes")
        self.assertEqual(len(self.calls()), before + 1)
        ran = self.calls()[-1]
        self.assertRegex(ran, rf"^--transcribe-file \S+\.wav --model {re.escape(HERE_MODEL)}$")
        self.assertEqual(list((Path(self.tmp) / "audio").glob("*.wav")), [])

    def test_a_model_that_is_gone_is_said_plainly(self):
        self.settings.update({"speech_model": AWAY_MODEL})
        with self.assertRaisesRegex(tv.RunError, "isn't downloaded"):
            self.engine.transcribe(recording())
        self.assertEqual([c.split()[0] for c in self.calls()], ["--transcribe-file", "--list-models"])
        self.settings.update({"handy_bin": str(Path(self.tmp) / "no-handy")})
        with self.assertRaisesRegex(tv.RunError, "Handy isn't installed"):
            self.engine.transcribe(recording())
        self.settings.update({"handy_bin": str(self.handy)})
        self.assertIn("can't use the model", self.speech()["now"])


@needs_web
class SpeechPageTests(StandInHandy):
    def test_the_picker_offers_downloaded_models_and_lists_the_rest(self):
        self.page("speech")

    def test_the_picker_names_a_model_to_install_when_there_is_none(self):
        self.list_is([m for m in LIST if not m["is_downloaded"]])
        self.page("nothingDownloaded")


@needs_web
class ShortcutPageTests(StandInHandy):
    def test_inside_the_app_the_keys_can_be_changed(self):
        self.engine.app_key = "k" * 40
        self.page("shortcutInTheApp")
        self.assertEqual(self.settings["shortcut"], "ctrl+shift+space")

    def test_in_a_browser_the_shortcut_is_only_shown(self):
        self.page("shortcutInABrowser")


@needs_web
class PermissionMessagePageTests(StandInHandy):
    """A message about a permission that is off, on the settings page."""

    def setUp(self):
        super().setUp()
        with mock.patch.object(tv, "STARTED_BY_APP", True):
            self.hub.add_card("error", tv.permission_sentence(["Accessibility"]))

    def test_inside_the_app_its_button_takes_the_place_of_the_way_to_the_menu(self):
        self.page("permissionInTheApp")

    def test_in_a_browser_it_keeps_the_way_to_the_menu(self):
        self.page("permissionInABrowser")


class ManagedServerTests(Base):
    def test_a_missing_permission_names_the_app_that_started_the_server(self):
        with mock.patch.object(tv, "STARTED_BY_APP", True):
            said = tv.permission_message("Screen Recording permission is required")
        self.assertIn(f"is off for {tv.APP_NAME}", said)
        self.assertIn(f'choose "Set Up Permissions\u2026" in {tv.APP_NAME}\'s menu', said)
        self.assertNotIn("the app you started", said)

    def test_sigterm_ends_the_server_cleanly(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        server = subprocess.Popen([sys.executable, str(ROOT / "lurch.py"), "serve", "--dry-run",
                                   "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: server.poll() is None and server.kill())
        self.wait_for(lambda: tv._server_up(port), what="the server to start")
        server.terminate()
        self.assertEqual(server.wait(timeout=5), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
