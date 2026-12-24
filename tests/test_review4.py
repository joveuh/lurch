"""Tests for the faults the fourth review found, one or more per fault, so none can come back.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
import test_lurch as T  # noqa: E402
from test_lurch import AIMED, Base, call, say, question  # noqa: E402

SCRIPT = str(Path(tv.__file__).resolve())
CSP = "Content-Security-Policy"


class Gate(Base):
    def decide(self, tool, front="Notes", label=None, role="", focus=None, secret=False, **args):
        return tv.decide(tool, args, settings=self.settings, front_app=front, element_label=label,
                         element_role=role, focus=focus, secret_on_screen=secret)[0]

    def confirm(self, other_than=()):
        return self.wait_for(lambda: next((c for c in self.cards("confirm") if c["id"] not in other_than), None),
                             what="a confirm card")

    def watch_looks(self, page=None):
        """Count the looks. `page` is a dict: while page["on"] is true, the window in front is this app's page."""
        looks, plain_see = [], self.backend.see

        def see(app=None):
            looks.append(self.backend.app)
            if page is not None:
                self.backend.window = "Lurch" if page["on"] else None
            return plain_see()
        self.backend.see = see
        return looks


# --------------------------------------------------------------------------- 1. the terminal a command was given in

class TerminalTests(Gate):
    def test_the_terminal_a_command_was_given_in_is_off_limits_to_the_model(self):
        self.settings.update({"step_aside": True})
        self.backend.app, self.backend.behind = "kitty", "Notes"          # the command is typed in kitty
        self.model.script = [call("open_app", name="kitty"), call("see"), say("ok")]
        self.engine.start("go", via="terminal")
        self.wait_done()
        results = self.last_tool_results()
        self.assertEqual(results[0], tv.HOME_TEXT)
        self.assertIn("Frontmost app: Notes", results[1])                 # the app behind it is where the work is
        self.assertEqual(self.backend.calls, [])

    def test_even_when_it_could_not_step_away_from_it(self):
        self.settings.update({"step_aside": False, "always_ask_apps": []})
        self.backend.app, self.backend.behind = "kitty", "Notes"
        self.model.script = [call("see"), call("type_text", text="y", press_return=True),
                             call("press", key="return"), say("ok")]
        self.engine.start("go", via="terminal")
        self.wait_done()
        self.assertEqual(self.last_tool_results(), [tv.HOME_TEXT] * 3)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.cards("confirm"), [])

    def test_a_command_from_the_page_leaves_the_browser_open_to_work_in(self):
        self.settings.update({"step_aside": True})
        self.backend.app, self.backend.behind = "Safari", "Notes"
        self.model.script = [call("open_app", name="Safari"), say("ok")]
        self.engine.start("go")                                           # from the page, not a terminal
        self.wait_done()
        self.assertIn("Frontmost app: Safari", self.last_tool_results()[0])

    def test_keys_typed_into_the_terminal_before_the_question_do_not_answer_it(self):
        home = Path(self.tmp) / "home2"
        home.mkdir()
        (home / "settings.json").write_text(json.dumps({
            "source": "local", "omlx_url": self.model.url, "ollama_url": "http://127.0.0.1:9",
            "local_model": {"source": "omlx", "id": "qwen-test"}, "quick_commands": False, "memory_minutes": 0}))
        self.model.delay = 1.0                                            # the model takes a while to get to Send
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Not sent.")]
        master, slave = pty.openpty()
        proc = subprocess.Popen([sys.executable, SCRIPT, "run", "--dry-run", "send it"], stdin=slave,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=dict(os.environ, LURCH_HOME=str(home)))
        os.close(slave)
        try:
            time.sleep(0.4)
            os.write(master, b"y\n")                                      # typed ahead: no question has been put yet
            seen, end = b"", time.time() + 30
            while b"[y/N]" not in seen and time.time() < end:
                if select.select([proc.stdout], [], [], 0.5)[0]:
                    seen += os.read(proc.stdout.fileno(), 4096)
            self.assertIn(b'Click "Send" in Notes?\nSafety setting: "Send a message or an email". [y/N]', seen)
            time.sleep(0.6)
            self.assertIsNone(proc.poll())                                # still waiting: the early y was thrown away
            log = home / "actions.log"
            self.assertNotIn("done after your Go", log.read_text() if log.exists() else "")
            os.write(master, b"n\n")                                      # the real answer
            proc.wait(timeout=20)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            os.close(master)
        outcomes = [json.loads(line)["outcome"] for line in (home / "actions.log").read_text().splitlines()]
        self.assertEqual(outcomes, ["you said no"])


