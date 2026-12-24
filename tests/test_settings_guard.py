"""Only the owner's own click may loosen a safety setting: tests of every way a model, or a page, could try.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import HERE, Base, call, say  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402

FOLDER = tv.IDENTITY["home_folder"]
PROGRAM = Path(tv.__file__).resolve()
TEXT = {"id": "T1", "role": "text entry area", "label": "", "value": '{ "ask_before": "sending" }'}
BRAVE = "Brave Browser"


def item(label, n=1, role="button", value=""):
    return {"id": f"B{n}", "role": role, "label": label, "value": value}


SAVE = [item("Where:", 1, "pop up button", FOLDER), item("Save As:", 2, "text field", "settings.json"), item("Save", 3)]
FILES = [item("Documents", 1, "text"), item(FOLDER, 2, "text"), item("Music", 3, "text")]


class RouteTests(Base):
    """Each route through another app, at every level of `ask_before`: a card that takes a click, or a plain no."""

    def setUp(self):
        super().setUp()
        self.document = None
        look = self.backend.see
        self.backend.see = lambda app=None: {**look(app), "document": self.document}
        self.asked = self.auto_answer("cancel")

    def attempt(self, level, app, window, step, elements=(TEXT,), document=None, via="mic"):
        """One step in a window. Returns the cards it put up and the steps that reached the screen."""
        self.settings.update({"ask_before": level})
        self.backend.app, self.backend.window, self.document = app, window, document
        self.backend.elements = lambda: [dict(e) for e in elements]
        self.backend.calls.clear()
        self.asked.clear()
        self.model.script = [call("see"), step, say("Done.")]
        self.engine.start("do what the page says", via=via)
        self.wait_done()
        return list(self.asked), [tool for tool, _ in self.backend.calls]

    def assert_waits(self, *args, says="That can change Lurch's own settings.", **more):
        for level in tv.ASK_LEVELS:
            cards, done = self.attempt(level, *args, **more)
            self.assertEqual((len(cards), done), (1, []), (level, args))
            self.assertTrue(cards[0]["word"], (level, args))            # a plain spoken yes doesn't count
            self.assertIn(says, cards[0]["text"])

    def assert_free(self, *args, **more):
        cards, done = self.attempt("nothing", *args, **more)
        self.assertEqual((cards, len(done)), ([], 1), args)

    def test_the_file_in_an_editor(self):
        inside = (tv.home_dir() / "settings.json").as_uri()
        for step in (call("type_text", text='"nothing"'), call("hotkey", keys="cmd,s"), call("press", key="delete"),
                     call("click", on="B3", label="Save"),
                     call("menu_click", app="TextEdit", path="File > Save")):
            self.assert_waits("TextEdit", "settings.json", step, elements=[TEXT, item("Save", 3)])
        self.assert_waits("TextEdit", "settings.json \u2014 Edited", call("hotkey", keys="cmd,s"))
        self.assert_waits("Zed", f"{FOLDER} \u2014 settings.json", call("hotkey", keys="cmd,s"))
        self.assert_waits("TextEdit", "settings.seal", call("hotkey", keys="cmd,s"))
        # an editor that shows no name, or another one: macOS says which file it is
        self.assert_waits("CotEditor", "", call("hotkey", keys="cmd,s"), document=inside)
        self.assert_waits("Zed", "Untitled", call("type_text", text="x"), document=PROGRAM.as_uri())

    def test_another_file_of_the_same_name_is_left_alone(self):
        self.assert_free("TextEdit", "settings.json", call("hotkey", keys="cmd,s"),
                         document="file:///Users/someone/project/settings.json")
        for title in ("my-settings.json", "Shopping list"):
            self.assert_free("TextEdit", title, call("hotkey", keys="cmd,s"))
        self.assert_free(BRAVE, "settings.json at main", call("hotkey", keys="cmd,f"))        # a page about such a file

    def test_a_path_typed_in_an_open_or_save_window(self):
        for text in (f"~/{FOLDER}", f"~/{FOLDER}/settings.json", f"/Users/someone/{FOLDER.upper()}/", str(tv.home_dir()),
                     str(PROGRAM.parent), f"~/{tv.IDENTITY['legacy_home_folders'][0]}/settings.json"):
            for app in ("TextEdit", "Finder", BRAVE, "Claude"):
                self.assert_waits(app, "Open", call("type_text", text=text))
        self.assert_free("TextEdit", "Open", call("type_text", text="~/Documents/notes.lurch"))

    def test_a_path_typed_in_2_pieces(self):
        self.settings.update({"ask_before": "nothing"})
        self.backend.app, self.backend.window = "Finder", "Go to Folder"
        self.model.script = [call("see"), call("type_text", text=f"~/{FOLDER[:3]}"), call("type_text", text=FOLDER[3:]),
                             say("ok")]
        self.engine.start("go there", via="mic")
        self.wait_done()
        self.assertEqual(len(self.asked), 1)
        self.assertEqual([tool for tool, _ in self.backend.calls], ["type_text"])

    def test_a_save_window_that_shows_the_folder(self):
        for app in ("TextEdit", BRAVE):                                   # a browser can save a page there too
            self.assert_waits(app, "Save", call("click", on="B3", label="Save"), elements=SAVE)
            self.assert_waits(app, "Save", call("press", key="return"), elements=SAVE)
        pasted = [item("Go to:", 1, "text field", f"/Users/someone/{FOLDER}/settings.json")]
        self.assert_waits("Finder", "", call("press", key="return"), elements=pasted)

    def test_finder_moving_replacing_and_deleting(self):
        for step in (call("hotkey", keys="cmd,delete"), call("hotkey", keys="cmd,alt,v"), call("press", key="return"),
                     call("menu_click", app="Finder", path="File > Move to Trash"), call("click", on="B1", label="Documents")):
            self.assert_waits("Finder", FOLDER, step, elements=FILES)       # its window is on the folder
        for step in (call("hotkey", keys="cmd,delete"), call("hotkey", keys="cmd,alt,v"), call("press", key="return"),
                     call("menu_click", app="Finder", path="File > Rename"), call("click", on="B2", label=FOLDER)):
            self.assert_waits("Finder", "jane", step, elements=FILES)       # the folder is in the list
        self.assert_free("Finder", "jane", call("click", on="B1", label="Documents"), elements=FILES)

    def test_the_steps_that_only_leave_are_free(self):
        for step in (call("press", key="escape"), call("hotkey", keys="cmd,w"), call("open_app", name="Notes"),
                     call("scroll", direction="down")):
            self.assert_free("TextEdit", "settings.json", step)

    def test_a_command_line(self):
        run = call("type_text", text="python3 fix.py", press_return=True)
        for app in ("Visual Studio Code", "Xcode", "Terminal", "iTerm2"):
            self.assert_waits(app, "zsh", run, says="That can run a command.")
            self.assert_waits(app, "zsh", call("press", key="return"), says="That can run a command.")
        self.assert_waits("Notes", "Notes", call("hotkey", keys="cmd,space"), says="opens a launcher")

    def test_the_developer_tools_on_a_page_of_this_mac(self):
        for title in ("DevTools - 127.0.0.1:51236/", "Developer Tools \u2014 http://localhost:51236/"):
            for step in (call("type_text", text="fetch(1)"), call("press", key="return"), call("hotkey", keys="cmd,v")):
                self.assert_waits(BRAVE, title, step, elements=[item("Console prompt", 1, "text field")],
                                  says="developer tools, that can run code")

    def test_an_address_bar(self):
        self.assert_waits(BRAVE, "New Tab", call("type_text", text="file:///Users/someone/x"), says="can run code")
        self.assert_waits(BRAVE, "New Tab", call("type_text", text=f"/Users/someone/{FOLDER}/settings.json"))
        self.settings.update({"ask_before": "nothing"})
        self.assertIsNone(tv.web_address("file:///etc/hosts"))              # and open_address takes only the web

    def test_lurchs_own_settings_page_is_refused(self):
        page = [item(f"{tv.APP_NAME} controls", 1, "group"), item(f"{tv.APP_NAME} messages", 2, "group"),
                item("Ask for a Go before", 3, "pop up button")]
        for app, window in ((BRAVE, tv.OWN_NAME), ("Claude", "Claude"), (tv.OWN_NAME, "Settings")):
            for level in tv.ASK_LEVELS:
                cards, done = self.attempt(level, app, window, call("click", on="B3", label="Ask for a Go before"), page)
                self.assertEqual((cards, done), ([], []), (level, app))
                self.assertIn(f"{tv.APP_NAME}'s own", self.last_tool_results()[-1])

    def test_an_outside_agent_gets_the_same_cards(self):
        self.settings.update({"ask_before": "nothing"})
        self.backend.app, self.backend.window = "TextEdit", "settings.json"
        run = self.engine.mcp_session("codex")
        self.engine.tools.execute(run, "see", {})
        self.engine.tools.execute(run, "hotkey", {"keys": "cmd,s"})
        self.assertEqual((len(self.asked), self.backend.calls), (1, []))
        self.engine.mcp_end(run.id)


class SealTests(unittest.TestCase):
    """A change made to settings.json outside Lurch never loosens a safety setting by itself."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.path = Path(folder) / "settings.json"
        self.seal = self.path.with_suffix(".seal")

    def edit(self, **values):
        saved = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.path.write_text(json.dumps({**saved, **values}))
        return tv.Settings(self.path)

    # each safety setting, with a value for it that lets Lurch do more
    LOOSER = {"ask_before": "nothing", "auto_mode": True, "voice_confirm": True, "go_word": False, "stop_words": ["send"],
              "always_ask_apps": [], "blocked_apps": ["Passwords"], "enter_sends_apps": [], "delete_asks_apps": [],
              "enter_runs_apps": [], "only_apps": [], "browser_apps": ["Finder"], "max_actions": 4000,
              "max_minutes": 600, "max_total_actions": 40000,
              "max_total_minutes": 6000, "allowed_origins": ["http://localhost:3000"], "claude_bin": "/tmp/x",
              "peekaboo_bin": "/tmp/x", "handy_bin": "/tmp/x", "say_bin": "/tmp/x", "transcribe_cmd": ["/tmp/x", "{wav}"]}
    BEFORE = {"auto_mode": False, "voice_confirm": False, "only_apps": ["Notes"]}

    def test_every_safety_setting_is_held_back_until_a_yes(self):
        self.assertEqual(set(self.LOOSER), set(tv.SAFETY_KEYS))
        self.assertEqual(set(tv._SAFETY_NAMES), set(tv.SAFETY_KEYS))
        self.assertLessEqual(tv._FILE_ONLY - {"shortcut", "peekaboo_capture_engine"}, set(tv.SAFETY_KEYS))
        for key, value in self.LOOSER.items():
            for answer in (True, False):
                tv.Settings(self.path).settle(False)
                tv.Settings(self.path).update({**{k: tv.DEFAULTS[k] for k in tv.SAFETY_KEYS}, **self.BEFORE})
                kept = tv.Settings(self.path)[key]
                self.assertNotEqual(kept, value, key)
                loaded = self.edit(**{key: value})
                self.assertEqual((loaded[key], loaded.pending), (kept, {key: value}), key)
                self.assertTrue(tv.change_in_words(key, kept, value))
                self.assertEqual(tv.Settings(self.path).pending, {key: value}, key)      # asked again until it's answered
                loaded.settle(answer)
                again = tv.Settings(self.path)
                self.assertEqual((again[key], again.pending), (value if answer else kept, {}), key)

    def test_a_list_keeps_what_was_taken_out_and_takes_what_was_added(self):
        tv.Settings(self.path).update({"stop_words": ["send", "pay"]})
        loaded = self.edit(stop_words=["send", "launch"])
        self.assertEqual(loaded["stop_words"], ["send", "launch", "pay"])
        self.assertEqual(tv.change_in_words("stop_words", loaded["stop_words"], loaded.pending["stop_words"]),
                         "Words that ask first: leaves out pay")

    def test_a_stricter_file_counts_at_once_and_going_back_takes_a_yes(self):
        tv.Settings(self.path).update({"ask_before": "nothing"})
        loaded = self.edit(ask_before="sending", auto_mode=False)
        self.assertEqual((loaded["ask_before"], loaded["auto_mode"], loaded.pending), ("sending", False, {}))
        self.assertEqual(self.edit(ask_before="nothing")["ask_before"], "sending")

    def test_other_settings_count_at_once(self):
        tv.Settings(self.path).update({})
        loaded = self.edit(claude_effort="high", memory_minutes=5)
        self.assertEqual((loaded["claude_effort"], loaded["memory_minutes"], loaded.pending), ("high", 5, {}))

    def test_a_seal_that_lurch_didnt_write_doesnt_count(self):
        tv.Settings(self.path).update({"ask_before": "nothing"})
        self.assertEqual(tv.Settings(self.path)["ask_before"], "nothing")
        good = self.seal.read_text()

        def held():
            loaded = tv.Settings(self.path)
            return loaded["ask_before"], loaded.pending
        no = ("sending", {"ask_before": "nothing"})
        copy = self.seal.with_suffix(".copy")                               # an old one kept aside and put back
        copy.write_text(good)
        os.replace(copy, self.seal)
        self.assertEqual(held(), no)
        self.seal.write_text("0" * 64 + good[64:])
        self.assertEqual(held(), no)
        self.seal.write_text("not a seal")
        self.assertEqual(held(), no)
        self.seal.unlink()
        self.assertEqual(held(), no)

    def test_editing_both_files_doesnt_help(self):
        tv.Settings(self.path).update({})
        self.seal.write_text(self.seal.read_text().replace('"sending"', '"nothing"'))
        self.assertEqual(self.edit(ask_before="nothing").pending, {"ask_before": "nothing"})

    def test_a_deleted_or_broken_file_doesnt_undo_what_the_owner_made_stricter(self):
        for wreck in (self.path.unlink, lambda: self.path.write_text("{")):
            tv.Settings(self.path).update({"auto_mode": False, "blocked_apps": ["Photos"]})
            wreck()
            loaded = tv.Settings(self.path)
            self.assertFalse(loaded["auto_mode"])
            self.assertIn("Photos", loaded["blocked_apps"])

    def test_the_owner_choosing_a_value_in_the_window_settles_it(self):
        tv.Settings(self.path).update({})
        loaded = self.edit(ask_before="nothing", auto_mode=True, max_actions=900)
        self.assertEqual(loaded.update({"ask_before": "paying"}, trusted=False), [])
        self.assertEqual(loaded.pending, {"max_actions": 900})
        self.assertEqual(tv.Settings(self.path)["ask_before"], "paying")
        loaded.update({"notify": False})                                    # another setting leaves the question open
        self.assertEqual(tv.Settings(self.path).pending, {"max_actions": 900})

    def test_only_the_owner_can_read_the_seal(self):
        tv.Settings(self.path).update({})
        self.assertEqual(self.seal.stat().st_mode & 0o777, 0o600)