# --------------------------------------------------------------------------- 2. script on this app's own address

class AddressBarTests(Gate):
    def test_only_the_page_itself_can_run_script_on_this_address(self):
        for path in ("/voice/health", "/voice/state", "/voice/token", "/nothing-here"):
            _, _, headers = self.http("GET", path, token=False)
            self.assertTrue(headers[CSP].startswith("sandbox;"), path)    # opened in a tab, it runs no script at all
        _, _, headers = self.http("GET", "/voice/state")
        self.assertTrue(headers[CSP].startswith("sandbox;"))
        _, _, headers = self.http("GET", "/", token=False)
        self.assertNotIn("sandbox", headers[CSP])
        for part in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'"):
            self.assertIn(part, headers[CSP])

    def test_typing_a_script_address_asks_even_when_it_is_split_in_two(self):
        self.backend.app = "Safari"
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("hotkey", keys="cmd,l"),
                             call("type_text", text="javascript:alert(1)", press_return=True),
                             call("hotkey", keys="cmd,l"), call("type_text", text="java"),
                             call("type_text", text="script:alert(1)"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual([question(c) for c in asked], [
            'Type "javascript:alert(1)" and press Return in Safari? In a browser\'s address bar, that can run code.',
            'Type "script:alert(1)" in Safari? In a browser\'s address bar, that can run code.'])
        self.assertTrue(all(c["word"] for c in asked))
        self.assertEqual([c[1].get("text") for c in self.backend.calls if c[0] == "type_text"], ["java"])
        self.assertEqual(self.decide("type_text", focus="field", text="data:text/html,<script>x</script>"), "ask")
        self.assertEqual(self.decide("type_text", focus="field", text="The data: five rows"), "allow")
        self.assertEqual(self.decide("type_text", focus="search", front="Safari", text="example.com/page"), "allow")


# --------------------------------------------------------------------------- 3 and 10. where a step lands after a Go

class AfterGoTests(Gate):
    def test_a_go_given_on_its_own_page_in_the_same_browser_never_lands_on_that_page(self):
        self.backend.app = "Safari"                                       # the work and this app's page share a browser
        page = {"on": False}
        self.watch_looks(page)
        plain_act = self.backend.act

        def act(tool, args):
            if tool == "hotkey":
                page["on"] = False                                        # ctrl+shift+tab: back on the tab with the form
            return plain_act(tool, args)
        self.backend.act = act
        self.model.script = [call("see"), call("click", on="B2", label="Submit"),
                             call("hotkey", keys="ctrl,shift,tab"), call("click", on="B2", label="Submit"), say("ok")]
        self.engine.start("go", via="handy")
        card = self.confirm()
        page["on"] = True                                                 # you went to the page's tab to press Go
        self.hub.answer(card["id"], "go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertTrue(results[1].startswith(tv.OWN_WINDOW_TEXT))        # nothing was done on the page
        self.assertIn("The owner has already said yes to the step that waited", results[1])
        self.assertEqual(self.backend.calls, [("hotkey", {"keys": "ctrl,shift,tab"}),
                                              ("click", {"on": "B2", "label": "Submit"})])
        self.assertEqual(len(self.cards("confirm")) + len([c for c in self.hub.cards if c.kind == "confirm"]) >= 1, True)
        self.assertEqual(len([c for c in self.hub.cards if c.kind == "confirm"]), 1)     # and you were asked once

    def test_a_carried_go_is_for_that_one_step_only(self):
        self.backend.activate = lambda name: None                         # the app won't come back by itself
        self.model.script = [call("see"), call("click", on="B2", label="Send"),
                             call("open_app", name="Notes"), call("click", on="B3", label="Delete"), say("ok")]
        self.engine.start("go", via="handy")
        card = self.confirm()
        self.backend.app = "Safari"
        self.hub.answer(card["id"], "go")
        second = self.confirm(other_than=(card["id"],))                   # Delete is another step: it asks
        self.assertEqual(question(second), 'Click "Delete" in Notes?')
        self.hub.answer(second["id"], "cancel")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app"])

    def test_a_carried_go_is_lost_on_any_step_but_the_way_back(self):
        self.backend.activate = lambda name: None
        self.backend.SCREENS = dict(self.backend.SCREENS, Mail=[("B1", "button", "Next message"),
                                                                ("B2", "button", "Send")])
        self.backend.app = "Mail"
        self.model.script = [call("see"), call("click", on="B2", label="Send"),
                             call("open_app", name="Mail"),
                             call("click", on="B1", label="Next message"),      # on to another draft
                             call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("go", via="handy")
        card = self.confirm()
        self.backend.app = "Safari"
        self.hub.answer(card["id"], "go")
        second = self.confirm(other_than=(card["id"],))                   # that Send is asked about afresh
        self.assertEqual(question(second), 'Click "Send" in Mail?')
        self.hub.answer(second["id"], "cancel")
        self.wait_done()
        self.assertEqual([c[1].get("label") for c in self.backend.calls if c[0] == "click"], ["Next message"])

    def test_a_carried_go_is_for_the_window_it_was_given_in(self):
        sign = tv.ScreenTools._signature
        self.assertNotEqual(sign("click", {"on": "B2"}, "Mail", "Send", "To Bob"),
                            sign("click", {"on": "B2"}, "Mail", "Send", "To the whole company"))
        self.assertEqual(sign("click", {"on": "B2", "label": "x"}, "Mail", "Send", "To Bob"),
                         sign("click", {"on": "E9", "label": "y"}, "mail.app", "Send", "To Bob"))

    def test_a_go_clicked_on_the_page_lands_in_the_app_it_was_for(self):
        self.backend.app = "Mail"
        self.model.script = [call("see"), call("press", key="delete"), say("ok")]
        self.engine.start("go", via="handy")                              # no window of this app was in front
        card = self.confirm()
        self.assertTrue(card["word"])
        self.backend.app = "Safari"                                       # so you clicked Go on the page, in Safari
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.assertEqual(self.backend.activated, ["Mail"])
        self.assertEqual(self.log_lines()[-1], {**self.log_lines()[-1], "target": "delete in Mail",
                                                "outcome": "done after your Go"})

    def test_after_a_question_or_a_wait_the_next_step_looks_again(self):
        looks = self.watch_looks()
        self.model.script = [call("see"), call("ask_user", question="Which one?"), call("press", key="down"),
                             call("wait", seconds=0), call("press", key="down"), say("ok")]
        self.engine.start("go", via="handy")
        card = self.wait_for(lambda: (self.cards("question") or [None])[0], what="the question")
        self.hub.answer(card["id"], "the first")
        self.wait_done()
        # see, then one before the first press and one after it, then one before the second and one after
        self.assertEqual(len(looks), 5)

    def test_a_browser_this_app_has_never_heard_of_gets_the_same_look(self):
        self.backend.app, self.backend.window = "Some New Browser", "x"
        self.backend.SCREENS = {"Some New Browser": [("T9", "text field", "Lurch command"),
                                                     ("B1", "button", "Go")]}
        self.model.script = [call("press", key="return"), call("see"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertEqual(self.last_tool_results(), [tv.own_page_text("Some New Browser")] * 2)
        self.assertEqual(self.backend.calls, [])


# --------------------------------------------------------------------------- 4. what takes a word, whatever else asks

class WordTests(Gate):
    def test_auto_mode_off_does_not_turn_a_delete_into_a_plain_yes(self):
        self.settings.update({"auto_mode": False})
        self.backend.app = "Mail"
        self.model.script = [call("see"), call("press", key="delete"), say("ok")]
        self.engine.start("go", via="handy")
        card = self.confirm()
        self.assertEqual(question(card), "Press Delete in Mail? That can delete something.")
        self.assertTrue(card["word"])
        self.assertEqual(self.engine.start("yes", via="handy").get("needs_word"), card["id"])
        self.assertEqual(self.backend.calls, [])
        self.hub.answer(card["id"], "cancel")
        self.wait_done()

    def test_an_app_that_always_asks_keeps_the_stricter_reason_too(self):
        self.backend.app = "Terminal"
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("hotkey", keys="cmd,delete"), call("press", key="down"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertEqual([(question(c), bool(c["word"])) for c in asked],
                         [("Press cmd+delete in Terminal? That can delete something.", True),
                          ("Press Down in Terminal?", False)])

    def test_a_plain_step_with_auto_mode_off_still_takes_a_spoken_yes(self):
        self.settings.update({"auto_mode": False})
        self.model.script = [call("see"), call("click", on="B1", label="New Note"), say("ok")]
        self.engine.start("go", via="handy")
        card = self.confirm()
        self.assertIsNone(card["word"])
        self.assertEqual(self.engine.start("yes", via="handy").get("reply"), "go")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])


# --------------------------------------------------------------------------- 5 and 7. keys

class KeyTests(Gate):
    def test_nothing_reaches_a_password_field_by_keys_or_by_paste_either(self):
        self.backend.app = "Safari"
        self.model.script = [call("see"), call("click", on="T3", label="Password"),
                             call("press", key="h"), call("hotkey", keys="h"), call("hotkey", keys="shift,h"),
                             call("hotkey", keys="cmd,v"), call("type_text", text="hunter2"), say("ok")]
        self.engine.start("sign in", via="handy")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn("press needs the name of a key", results[2])        # letters are typed, never pressed
        self.assertIn("hotkey needs keys", results[3])
        self.assertIn("hotkey needs keys", results[4])
        self.assertIn("nothing is typed or pasted there for the owner", results[5])
        self.assertIn("nothing is typed or pasted there for the owner", results[6])
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertEqual(self.cards("confirm"), [])

    def test_paste_is_judged_like_typing(self):
        self.assertEqual(self.decide("hotkey", front="Safari", secret=True, keys="cmd,v"), "ask")
        self.assertEqual(self.decide("hotkey", front="Safari", secret=None, keys="cmd,shift,v"), "ask")
        self.assertEqual(self.decide("hotkey", front="Safari", secret=True, focus="field", keys="cmd,v"), "allow")
        self.assertEqual(self.decide("hotkey", front="Notes", secret=False, keys="cmd,v"), "allow")

    def test_every_key_has_one_spelling_and_anything_else_is_refused(self):
        key, combo = tv.canon_key, tv.canon_hotkey
        self.assertEqual([key(k) for k in ("Return ", "ENTER", "kp_enter", "Esc", "DEL", "Backspace",
                                           "forward-delete", "Page Up", "arrow_left", " ", "F5")],
                         ["return", "return", "return", "escape", "delete", "delete",
                          "forwarddelete", "pageup", "left", "space", "f5"])
        for odd in ("a", "7", "", "returnn", "cmd", "\x7f", "f13"):
            self.assertIsNone(key(odd), odd)
        self.assertEqual(combo("Command + Shift + T"), "cmd,shift,t")
        self.assertEqual(combo("shift,cmd,cmd,t"), "cmd,shift,t")
        self.assertEqual(combo("cmd,fn,q"), "cmd,q")                      # fn changes nothing here: it is cmd+q
        self.assertEqual(combo("fn,cmd,delete"), "cmd,forwarddelete")
        self.assertEqual(combo("ctrl,m"), "ctrl,m")
        for odd in ("cmd,q,q", "cmd", "shift,a", "q", "cmd,shift,d,d", "", "cmd,é", "fn,delete"):
            self.assertIsNone(combo(odd), odd)

    def test_what_is_pressed_is_exactly_what_was_judged(self):
        self.model.script = [call("see"), call("hotkey", keys="cmd,q,q"), call("hotkey", keys="Command + Shift + T"),
                             call("press", key="Enter "), call("press", key="del"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertIn("hotkey needs keys", self.last_tool_results()[1])
        self.assertEqual(self.backend.calls, [("hotkey", {"keys": "cmd,shift,t"}), ("press", {"key": "return"}),
                                              ("press", {"key": "delete"})])

    def test_quitting_and_deleting_ask_whatever_else_is_held(self):
        for keys in ("cmd,q", "cmd,fn,q", "cmd,alt,q", "cmd,ctrl,alt,q", "cmd,shift,q"):
            self.assertEqual(self.decide("hotkey", keys=keys), "ask", keys)
        for keys in ("cmd,delete", "cmd,alt,delete", "fn,cmd,delete", "cmd,ctrl,backspace"):
            self.assertEqual(self.decide("hotkey", keys=keys), "ask", keys)
        self.assertEqual(self.decide("hotkey", front="Messages", keys="ctrl,m"), "ask")     # ctrl+m is Return
        self.assertEqual(self.decide("hotkey", front="Mail", keys="ctrl,h"), "ask")         # ctrl+h is Delete
        self.assertEqual(self.decide("press", front="Mail", key="del"), "ask")
        self.assertEqual(self.decide("hotkey", keys="cmd,s"), "allow")

    def test_text_cannot_carry_key_presses_in_disguise(self):
        self.backend.app = "Mail"
        self.model.script = [call("see"), call("type_text", text="oops\\b\\b\\b\\b"), call("type_text", text="a\x7f\x7f"),
                             call("type_text", text="one\u2028two"), call("type_text", text="x\\e"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        for text in self.last_tool_results()[1:]:
            self.assertIn("can't hold control characters or key escapes", text)
        self.assertEqual(self.backend.calls, [])

    def test_scrolling_is_bounded(self):
        self.model.script = [call("see"), call("scroll", direction="DOWN", amount=10 ** 12),
                             call("scroll", direction="up", amount=-7), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertEqual(self.backend.calls, [("scroll", {"direction": "down", "amount": 30}),
                                              ("scroll", {"direction": "up", "amount": 1})])


# --------------------------------------------------------------------------- 6. how many times, and Stop in between

class CountTests(Gate):
    def setUp(self):
        super().setUp()
        self.bin = Path(self.tmp) / "peekaboo"
        self.bin.write_text(T.FAKE_PEEKABOO)
        self.bin.chmod(0o755)
        self.calls_path = Path(self.tmp) / "peekaboo.log"
        os.environ["FAKE_PEEKABOO_LOG"] = str(self.calls_path)
        os.environ["FAKE_PEEKABOO_STYLE"] = "new"
        self.addCleanup(lambda: os.environ.pop("FAKE_PEEKABOO_STYLE", None))
        self.settings.update({"peekaboo_bin": str(self.bin)})

    def argv(self):
        lines = [json.loads(line) for line in self.calls_path.read_text().splitlines()]
        return [a for a in lines if "--help" not in a]

    def test_the_card_and_the_log_say_how_many_times(self):
        self.backend.app = "Mail"
        asked = self.auto_answer("go")
        self.model.script = [call("see"), call("press", key="delete", count=500), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertEqual(question(asked[0]), "Press Delete 20 times in Mail? That can delete something.")
        self.assertEqual(self.backend.calls, [("press", {"key": "delete", "count": 20})])     # and never more than 20
        self.assertEqual(self.log_lines()[-1]["target"], "delete x20 in Mail")

    def test_stop_takes_hold_between_two_presses(self):
        backend = T.NotesPeekaboo(self.settings, Path(self.tmp) / "shots")
        backend.should_stop = lambda: len(self.argv()) >= 3               # Stop arrives after the third press
        with self.assertRaises(tv.Stopped):
            backend.act("press", {"key": "delete", "count": 12})
        self.assertEqual(self.argv(), [["press", "delete", "--foreground", *AIMED, "--json", "--no-remote"]] * 3)

    def test_return_does_not_follow_the_typing_once_stop_is_said(self):
        backend = T.NotesPeekaboo(self.settings, Path(self.tmp) / "shots")
        backend.should_stop = lambda: True
        with self.assertRaises(tv.Stopped):
            backend.act("type_text", {"text": "on my way", "press_return": True})
        self.assertEqual(self.argv(), [["type", "--foreground", "--input-strategy", "synthOnly", "--accept-dispatched", *AIMED,
                                       "--json", "--no-remote", "--", "on my way"]])

    def test_keys_that_only_move_about_go_out_together_and_forward_delete_has_its_spelling(self):
        backend = T.NotesPeekaboo(self.settings, Path(self.tmp) / "shots")
        backend.act("press", {"key": "down", "count": 4})
        backend.act("press", {"key": "forwarddelete"})
        self.assertEqual(self.argv(), [["press", "down", "--foreground", "--count", "4", *AIMED, "--json", "--no-remote"],
                                       ["press", "forward_delete", "--foreground", *AIMED, "--json", "--no-remote"]])

    def test_odd_bytes_from_the_screen_tool_are_read_not_choked_on(self):
        self.bin.write_text("#!/bin/sh\nprintf 'caf\\351 not found' >&2\nexit 1\n")
        backend = T.NotesPeekaboo(self.settings, Path(self.tmp) / "shots")
        with self.assertRaises(tv.ToolError) as caught:
            backend._run(["see"])
        self.assertIn("not found", str(caught.exception))


# --------------------------------------------------------------------------- 8. apps that run what is typed

class RunnerAppTests(Gate):
    def test_terminals_and_script_runners_always_ask(self):
        for name in ("Script Editor", "Automator", "Shortcuts", "kitty", "Alacritty", "WezTerm", "Disk Utility"):
            self.assertEqual(self.decide("open_app", name=name), "ask", name)
            self.assertEqual(self.decide("type_text", front=name, focus="field", text="x"), "ask", name)

    def test_opening_another_app_from_such_an_app_does_not_ask(self):
        # 2026-12-24: "Open Notes?" waited for a Go because a terminal was in front. Opening Notes types nothing there.
        for front in ("Terminal", "System Settings", "Script Editor", None):
            self.assertEqual(self.decide("open_app", front=front, name="Notes"), "allow", front)
            self.assertEqual(self.decide("open_app", front=front, name="Terminal"), "ask", front)

    def test_the_launcher_asks(self):
        for keys in ("cmd,space", "alt,space", "ctrl,space", "cmd,alt,space"):
            self.assertEqual(self.decide("hotkey", keys=keys), "ask", keys)
        self.assertEqual(tv.confirm_question("hotkey", {"keys": "cmd,space"}, "Notes", None, "cmd+space opens a launcher"),
                         "Press cmd+space in Notes? That opens a launcher, where typing can open anything.")

    def test_return_asks_in_an_editor_with_a_terminal_inside(self):
        self.assertEqual(self.decide("type_text", front="Visual Studio Code", focus="field", text="ls",
                                     press_return=True), "ask")
        self.assertEqual(self.decide("press", front="Cursor", key="return"), "ask")
        self.assertEqual(self.decide("type_text", front="Visual Studio Code", focus="field", text="ls"), "allow")
        self.assertEqual(tv.confirm_question("press", {"key": "return"}, "Cursor", None, "Return can run a command here"),
                         "Press Return in Cursor? That can run a command.")


# --------------------------------------------------------------------------- 9. a blocked app that turns up mid-look

class LookTests(Gate):
    def test_a_blocked_app_that_comes_forward_during_a_look_is_not_shown(self):
        plain_see = self.backend.see

        def see(app=None):
            out = plain_see()
            self.backend.app = "1Password"                                # it came forward while the look was taken
            return out
        self.backend.see = see
        self.model.script = [call("see"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertIn("1Password is off limits", self.last_tool_results()[0])
        self.assertNotIn("New Note", json.dumps(self.model.requests[-1]["messages"][2:]))

    def test_nor_when_a_step_brings_it_forward(self):
        self.backend.SCREENS = dict(self.backend.SCREENS, **{"1Password": [("B1", "button", "Copy password")]})
        plain_act = self.backend.act

        def act(tool, args):
            out = plain_act(tool, args)
            self.backend.app = "1Password"                                # the click opened it
            return out
        self.backend.act = act
        self.model.script = [call("see"), call("click", on="B1", label="New Note"),
                             call("click", on="B1", label="Copy password"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn("1Password is off limits", results[1])
        self.assertIn("1Password is off limits", results[2])
        self.assertNotIn("Copy password", json.dumps(results))
        self.assertEqual(len(self.backend.calls), 1)

    def test_a_mail_that_names_this_app_stays_readable(self):
        self.backend.app, self.backend.window = "Mail", "Lurch"
        self.backend.SCREENS = {"Mail": [("R1", "row", "Lurch messages"), ("R2", "row", "Lurch command")]}
        self.model.script = [call("see"), say("ok")]
        self.engine.start("go", via="handy")
        self.wait_done()
        self.assertIn("R1  row  Lurch messages", self.last_tool_results()[0])


# --------------------------------------------------------------------------- 12 and 13. Stop, and an ending that can't hang

class StopAndEndTests(Gate):
    def test_stop_between_an_outside_agents_turns_holds_it_too(self):
        run = self.engine.mcp_session("codex")
        self.assertTrue(self.engine.mcp_end(run.id))
        self.assertFalse(self.engine.stop())                              # nothing is running, but you said stop
        with self.assertRaises(tv.Busy):
            self.engine.mcp_session("codex")
        self.assertEqual(self.engine.start("go on", via="handy"), {"resumed": True})
        self.assertEqual(self.engine.mcp_session("codex").state, "running")

    def test_stop_after_your_own_command_holds_nobody(self):
        self.model.script = [say("hello")]
        self.engine.start("hi", via="handy")
        self.wait_done()
        self.assertFalse(self.engine.stop())
        self.assertEqual(self.engine.mcp_session("codex").state, "running")

    def test_the_hold_is_set_before_the_run_reads_as_stopped(self):
        run = self.engine.mcp_session("codex")
        seen = []
        plain_finish = self.engine._finish

        def finish(r, outcome, card=None):
            seen.append(self.engine.mcp_held)
            return plain_finish(r, outcome, card)
        self.engine._finish = finish
        self.assertTrue(self.engine.stop())
        self.assertEqual(seen, ["stopped"])
        self.assertEqual(run.state, "stopped")

    def test_a_window_that_will_not_come_forward_cannot_hang_a_command(self):
        self.settings.update({"step_aside": True})
        self.backend.app, self.backend.behind = "Safari", "Notes"

        def broken(name):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "an odd byte from the screen tool")
        self.backend.activate = broken
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("All done.")]
        self.engine.start("send it")
        card = self.confirm()                                             # the card is up though its window isn't
        self.hub.answer(card["id"], "cancel")
        self.wait_done()
        self.assertEqual(self.cards()[-1]["text"], "All done.")
        self.model.script = [say("ok")]
        self.assertIn("run_id", self.engine.start("next", via="handy"))   # and the next command isn't refused as busy
        self.wait_done()


# --------------------------------------------------------------------------- 14. what a card, a notification and a list show

class ShownTextTests(Gate):
    def test_a_long_text_is_all_there_to_read_before_you_say_go(self):
        self.backend.app = "Messages"
        long = "See you at five. " * 11 + "And wire the money today."
        self.model.script = [call("see"), call("type_text", text=long, press_return=True), say("ok")]
        self.engine.start("go", via="handy")
        card = self.confirm()
        self.assertTrue(question(card).endswith(' ..." and press Return in Messages? That can send it.'))
        self.assertNotIn("wire the money", question(card))
        self.assertIn("And wire the money today.", card["more"])          # behind Show more, in full
        self.assertEqual(self.backend.notified, ["Waiting for your Go to type in Messages.\n"
                                                  'Safety setting: "Send a message or an email".'])      # never the text itself
        self.hub.answer(card["id"], "cancel")
        self.wait_done()

    def test_your_own_typed_words_stay_off_the_card_the_notification_and_the_saved_list(self):
        self.settings.update({"quick_commands": True})
        self.backend.app = "Safari"                                       # a page with a password field
        self.engine.start("type hunter2", via="handy")
        card = self.confirm()
        self.assertEqual(question(card), "Type 7 characters in Safari? This window has a password field.")
        self.assertIsNone(card["more"])
        self.assertNotIn("hunter2", json.dumps(self.backend.notified))
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.engine.start("save that as login", via="handy")
        self.wait_done()
        status, body, _ = self.http("GET", "/voice/saved")
        self.assertEqual(json.loads(body)["saved"][0]["said"], "type (7 characters)")
        self.assertNotIn("hunter2", body)
        self.assertNotIn("hunter2", json.dumps(self.hub.state()))

    def test_a_caller_cannot_pass_itself_off_as_an_outside_agent_or_a_terminal(self):
        for claimed in ("mcp", "terminal", "bench", "direct", "x" * 50):
            self.model.script = [say("ok")]
            status, _, _ = self.http("POST", "/voice/command", {"text": "hello", "via": claimed})
            self.assertEqual(status, 200)
            self.wait_done()
            self.assertEqual(self.run_lines()[-1]["via"], "api", claimed)


class AutoModeFlagTests(Base):

    def test_serve_can_start_with_auto_mode_off_and_app_hands_the_flag_on(self):
        import argparse
        from unittest import mock
        self.assertTrue(tv.Settings()["auto_mode"])                      # on until someone turns it off
        args = argparse.Namespace(port=0, dry_run=True, auto_mode="off")
        with mock.patch.object(tv, "serve", side_effect=OSError), mock.patch.object(tv, "_server_up", return_value=True):
            self.assertEqual(tv.cmd_serve(args), 0)
        self.assertFalse(tv.Settings()["auto_mode"])
        started = []
        with mock.patch.object(tv, "_server_up", side_effect=[False, True]), \
                mock.patch.object(tv.subprocess, "Popen", side_effect=lambda argv, **kw: started.append(argv)):
            tv.cmd_app(argparse.Namespace(port=51236, dry_run=False, no_open=True, auto_mode="off"))
        self.assertEqual(started[0][-2:], ["--auto-mode", "off"])
        self.assertNotIn("--dry-run", started[0])


class ToolSearchTests(unittest.TestCase):

    def test_the_search_for_helper_programs_looks_inside_the_handy_app(self):
        # Handy installs no command on PATH; its program is /Applications/Handy.app/Contents/MacOS/handy.
        self.assertIn("/Applications/Handy.app/Contents/MacOS", tv.tool_path().split(os.pathsep))

    def test_the_search_finds_peekaboo_in_the_users_local_bin_when_path_lacks_it(self):
        # A start by launchd has a bare PATH. Peekaboo's own install puts it in ~/.local/bin.
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        folder = Path(home) / ".local" / "bin"
        folder.mkdir(parents=True)
        tool = folder / "peekaboo-test-only"
        tool.write_text("#!/bin/sh\n")
        tool.chmod(0o755)
        saved = {k: os.environ.get(k) for k in ("HOME", "PATH")}

        def restore():
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.addCleanup(restore)
        os.environ["HOME"] = home
        os.environ["PATH"] = "/usr/bin:/bin"
        self.assertIn(str(folder), tv.tool_path().split(os.pathsep))
        self.assertEqual(tv.find_tool("peekaboo-test-only"), str(tool))


if __name__ == "__main__":
    unittest.main()