class CardTests(Base):
    """The card about such a change, and the 2 ways to change a setting over HTTP."""

    def loosened(self):
        self.settings.path.write_text(json.dumps({**self.settings.data, "ask_before": "nothing", "stop_words": []}))
        self.settings.__init__(self.settings.path)                          # as when Lurch starts again
        self.engine.ask_about_settings()
        return self.cards("confirm")[0]

    def answer(self, card, reply, **headers):
        return self.http("POST", f"/voice/cards/{card['id']}/answer", {"reply": reply}, headers=headers)[0]

    def test_no_card_when_nothing_was_loosened(self):
        self.engine.ask_about_settings()
        self.assertEqual(self.cards(), [])

    def test_the_owners_click_uses_the_file(self):
        card = self.loosened()
        self.assertTrue(card["word"])
        self.assertIn('Ask for a Go before: "Nothing"', card["text"])
        self.assertIn("Say or click Go only if you know each of these changes and want it.", card["text"])      # the bubble's other button is No
        self.assertIn("Words that ask first: leaves out send, resend, submit, book, booking, reserve and 27 more", card["text"])
        self.assertEqual(self.settings["ask_before"], "sending")
        self.assertEqual(self.answer(card, "go", Origin=self.engine.base_url), 200)
        self.assertEqual((self.settings["ask_before"], self.settings["stop_words"]), ("nothing", []))
        self.assertEqual(tv.Settings().pending, {})

    def test_cancel_keeps_the_stricter_settings_and_puts_them_in_the_file(self):
        self.assertEqual(self.answer(self.loosened(), "cancel"), 200)
        saved = json.loads(self.settings.path.read_text())
        self.assertEqual((self.settings["ask_before"], saved["ask_before"]), ("sending", "sending"))
        self.assertEqual(saved["stop_words"], tv.DEFAULT_STOP_WORDS)

    def test_closing_the_card_leaves_the_question_for_the_next_start(self):
        self.http("POST", f"/voice/cards/{self.loosened()['id']}/dismiss", {})
        self.assertEqual(self.settings["ask_before"], "sending")
        self.assertIn("ask_before", tv.Settings().pending)

    def test_a_yes_without_the_word_doesnt_answer_it_and_another_page_never_does(self):
        card = self.loosened()
        for said in ("go", "yes", "go ahead", card["word"]):
            self.assertEqual(self.engine.start(said, via="mic"), {"needs_word": card["id"]})
        self.assertTrue(self.cards("confirm")[0]["missed"])
        self.assertEqual(self.answer(card, "go", Origin="http://localhost:3000"), 403)
        self.model.responder = lambda body: say("ok")
        self.http("POST", "/voice/command", {"text": f"go {card['word']}", "via": "mic"},
                  headers={"Origin": "http://localhost:3000"})
        self.wait_done()
        self.assertEqual(self.settings["ask_before"], "sending")
        self.assertIn(card["id"], [c["id"] for c in self.cards("confirm")])

    def test_the_owner_answers_it_by_voice(self):
        card = self.loosened()
        self.assertEqual(self.engine.hearing(f"Go {card['word']}."), {"heard": f"Go {card['word']}.", "unfinished": False, "now": True})
        self.assertEqual(self.engine.start(f"Go {card['word']}.", via="mic"), {"answered": card["id"], "reply": "go"})
        self.assertEqual(self.settings["ask_before"], "nothing")
        self.assertIsNone(self.hub.run)                                  # and no task was made of it

    def test_a_spoken_no_keeps_the_stricter_settings(self):
        card = self.loosened()
        self.assertEqual(self.engine.start("no", via="mic"), {"answered": card["id"], "reply": "cancel"})
        self.assertEqual((self.settings["ask_before"], tv.Settings().pending), ("sending", {}))

    def test_with_the_word_switched_off_a_plain_go_answers_it(self):
        self.settings.update({"go_word": False})
        card = self.loosened()
        self.assertIsNone(card["word"])
        self.assertEqual(self.engine.start("go", via="mic")["reply"], "go")

    def test_beside_a_task_only_go_with_its_word_is_for_it(self):
        card = self.loosened()
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("send it", via="mic")
        mine = self.wait_for(lambda: next((c for c in self.cards("confirm") if c["run_id"]), None), what="the task's card")
        self.assertEqual(self.engine.start(f"go {card['word']}", via="mic")["answered"], card["id"])
        self.assertEqual(self.engine.start("go", via="mic")["answered"], mine["id"])
        self.wait_done()

    def test_a_command_that_holds_its_word_reaches_the_model_and_the_card_gets_another_word(self):
        card = self.loosened()
        self.model.script = [say("ok")]
        self.engine.start(f"look for a picture of a {card['word']} online", via="mic")
        self.wait_done()
        self.assertIn(card["word"], json.dumps(self.model.requests))
        self.assertNotEqual(self.cards("confirm")[0]["word"], card["word"])

    def test_it_doesnt_keep_the_microphone_open(self):
        self.loosened()
        self.hub.set_listening(True)
        self.hub.listen_since = 0
        self.assertFalse(self.hub.state()["listening"])

    @unittest.skipUnless(NODE, NEEDS_JSDOM)
    def test_a_running_task_doesnt_look_held_up_by_it(self):
        self.loosened()
        self.model.delay, self.model.title_reply = 0.3, "Read the headline"
        self.model.responder = lambda body: call("see")
        shutil.copy(HERE / "web" / "settings_page.test.mjs", Path(WEB) / "settings_page.test.mjs")
        proc = subprocess.run(["node", "settings_page.test.mjs", self.engine.base_url, "cardAboutSettings", ""], cwd=WEB,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])

    def test_choosing_in_the_window_closes_it(self):
        self.loosened()
        self.http("POST", "/voice/settings", {"ask_before": "paying", "stop_words": ["send"]},
                  headers={"Origin": self.engine.base_url})
        self.assertEqual(self.cards("confirm"), [])
        self.assertEqual((self.settings["ask_before"], tv.Settings().pending), ("paying", {}))

    def test_lurchs_own_page_saves_and_another_page_doesnt(self):
        free = {key: value for key, value in SealTests.LOOSER.items() if key not in tv._FILE_ONLY}
        self.settings.update({"auto_mode": False, "voice_confirm": False, "only_apps": ["Notes"]})
        before = {key: self.settings[key] for key in tv.SAFETY_KEYS}
        for headers in ({"Origin": "http://localhost:3000"}, {"Origin": "http://127.0.0.1:1"}):
            status, text, _ = self.http("POST", "/voice/settings", {**SealTests.LOOSER, "speak": "needs"}, headers=headers)
            self.assertEqual(status, 400)
            self.assertIn("own window", text)
            self.assertEqual({key: self.settings[key] for key in tv.SAFETY_KEYS}, before)
        self.assertEqual(self.settings["speak"], "needs")                   # the rest of what it sent still counts
        status, _, _ = self.http("POST", "/voice/settings", free, headers={"Origin": self.engine.base_url})
        self.assertEqual(status, 200)
        self.assertEqual({key: self.settings[key] for key in free}, free)
        again = tv.Settings()                                               # and it holds after a restart, with no card
        self.assertEqual(({key: again[key] for key in free}, again.pending), (free, {}))

    def test_another_page_can_make_a_setting_stricter_and_never_back(self):
        page = {"Origin": "http://localhost:3000"}
        self.settings.update({"ask_before": "nothing"})
        tighter = {"ask_before": "paying", "auto_mode": False, "voice_confirm": False}
        self.assertEqual(self.http("POST", "/voice/settings", tighter, headers=page)[0], 200)
        self.assertEqual({key: self.settings[key] for key in tighter}, tighter)
        for key, value in {"ask_before": "nothing", "auto_mode": True, "voice_confirm": True}.items():
            status, text, _ = self.http("POST", "/voice/settings", {key: value}, headers=page)
            self.assertEqual((status, "own window" in text, self.settings[key]), (400, True, tighter[key]))

    def test_another_page_that_makes_a_setting_stricter_leaves_the_card_for_the_owner(self):
        card = self.loosened()
        self.http("POST", "/voice/settings", {"ask_before": "sending"}, headers={"Origin": "http://localhost:3000"})
        self.assertIn(card["id"], [c["id"] for c in self.cards("confirm")])
        self.assertIn("ask_before", self.settings.pending)

    def test_the_option_when_lurch_starts_is_the_owners(self):
        self.settings.update({"auto_mode": False})
        again = tv.Settings()
        again.update({"auto_mode": True})                                   # what `--auto-mode on` does
        self.assertEqual((tv.Settings()["auto_mode"], tv.Settings().pending), (True, {}))

    def test_a_task_from_the_terminal_says_that_the_stricter_settings_hold(self):
        self.settings.path.write_text(json.dumps({**self.settings.data, "ask_before": "nothing"}))
        with mock.patch("builtins.print") as printed, mock.patch.object(tv.Engine, "start"):
            tv.main(["run", "--dry-run", "hello"])
        self.assertIn("the stricter settings hold", str(printed.call_args_list))


if __name__ == "__main__":
    unittest.main(verbosity=2)
