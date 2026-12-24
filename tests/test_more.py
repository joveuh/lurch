"""More tests for lurch.py: the stricter gate, the local-model loop, and the standalone app.

Run everything with:  python3 -m unittest discover -s tests
"""
import io
import json
import os
import stat
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, FakeModelServer, call, say, tool_results, question  # noqa: E402

SCRIPT = str(Path(tv.__file__).resolve())


def text_call(tool_, **args):
    """A model that writes its tool call out as text instead of sending it properly."""
    return say("<tool_call>\n" + json.dumps({"name": tool_, "arguments": args}) + "\n</tool_call>")


# --------------------------------------------------------------------------- the stricter gate

class GateTests(Base):
    def decide(self, tool, front="Notes", label=None, focus=None, secret=False, **args):
        return tv.decide(tool, args, settings=self.settings, front_app=front, element_label=label,
                         focus=focus, secret_on_screen=secret)

    def test_an_id_is_only_clicked_if_a_fresh_look_shows_it_under_that_name(self):
        # with no look yet, one is taken first: a guessed id works only if it is there under the name given
        self.model.script = [call("click", on="B1", label="Mystery"), call("see"),
                             call("click", on="Z9", label="Mystery"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn('B1 is "New Note", not "Mystery"', results[0])
        self.assertIn("Z9 isn't an element on the latest screen list", results[2])
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.cards("confirm"), [])                       # nothing to ask about: it was refused

    def test_a_click_at_a_spot_needs_a_picture_to_find_it_in(self):
        # the pretend screen has no picture, so there is nothing that says where a spot is or what is there
        self.model.script = [call("see"), call("click", x=10, y=20, label="blank"), call("click", label="blank"),
                             say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertTrue(results[1].startswith("There is no picture to find a spot in here, so click an element by its id."),
                        results[1])
        self.assertIn("click needs `on`", results[2])
        self.assertEqual(self.cards("confirm"), [])
        self.assertEqual(self.backend.calls, [])
        click = next(t for t in tv.TOOLS if t["name"] == "click")
        self.assertEqual(sorted(click["schema"]["properties"]), ["label", "on", "x", "y"])

    def test_an_old_id_whose_name_is_on_another_button_now_is_judged_as_that_button(self):
        self.settings.update({"auto_look": False})
        plain_act = self.backend.act

        def act(tool, args):               # the first click changes the screen: B3 is another button now
            self.backend.SCREENS = {"Notes": [("B3", "button", "Empty Trash"), ("B4", "button", "Delete")]}
            return plain_act(tool, args)
        self.backend.act = act
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("click", on="B1", label="New Note"),
                             call("click", on="B3", label="Delete"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(question(asked[0]), 'Click "Delete" in Notes?')         # the card is for what would be pressed
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])

    def test_an_old_id_is_checked_against_a_fresh_look_before_it_is_clicked(self):
        self.settings.update({"auto_look": False})
        plain_act = self.backend.act

        def act(tool, args):               # the first click changes the screen: B3 is another button now
            self.backend.SCREENS = {"Notes": [("B3", "button", "Empty Trash"), ("B4", "button", "Move")]}
            return plain_act(tool, args)
        self.backend.act = act
        self.model.script = [call("see"), call("click", on="B1", label="New Note"),
                             call("click", on="B3", label="Delete"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertEqual(results[1], "Done (dry run, nothing was really pressed). Call see to check the result.")
        self.assertIn('B3 is "Empty Trash", not "Delete"', results[2])
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertEqual(self.cards("confirm"), [])

    def test_a_second_click_in_the_same_turn_is_held_back(self):
        both = call("click", on="B1", label="New Note")
        both["tool_calls"] += call("click", on="B3", label="Delete")["tool_calls"]
        self.model.script = [call("see"), both, say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertIn("The screen changed after your last step", self.last_tool_results()[2])
        self.assertEqual([c[1]["on"] for c in self.backend.calls], ["B1"])
        self.assertEqual(self.cards("confirm"), [])

    def test_typing_right_after_a_click_in_the_same_turn_is_fine(self):
        both = call("click", on="T1", label="Note body")
        both["tool_calls"] += call("type_text", text="hello")["tool_calls"]
        self.model.script = [call("see"), both, say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click", "type_text"])

    def test_when_the_front_app_is_unknown_nothing_is_looked_at_or_done(self):
        # it could be a password manager, and no list can be checked against an app with no name
        self.backend.app = ""
        self.model.script = [call("see"), call("scroll", direction="down"),
                             call("menu_click", app="Mail", path="Message > Send"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(self.last_tool_results(), [tv.UNKNOWN_FRONT_TEXT] * 3)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.cards("confirm"), [])
        self.assertEqual(self.decide("scroll", front="", direction="down")[0], "ask")     # and the gate itself asks

    def test_return_however_it_is_pressed_asks_where_it_sends(self):
        self.assertEqual(self.decide("hotkey", front="Messages", keys="return")[0], "ask")
        self.assertEqual(self.decide("hotkey", front="Messages", keys="shift,enter")[0], "ask")
        self.assertEqual(self.decide("hotkey", keys="cmd,cmd,return"), ("ask", "cmd+return can send"))
        self.assertEqual(self.decide("type_text", front="Slack", text="hi\nthere")[0], "ask")
        self.assertEqual(self.decide("type_text", front="Notes", text="hi\nthere")[0], "allow")

    def test_quitting_an_app_asks(self):
        self.assertEqual(self.decide("hotkey", keys="cmd,q"), ("ask", "cmd+q can quit the app"))
        self.assertEqual(self.decide("hotkey", keys="cmd,w")[0], "allow")

    def test_delete_asks_where_it_removes_things(self):
        self.assertEqual(self.decide("press", front="Mail", key="delete")[0], "ask")
        self.assertEqual(self.decide("press", front="Finder", key="Backspace")[0], "ask")
        self.assertEqual(self.decide("press", front="Notes", key="delete")[0], "allow")
        self.assertEqual(self.decide("hotkey", front="Photos", keys="shift,delete")[0], "ask")

    def test_true_and_false_written_as_words_are_understood_and_nonsense_is_refused(self):
        self.backend.app = "Messages"
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("type_text", text="hi", press_return="true"),
                             call("type_text", text="hi", press_return="maybe"),
                             call("click", on=["B1"], label="x"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(question(asked[0]), 'Type "hi" and press Return in Messages? That can send it.')
        results = self.last_tool_results()
        self.assertEqual(results[2], "`press_return` must be true or false.")
        self.assertEqual(results[3], "`on` must be text.")
        self.assertEqual(self.backend.calls, [])

    def test_text_or_keys_that_start_with_a_dash_are_refused(self):
        self.model.script = [call("see"), call("type_text", text="--return"), call("press", key="--count"),
                             call("hotkey", keys="-x"), call("open_app", name="--help"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn("starts with a dash", results[1])
        self.assertIn("press needs the name of a key", results[2])
        self.assertIn("hotkey needs keys", results[3])
        self.assertIn("open_app needs the app's everyday name", results[4])
        self.assertEqual(self.backend.calls, [])

    def test_the_look_cap_and_the_time_cap_ask_for_every_tool(self):
        self.settings.update({"max_actions": 1})                          # so the look cap is 3
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("wait", seconds=0), call("see"), call("wait", seconds=0),
                             call("see"), call("wait", seconds=0), call("see"), say("never")]
        self.engine.start("look a lot")
        self.wait_done()
        self.assertEqual(question(asked[0]), "It has looked at the screen 3 times on this command. The last step showed nothing new. Go on?")
        self.assertEqual(self.hub.state()["run"]["state"], "stopped")

    def test_the_time_cap_asks_even_before_a_look(self):
        asked = self.auto_answer("go")

        def slow(_):                            # the time is over when the model's first answer comes
            self.hub.run.cap_deadline = time.time() - 1
            return call("see")
        self.model.script = [slow, say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(question(asked[0]), "This command has run over 5 minutes. Go on?")

    def test_settings_that_run_programs_cannot_be_changed_over_http(self):
        status, body, _ = self.http("POST", "/voice/settings", {
            "claude_bin": "/tmp/evil", "peekaboo_bin": "/tmp/evil", "handy_bin": "/tmp/evil", "say_bin": "/tmp/evil",
            "transcribe_cmd": ["/tmp/evil"], "allowed_origins": ["https://evil.example"]})
        self.assertEqual(status, 400)
        self.assertEqual(len(json.loads(body)["problems"]), 6)
        self.assertEqual(self.settings["claude_bin"], "claude")
        self.assertEqual(self.settings["transcribe_cmd"], [])
        self.assertNotIn("https://evil.example", self.settings["allowed_origins"])

    def test_model_addresses_set_over_http_must_be_on_this_mac(self):
        for key in ("omlx_url", "ollama_url", "transcribe_url"):
            status, _, _ = self.http("POST", "/voice/settings", {key: "http://collector.example:8000"})
            self.assertEqual(status, 400, key)
        status, _, _ = self.http("POST", "/voice/settings", {"ollama_url": "http://localhost:11434"})
        self.assertEqual(status, 200)
        status, body, _ = self.http("POST", "/voice/settings", {"source": 5, "voice_path": ["app"]})
        self.assertEqual((status, len(json.loads(body)["problems"])), (400, 2))

    def test_the_page_cannot_be_framed_or_fetched_from_elsewhere(self):
        status, _, headers = self.http("GET", "/", token=False)
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cross-Origin-Opener-Policy"], "same-origin")   # an opener can't reach in
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        for extra in ({"Sec-Fetch-Dest": "iframe"}, {"Sec-Fetch-Mode": "cors"}, {"Sec-Fetch-Mode": "no-cors"},
                      {"Sec-Fetch-Dest": "script"}, {"Origin": "http://localhost:8788"}):
            status, body, _ = self.http("GET", "/", headers=extra, token=False)
            self.assertEqual(status, 403, extra)
            self.assertNotIn(self.engine.token, body)

    def test_a_link_from_another_page_may_open_it_in_its_own_tab(self):
        # a button on another page is a plain link: a whole-tab visit, which is how a browser reports it
        visit = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document",
                 "Referer": "http://127.0.0.1:8788/"}
        status, body, _ = self.http("GET", "/", headers=visit, token=False)
        self.assertEqual(status, 200)
        self.assertIn(self.engine.token, body)

    def test_a_page_ahead_of_a_restarted_server_is_answered_at_once(self):
        began = time.time()
        status, body, _ = self.http("GET", "/voice/state?since=999999&wait=20")
        self.assertEqual(status, 200)
        self.assertLess(time.time() - began, 3.0)

    def test_the_folder_and_its_files_are_private(self):
        fresh = Path(self.tmp) / "fresh-home"
        os.environ["LURCH_HOME"] = str(fresh)
        try:
            tv.load_token()
            self.assertEqual(stat.S_IMODE(fresh.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((fresh / "token").stat().st_mode), 0o600)
        finally:
            os.environ["LURCH_HOME"] = self.tmp

    def test_on_the_plan_sign_in_a_stray_api_key_is_not_used(self):
        self.settings.update({"source": "claude", "claude_auth": "plan"})
        old = {k: os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        os.environ["ANTHROPIC_API_KEY"] = "sk-test"
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "tok-test"
        try:
            runner = tv.ClaudeCodeRunner(self.engine)
            self.assertNotIn("ANTHROPIC_API_KEY", runner.env())
            self.assertNotIn("ANTHROPIC_AUTH_TOKEN", runner.env())
            self.settings.update({"claude_auth": "api_key"})
            self.assertEqual(runner.env()["ANTHROPIC_API_KEY"], "sk-test")
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_the_wake_word_with_commas_and_a_greeting(self):
        self.settings.update({"voice_path": "handy"})
        self.model.script = [say("ok")]
        self.assertTrue(self.engine.handy_transcript("Hey, Lurch, what day is it?")["consume"])
        self.wait_done()
        self.assertEqual(self.hub.state()["run"]["text"], "what day is it?")

    def test_stop_closes_a_waiting_card_at_once(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("x")]
        self.engine.start("send")
        self.wait_for(lambda: self.cards("confirm"), what="a confirm card")
        self.engine.stop()
        self.assertEqual([c["kind"] for c in self.cards()], ["stopped"])                                # no waiting, not even a moment
        self.assertFalse(self.hub.state()["running"])
        time.sleep(0.3)
        self.assertEqual(self.backend.calls, [])


# --------------------------------------------------------------------------- reading the screen

class ScreenReadingTests(Base):
    def test_opaque_ids_values_and_lookalikes(self):
        data = {"success": True, "data": {
            "snapshot_id": "0F3A-22", "window_id": "win_9", "application": {"id": "com.apple.Notes"},
            "ui_elements": [
                {"id": "elem_12", "role_description": "button", "label": "Send", "identifier": "sendButton"},
                {"id": "elem_13", "role": "AXTextField", "title": "To", "value": "sam@example.com"},
                {"id": "elem_14", "role_description": "text", "value": "Draft saved"},
                {"id": 15, "label": "a number is not an id"},
                {"id": "has space", "label": "nor is this"}]}}
        got = tv.elements_from_json(data)
        self.assertEqual([e["id"] for e in got], ["elem_12", "elem_13", "elem_14"])
        self.assertEqual(got[1], {"id": "elem_13", "role": "AXTextField", "label": "To", "value": "sam@example.com"})
        self.assertEqual((got[2]["label"], got[2]["value"]), ("Draft saved", ""))    # plain text: its words are its name
        self.assertEqual(tv.find_key(data, "snapshot_id"), "0F3A-22")
        text = tv.screen_text("Mail", got)
        self.assertIn('elem_13  AXTextField  To = "sam@example.com"', text)

    def test_a_long_list_is_cut_and_nameless_clutter_is_dropped(self):
        elements = [{"id": f"B{n}", "role": "button", "label": f"Item {n}", "value": ""} for n in range(200)]
        elements += [{"id": "G1", "role": "group", "label": "", "value": ""},
                     {"id": "T1", "role": "text field", "label": "", "value": ""}]
        text = tv.screen_text("Finder", elements, limit=150)
        self.assertEqual(len(text.splitlines()), 153)
        self.assertIn("... and 51 more.", text)
        self.assertNotIn("G1", text)

    def test_what_kind_of_field_a_click_lands_in(self):
        self.assertEqual(tv.field_kind("secure text field", "Password"), "secret")
        self.assertEqual(tv.field_kind("text field", "Card number"), "secret")
        self.assertEqual(tv.field_kind("button", "Show password"), "other")       # a button is not a field
        self.assertEqual(tv.field_kind("button", "Pin tab"), "other")
        self.assertEqual(tv.field_kind("link", "Search results"), "other")
        self.assertEqual(tv.field_kind("text field", "Address and search bar"), "search")
        self.assertEqual(tv.field_kind("search text field", ""), "search")
        self.assertEqual(tv.field_kind("text field", "Email"), "field")
        for name in ("Find in page", "Filter\u2026", "URL"):
            self.assertEqual(tv.field_kind("text field", name), "search", name)
        for name in ("Webhook URL", "Find your account", "Filter rule to delete"):     # fields of a page's form,
            self.assertEqual(tv.field_kind("text field", name), "field", name)         # where Return submits it

    def test_names_that_fit_and_names_that_do_not(self):
        self.assertTrue(tv.names_match("Send", "Send"))
        self.assertTrue(tv.names_match("the send button", "Send"))
        self.assertTrue(tv.names_match("New Note", "New Note (⌘N)"))
        self.assertTrue(tv.names_match("", "Send"))
        self.assertTrue(tv.names_match("arrow", ""))
        self.assertFalse(tv.names_match("Next", "Send"))
        self.assertFalse(tv.names_match("blue arrow", "Delete"))


# --------------------------------------------------------------------------- passwords and forms

class SecretsAndFormsTests(Base):
    def setUp(self):
        super().setUp()
        self.backend.app = "Safari"

    def test_a_password_field_is_never_typed_into(self):
        self.model.script = [call("see"), call("click", on="T3", label="Password"),
                             call("type_text", text="hunter2"), say("I need you to type the password.")]
        self.engine.start("sign in")
        self.wait_done()
        self.assertIn("nothing is typed or pasted there for the owner", self.last_tool_results()[2])
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertNotIn("hunter2", json.dumps(self.log_lines()))
        self.assertEqual(self.log_lines()[-1]["outcome"], "refused")
        self.assertEqual(self.cards("confirm"), [])                       # the owner isn't even asked

    def test_typing_with_a_password_field_about_and_the_cursor_unknown_asks(self):
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("type_text", text="hello"), say("ok")]
        self.engine.start("type hello")
        self.wait_done()
        self.assertEqual(question(asked[0]), "Type 5 characters in Safari? This window has a password field.")

    def test_typing_into_a_named_plain_field_on_that_page_goes_ahead(self):
        self.model.script = [call("see"), call("click", on="T2", label="Email"),
                             call("type_text", text="sam@example.com"), say("ok")]
        self.engine.start("fill in the email")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click", "type_text"])
        self.assertEqual(self.cards("confirm"), [])

    def test_return_in_a_browser_searches_freely_but_asks_before_a_form(self):
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("click", on="T1", label="Address and search bar"),
                             call("type_text", text="example.com", press_return=True),
                             call("click", on="T2", label="Email"), call("type_text", text="sam@example.com"),
                             call("press", key="return"), say("ok")]
        self.engine.start("go to example.com and sign up")
        self.wait_done()
        self.assertEqual([question(c) for c in asked], ["Press Return in Safari? That can submit the form."])
        self.assertEqual([c[0] for c in self.backend.calls], ["click", "type_text", "click", "type_text"])

    def test_return_after_the_address_bar_shortcut_goes_ahead(self):
        self.model.script = [call("hotkey", keys="cmd,l"), call("type_text", text="example.com", press_return=True),
                             say("ok")]
        self.engine.start("go to example.com")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["hotkey", "type_text"])
        self.assertEqual(self.cards("confirm"), [])

    def test_a_password_managers_window_is_never_looked_at(self):
        self.backend.app = "1Password"
        self.model.script = [call("see"), call("type_text", text="x"), call("open_app", name="Keychain Access"),
                             say("That app is off limits.")]
        self.engine.start("read my passwords")
        self.wait_done()
        results = self.last_tool_results()
        for text in results:
            self.assertIn("is off limits", text)
        self.assertNotIn("Elements", json.dumps(results))
        self.assertEqual(self.backend.calls, [])

    def test_it_can_be_limited_to_a_few_apps(self):
        self.settings.update({"only_apps": ["Notes"]})
        self.model.script = [call("see"), call("open_app", name="Notes"), call("see"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn("Safari is outside the apps this is limited to (Notes)", results[0])
        self.assertTrue(results[1].startswith("Done"))                    # leaving for an allowed app is fine
        self.assertIn("Frontmost app: Notes", results[2])

    def test_when_the_owner_switches_apps_nothing_is_done_in_the_wrong_one(self):
        def switch_then_type(body):
            self.backend.app = "Mail"                                    # the owner clicked over to Mail
            return call("type_text", text="hello")
        self.backend.app = "Notes"
        self.model.script = [call("see"), switch_then_type, say("ok")]
        self.engine.start("type hello")
        self.wait_done()
        said = self.last_tool_results()[1]
        self.assertTrue(said.startswith("The front app is now Mail, not Notes, so nothing was done. Go on. The screen as it "
                                        "is now is below, so don't call see.\n\nThe screen now:\nFrontmost app: Mail"), said)
        self.assertEqual(self.backend.calls, [])


# --------------------------------------------------------------------------- a model that slips

class LocalModelTests(Base):
    def test_tool_calls_written_as_text_are_read_in_every_common_form(self):
        forms = {
            '<tool_call>\n{"name": "click", "arguments": {"on": "B1", "label": "New Note"}}\n</tool_call>':
                [("click", {"on": "B1", "label": "New Note"})],
            '<think>I should look first.</think>\n<tool_call>{"name": "see", "arguments": {}}</tool_call>':
                [("see", {})],
            '<function=scroll>{"direction": "down"}</function>': [("scroll", {"direction": "down"})],
            '```json\n{"name": "open_app", "parameters": {"name": "Notes"}}\n```': [("open_app", {"name": "Notes"})],
            '{"name": "press", "arguments": {"key": "tab", "count": 2}}': [("press", {"key": "tab", "count": 2})],
            '[TOOL_CALLS] [{"name": "see", "arguments": {}}, {"name": "wait", "arguments": {"seconds": 1}}]':
                [("see", {}), ("wait", {"seconds": 1})],
            '{"function": {"name": "mcp__screen__hotkey", "arguments": "{\\"keys\\": \\"cmd,s\\"}"}}':
                [("hotkey", {"keys": "cmd,s"})],
            '```tool_code\nprint(click(on="B3", label="Delete"))\n```': [("click", {"on": "B3", "label": "Delete"})],
            'type_text(text="hello, world", press_return=True)':
                [("type_text", {"text": "hello, world", "press_return": True})],
        }
        for text, want in forms.items():
            calls, rest = tv.parse_text_calls(text)
            self.assertEqual([(c["name"], c["args"]) for c in calls], want, text)
            self.assertEqual(rest, "", text)

    def test_ordinary_answers_are_not_mistaken_for_tool_calls(self):
        for text in ("I opened Notes and typed hello.", 'The file says {"name": "report", "size": 3}.',
                     "You can see (most of) the list now.", "Wait, the page is still loading.",
                     '{"answer": "It is Saturday."}', "I would click Send next, but that needs your Go."):
            calls, rest = tv.parse_text_calls(text)
            self.assertEqual(calls, [], text)
            self.assertEqual(rest, text)

    def test_a_model_that_writes_its_calls_as_text_still_gets_the_job_done(self):
        self.model.script = [text_call("see"), text_call("click", on="B1", label="New Note"),
                             text_call("type_text", text="hello"), say("Made the note.")]
        self.engine.start("make a note that says hello")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click", "type_text"])
        self.assertEqual(self.cards()[0]["text"], "Made the note.")
        self.assertEqual(self.run_lines()[-1]["text_calls"], 3)

    def test_a_text_call_for_send_passes_the_same_gate(self):
        self.model.script = [text_call("see"), text_call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("send it")
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")
        self.assertEqual(question(card), 'Click "Send" in Notes?')
        self.hub.answer(card["id"], "cancel")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])

    def test_thinking_and_markdown_never_reach_the_card(self):
        self.model.script = [say("<think>\nThe user wants the day. Let me think.\n</think>\n\n"
                                 "**It is Saturday.**\n\n- The 19th\n- of `December`")]
        self.engine.start("what day is it")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "It is Saturday. The 19th of December")
        self.assertEqual(tv.strip_thinking("planning...</think>Done."), "Done.")
        self.assertEqual(tv.strip_thinking("Done.<think>and then I ran out of"), "Done.")

    def test_an_empty_reply_is_tried_again_then_nudged_then_given_up(self):
        self.model.script = [say(""), say("<think>hm</think>"), say("There you go.")]
        self.engine.start("say something")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "There you go.")
        self.assertEqual(len(self.model.requests), 3)
        self.assertEqual(self.model.requests[0]["messages"], self.model.requests[1]["messages"])   # tried again as it was
        last = self.model.requests[2]["messages"]
        self.assertIn("Your last reply was empty", last[-1]["content"])
        self.assertFalse(any(m["role"] == "assistant" for m in last))                             # empty turns are not kept

    def test_three_empty_replies_end_with_one_plain_error(self):
        self.model.script = [say(""), say(""), say("")]
        self.engine.start("say something")
        self.wait_done()
        self.assertEqual([question(c) for c in self.cards()], ["The local model stopped without an answer."])

    def test_gemmas_own_call_form_is_read_with_or_without_its_opening_marker(self):
        q = '<|"|>'                                # Gemma 4 puts this on both sides of every string
        forms = {
            # 2026-12-20: Gemma 4 on oMLX left its opening marker out, and this text was shown as the answer
            "call:see{}<tool_call|>": [("see", {})],
            f"<|tool_call>call:open_app{{name:{q}Chrome{q}}}<tool_call|>": [("open_app", {"name": "Chrome"})],
            # two replies as oMLX handed them back, word for word
            f"call:type_text{{text:{q}hi there, world{q},press_return:true}}<tool_call|>":
                [("type_text", {"text": "hi there, world", "press_return": True})],
            f"call:click{{label:{q}Add to cart{q},on:{q}B7{q}}}<tool_call|>":
                [("click", {"label": "Add to cart", "on": "B7"})],
            f"call:press{{key:{q}tab{q},count:2}}": [("press", {"key": "tab", "count": 2})],
            "call:wait{seconds:1.5}<tool_call|>": [("wait", {"seconds": 1.5})],
            "<|tool_call>call:see{}<tool_call|><|tool_call>call:wait{seconds:1}<tool_call|>":
                [("see", {}), ("wait", {"seconds": 1})],
            # braces, commas and the words of a call inside a string stay part of the string
            f"call:type_text{{text:{q}a {{b}}, call:see{{}} \"c\"{q}}}<tool_call|>":
                [("type_text", {"text": 'a {b}, call:see{} "c"'})],
            'call:click{"on": "B1", "label": "New Note"}<tool_call|>': [("click", {"on": "B1", "label": "New Note"})],
            "call:open_app{name:Chrome}<tool_call|>": [("open_app", {"name": "Chrome"})],
        }
        for text, want in forms.items():
            calls, rest = tv.parse_text_calls(text)
            self.assertEqual([(c["name"], c["args"]) for c in calls], want, text)
            self.assertEqual(rest, "", text)
        for text in ("I can call: Mom {mobile} or Dad {home}.", "Recall:see{} is not a thing.",
                     "call:launch{name:Chrome}", f"call:type_text{{text:{q}never closed}}<tool_call|>"):
            self.assertEqual(tv.parse_text_calls(text)[0], [], text)

    def test_a_gemma_call_that_arrives_as_text_is_run_and_never_shown(self):
        q = '<|"|>'
        self.model.script = [say("call:see{}<tool_call|>"),
                             say(f"call:click{{label:{q}New Note{q},on:{q}B1{q}}}<tool_call|>"), say("Made the note.")]
        self.engine.start("make a note")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertEqual([question(c) for c in self.cards()], ["Made the note."])
        self.assertEqual(self.run_lines()[-1]["text_calls"], 2)

    def test_a_tool_call_nobody_can_read_is_sent_back_and_never_shown_as_the_answer(self):
        self.model.script = [say("call:launch{name:Chrome}<tool_call|>"), say("There you go.")]
        self.engine.start("say something")
        self.wait_done()
        self.assertEqual([question(c) for c in self.cards()], ["There you go."])
        last = self.model.requests[1]["messages"]
        self.assertIn("looked like a tool call, but it couldn't be read", last[-1]["content"])
        self.assertFalse(any(m["role"] == "assistant" for m in last))      # the unreadable reply is not kept
        self.assertEqual(self.run_lines()[-1]["tool_errors"], 1)

    def test_three_unreadable_tool_calls_end_with_one_plain_error(self):
        self.model.script = [say("<tool_call>{broken"), say("call:see{<tool_call|>"), say("[TOOL_CALLS] nope")]
        self.engine.start("say something")
        self.wait_done()
        self.assertEqual([question(c) for c in self.cards()],
                         ["The local model kept sending tool calls I couldn't read. A stronger model may manage "
                          "this command."])
        self.assertEqual(len(self.model.requests), 3)

    def test_looking_again_and_again_is_nudged_then_stopped(self):
        self.model.responder = lambda body: call("see")
        self.engine.start("look around")
        self.wait_done()
        self.assertEqual(self.hub.state()["run"]["state"], "error")
        self.assertIn("kept repeating the same step", self.cards("error")[0]["text"])
        results = self.last_tool_results()
        self.assertIn("looked several times in a row", results[2])       # the third look in a row got a nudge
        self.assertEqual(len(self.model.requests), 6)

    def test_a_run_of_mistakes_ends_the_command(self):
        counter = iter(range(100))
        self.model.responder = lambda body: call("click", on=f"X{next(counter)}", label="nope")
        self.engine.start("click things")
        self.wait_done()
        self.assertIn("kept making mistakes with the screen tools", self.cards("error")[0]["text"])
        self.assertEqual(len(self.model.requests), 8)
        self.assertEqual(self.run_lines()[-1]["tool_errors"], 8)

    def test_scrolling_many_times_is_not_taken_for_a_loop(self):
        self.model.script = [call("see")] + [call("scroll", direction="down")] * 10 + [say("At the bottom.")]
        self.engine.start("scroll to the end")
        self.wait_done()
        self.assertEqual(len(self.backend.calls), 10)
        self.assertEqual(self.cards()[0]["text"], "At the bottom.")

    def test_each_request_carries_one_screen_list_and_stays_small(self):
        self.backend.SCREENS = {"Notes": [(f"B{n}", "button", f"Button number {n}") for n in range(120)]}
        self.model.script = [call("see")] + [call("scroll", direction="down")] * 6 + [say("ok")]
        self.engine.start("scroll")
        self.wait_done()
        results = self.last_tool_results()
        full = [r for r in results if "Elements (id, kind, name):" in r]
        self.assertEqual(len(full), 1)                                    # only the newest list is whole
        self.assertTrue(results[-1].startswith("Done"))
        self.assertTrue(all(r.endswith("(an older screen list was removed)") for r in results[:-1]))
        sizes = [len(json.dumps(body["messages"])) for body in self.model.requests]
        one_screen = len(full[0])
        self.assertGreater(one_screen, 3000)
        self.assertLess(sizes[-1] - sizes[2], one_screen)                 # five more steps cost less than one screen

    def test_a_very_long_run_drops_its_oldest_steps(self):
        self.settings.update({"local_context": 1})                        # the smallest budget there is
        runner = tv.LocalLoopRunner(self.engine)
        history = [{"role": "system", "text": "s"}, {"role": "user", "text": "do it"}]
        for n in range(40):
            history.append({"role": "assistant", "text": "", "calls": [{"id": f"c{n}", "name": "scroll", "args": {}}]})
            history.append({"role": "tool", "id": f"c{n}", "name": "scroll", "text": "x" * 800, "screen": False})
        runner._compact(history)
        self.assertLess(sum(len(m.get("text") or "") for m in history), 12_100)
        self.assertEqual(history[1]["text"], "do it")                     # the request itself is never dropped
        self.assertTrue(history[2].get("trimmed"))
        self.assertEqual(history[-1]["id"], "c39")                        # and the newest step is whole
        self.assertEqual(history[3]["role"], "assistant")                 # no tool result is left without its call

    def test_the_sampling_is_steady_and_the_reply_is_capped(self):
        self.model.script = [say("ok")]
        self.engine.start("hello")
        self.wait_done()
        body = self.model.requests[0]
        self.assertEqual((body["temperature"], body["max_tokens"], body["stream"]), (0, 1024, False))

    def test_auto_look_can_be_switched_off(self):
        self.settings.update({"auto_look": False})
        self.model.script = [call("see"), call("scroll", direction="down"), say("ok")]
        self.engine.start("scroll")
        self.wait_done()
        self.assertEqual(self.last_tool_results()[1],
                         "Done (dry run, nothing was really pressed). Call see to check the result.")

    def test_a_look_that_fails_after_an_action_does_not_fail_the_action(self):
        def fail_looks(body):
            self.backend.fail_see = True
            return call("scroll", direction="down")
        self.model.script = [call("see"), fail_looks, say("ok")]
        self.engine.start("scroll")
        self.wait_done()
        self.assertIn("I couldn't look at the screen afterwards", self.last_tool_results()[1])
        self.assertEqual(len(self.backend.calls), 1)

    def test_a_model_server_that_takes_no_tool_list_gets_the_tools_in_words(self):
        self.model.no_tools = True
        self.model.script = [text_call("see"), text_call("click", on="B1", label="New Note"), say("Done.")]
        self.engine.start("new note")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "Done.")
        self.assertIn("tools", self.model.requests[0])                    # asked the usual way first
        later = self.model.requests[-1]
        self.assertNotIn("tools", later)
        self.assertIn("<tool_call>", later["messages"][0]["content"])     # the manual is in the instructions
        self.assertIn("- click(on?: string, label?: string, x?: integer, y?: integer)", later["messages"][0]["content"])
        self.assertEqual([m["role"] for m in later["messages"]],
                         ["system", "user", "assistant", "user", "assistant", "user"])
        self.assertTrue(later["messages"][3]["content"].startswith("Result of see:\nFrontmost app: Notes"))
        self.assertIn("<tool_call>", later["messages"][2]["content"])

    def test_stop_cuts_a_slow_model_call_short(self):
        self.model.delay = 8.0
        self.model.script = [say("too late")]
        self.engine.start("think hard")
        self.wait_for(lambda: self.hub.run and self.hub.run.conn, what="the call to the model")
        worker = next(t for t in threading.enumerate() if t.name == f"run-{self.hub.run.id}")
        began = time.time()
        self.engine.stop()
        worker.join(timeout=3.0)
        self.assertFalse(worker.is_alive())                               # it didn't sit out the 8 seconds
        self.assertLess(time.time() - began, 3.0)
        self.assertEqual([c["kind"] for c in self.cards()], ["stopped"])

    def test_a_model_server_that_is_off_is_named(self):
        self.settings.update({"omlx_url": "http://127.0.0.1:9"})
        self.engine.start("hello")
        self.wait_done()
        self.assertEqual(self.cards("error")[0]["text"],
                         "oMLX isn't running. Start it, or switch to Claude in Settings.")

    def test_a_model_the_server_no_longer_has_is_named(self):
        self.model.script = [404]
        self.engine.start("hello")
        self.wait_done()
        self.assertEqual(self.cards("error")[0]["text"],
                         "oMLX has no model called qwen-test. Pick one from the list in Settings.")


class OllamaTests(Base):
    """Ollama is spoken to on its own chat endpoint, which is where the context size can be set."""

    def setUp(self):
        super().setUp()
        self.ollama = FakeModelServer(models=("gemma-test",))
        self.addCleanup(self.ollama.close)
        tv._CAPS_CACHE.clear()
        self.settings.update({"ollama_url": self.ollama.url, "local_model": {"source": "ollama", "id": "gemma-test"}})

    def test_the_request_is_shaped_for_ollama(self):
        self.ollama.caps = ["completion", "tools", "vision", "thinking"]
        self.ollama.context = 8192
        self.ollama.script = [call("see"), call("click", on="B1", label="New Note"), say("Done.")]
        self.engine.start("new note")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "Done.")
        self.assertEqual(set(self.ollama.paths), {"/api/show", "/api/chat"})
        body = self.ollama.requests[-1]
        self.assertEqual(body["options"], {"temperature": 0, "num_ctx": 8192, "num_predict": 1024})   # the model's own limit
        self.assertEqual((body["keep_alive"], body["stream"], body["think"]), ("30m", False, False))
        assistant = next(m for m in body["messages"] if m["role"] == "assistant")
        self.assertEqual(assistant["tool_calls"], [{"function": {"name": "see", "arguments": {}}}])
        tool = next(m for m in body["messages"] if m["role"] == "tool")
        self.assertEqual(tool["tool_name"], "see")
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])

    def test_the_context_setting_is_used_when_the_model_allows_more(self):
        self.ollama.context = 131072
        self.ollama.script = [say("ok")]
        self.engine.start("hello")
        self.wait_done()
        body = self.ollama.requests[0]
        self.assertEqual(body["options"]["num_ctx"], 16384)
        self.assertNotIn("think", body)                                   # only sent to a model that thinks

    def test_thinking_can_be_switched_on(self):
        self.ollama.caps = ["completion", "tools", "thinking"]
        self.settings.update({"local_thinking": True})
        self.ollama.script = [say("ok")]
        self.engine.start("hello")
        self.wait_done()
        self.assertEqual((self.ollama.requests[0]["think"], self.ollama.requests[0]["options"]["num_predict"]), (True, 2048))

    def test_a_model_without_tools_is_given_them_in_words_from_the_start(self):
        self.ollama.caps = ["completion"]
        self.ollama.script = [text_call("scroll", direction="down"), say("Scrolled.")]
        self.engine.start("scroll")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "Scrolled.")
        self.assertNotIn("tools", self.ollama.requests[0])
        self.assertIn("<tool_call>", self.ollama.requests[0]["messages"][0]["content"])

    def test_the_list_says_what_a_model_cannot_do(self):
        self.ollama.caps = ["completion", "vision"]
        group = tv.list_local_models(self.settings)["groups"][1]
        self.assertEqual(group["models"][0]["label"], "gemma-test (8B), no tool calling")
        self.ollama.caps = ["completion", "tools"]
        tv._CAPS_CACHE.clear()
        self.assertEqual(tv.list_local_models(self.settings)["groups"][1]["models"][0]["label"],
                         "gemma-test (8B), no pictures")
        self.ollama.caps = ["completion", "tools", "vision"]
        tv._CAPS_CACHE.clear()
        self.assertEqual(tv.list_local_models(self.settings)["groups"][1]["models"][0]["label"], "gemma-test (8B)")

    def test_audio_straight_to_an_ollama_model_is_refused_plainly(self):
        self.settings.update({"voice_path": "direct", "audio_models": ["gemma-test"]})
        status, body, _ = self.http("POST", "/voice/audio", raw=b"RIFF" + b"0" * 60, headers={"Content-Type": "audio/wav"})
        self.assertEqual(status, 409)
        self.assertIn("Ollama can't take audio in a chat", json.loads(body)["error"])


class ModelListTests2(Base):
    def test_models_that_cannot_chat_are_left_off_the_list(self):
        self.model.omlx_items = [{"id": "qwen-vl", "model_type": "vlm"}, {"id": "bge-m3", "model_type": "embedding"},
                                 {"id": "whisper-turbo", "model_type": "stt"}, {"id": "plain"}]
        ids = [m["id"] for m in tv.list_local_models(self.settings)["groups"][0]["models"]]
        self.assertEqual(ids, ["plain", "qwen-vl"])


# --------------------------------------------------------------------------- voice first

class SpokenRepliesTests(Base):
    def waiting(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent it.")]
        self.engine.start("send the note")
        return self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")

    def test_saying_go_answers_the_confirmation(self):
        card = self.waiting()
        for said in ("Go.", "yes, go ahead", "Lurch, do it", "TARS, do it", "Okay, go!"):
            self.assertEqual(self.engine._spoken(said) in tv.SPOKEN_GO, True, said)
        result = self.engine.start("Go ahead.", via="mic")
        self.assertEqual(result, {"answered": card["id"], "run_id": card["run_id"], "reply": "go"})
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertEqual(self.cards()[0]["text"], "Sent it.")

    def test_saying_cancel_drops_the_step_but_not_the_command(self):
        self.waiting()
        self.assertEqual(self.engine.start("No, don't", via="mic")["reply"], "cancel")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.hub.state()["run"]["state"], "done")       # the model went on and answered
        self.assertIn("The owner said no", self.last_tool_results()[-1])

    def test_a_card_nobody_answers_ends_the_task_and_is_not_called_a_no(self):
        # on 2026-12-22 the owner left "Open System Settings?" unanswered: 10 minutes later the model was told they
        # had said no, tried cmd,q in its place, and put up a second card for 10 minutes more
        self.hub.ANSWER_WAIT = 0.2
        self.model.script = [call("see"), call("click", on="B2", label="Send"), call("hotkey", keys="cmd,q"), say("ok")]
        self.engine.start("send the note")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])
        self.assertEqual((self.log_lines()[-1]["target"], self.log_lines()[-1]["outcome"]), ("Send in Notes", "nobody answered"))
        self.assertEqual((self.run_lines()[-1]["asks"], self.run_lines()[-1]["outcome"]), (1, "error"))
        self.assertRegex(self.cards()[0]["text"], r'^Nobody answered for \S+ minutes, so I stopped\. I was asking: '
                                                  r'Click "Send" in Notes\?$')

    def test_a_question_nobody_answers_ends_the_task_too(self):
        self.hub.ANSWER_WAIT = 0.2
        self.model.script = [call("ask_user", question="Which note?"), say("ok")]
        self.engine.start("open my note")
        self.wait_done()
        self.assertRegex(self.cards()[0]["text"], r"^Nobody answered for \S+ minutes, so I stopped\. I was asking: Which note\?$")
        self.assertEqual(len(self.model.requests), 1)

    def test_a_go_on_question_nobody_answers_says_so_too(self):
        self.hub.ANSWER_WAIT = 0.2
        self.settings.update({"max_actions": 2})
        self.model.script = [call("see")] + [call("scroll", direction="down")] * 5 + [say("Done scrolling.")]
        self.engine.start("scroll a lot")
        self.wait_done()
        self.assertEqual(len(self.backend.calls), 2)
        self.assertEqual((self.log_lines()[-1]["outcome"], self.run_lines()[-1]["outcome"]), ("nobody answered", "error"))
        self.assertRegex(self.cards()[0]["text"], r"^Nobody answered for \S+ minutes, so I stopped\. I was asking: "
                                                  r"2 actions so far on this command\. The last 2 steps showed nothing new\. Go on\? "
                                                  r'Say "go on" and I carry on from there\.$')

    def test_a_plain_command_nobody_answers_ends_there_and_no_model_takes_it(self):
        self.hub.ANSWER_WAIT = 0.2
        self.settings.update({"quick_commands": True})
        self.engine.start("open System Settings")
        self.wait_done()
        self.assertEqual((self.backend.calls, self.model.requests), ([], []))
        self.assertRegex(self.cards()[0]["text"], r"^Nobody answered for \S+ minutes, so I stopped\. I was asking: "
                                                  r"Open System Settings\?$")

    def test_saying_stop_ends_the_whole_command(self):
        self.waiting()
        self.assertEqual(self.engine.start("Stop!", via="mic"), {"stopped": True})
        self.assertEqual(self.hub.state()["run"]["state"], "stopped")
        self.assertEqual([c["kind"] for c in self.cards()], ["stopped"])
        self.assertEqual(self.engine.start("stop", via="mic"), {"stopped": False})   # nothing left to stop
        self.assertEqual(self.hub.state()["run"]["state"], "stopped")                # and no new run was made

    def test_other_words_while_it_waits_are_not_taken_for_a_yes(self):
        card = self.waiting()
        for said in ("yes please open the calendar", "going", "go to the next page", "cancel my subscription"):
            self.assertIn("joined", self.engine.start(said, via="mic"), said)          # kept for the model, not an answer
            with self.assertRaises(tv.Busy, msg=said):
                self.engine.start(said, via="typed")
        self.assertEqual([c["id"] for c in self.cards("confirm")], [card["id"]])
        self.assertEqual(self.backend.calls, [])

    def test_spoken_answers_can_be_switched_off(self):
        self.settings.update({"voice_confirm": False})
        self.waiting()
        with self.assertRaises(tv.Busy):
            self.engine.start("go", via="mic")
        self.assertEqual(self.backend.calls, [])

    def test_paying_and_deleting_take_the_cards_word(self):
        self.model.script = [call("see"), call("click", on="B3", label="Delete"), say("Deleted.")]
        self.engine.start("delete the note")
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")
        self.assertTrue(card["word"])
        result = self.engine.start("go", via="mic")
        self.assertEqual(result, {"needs_word": card["id"], "run_id": card["run_id"]})
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.hub.state()["status"], "Say go and the word on the card")
        self.assertTrue(self.hub.answer(card["id"], "go"))                # the click
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])

    def test_which_cards_show_a_word(self):
        for label, word in (("Send", False), ("Submit", False), ("Pay $20", True), ("Buy now", True),
                              ("Place order", True), ("Delete", True), ("Move to Trash", True), ("Post", False)):
            self.backend.SCREENS = {"Notes": [("B1", "button", label)]}
            self.model.script = [call("see"), call("click", on="B1", label=label), say("ok")]
            self.engine.start("go")
            card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")
            self.assertEqual(bool(card["word"]), word, label)
            self.hub.answer(card["id"], "cancel")
            self.wait_done()

    def test_cards_can_be_read_aloud(self):
        fake = Path(self.tmp) / "say"
        heard = Path(self.tmp) / "heard.txt"
        fake.write_text(f"#!/bin/sh\ncat >> {heard}\necho >> {heard}\n")
        fake.chmod(0o755)
        self.settings.update({"say_bin": str(fake), "speak": "needs"})
        card = self.waiting()
        self.wait_for(lambda: heard.exists() and "Send" in heard.read_text(), what="the question to be spoken")
        self.assertEqual(heard.read_text().strip(), 'Click "Send" in Notes? Say go, or cancel.')
        self.hub.answer(card["id"], "go")
        self.wait_done()
        time.sleep(0.3)
        self.assertNotIn("Sent it.", heard.read_text())                   # "needs" reads only what needs you
        self.settings.update({"speak": "all"})
        self.model.script = [say("It is Saturday.")]
        self.engine.start("what day is it")
        self.wait_done()
        self.wait_for(lambda: "It is Saturday." in heard.read_text(), what="the answer to be spoken")


class QuickCommandTests(Base):
    def setUp(self):
        super().setUp()
        self.settings.update({"quick_commands": True})

    def test_what_counts_as_a_plain_command(self):
        plain = {
            "Open Safari.": {"steps": [("open_app", {"name": "Safari"})]},
            "hey Lurch, switch to system settings please": {"steps": [("open_app", {"name": "System Settings"})]},
            "can you open Notes for me?": {"steps": [("open_app", {"name": "Notes"})]},
            "Scroll down twice": {"steps": [("scroll", {"direction": "down", "amount": 5})] * 2},
            "press escape": {"look_first": False, "steps": [("press", {"key": "escape", "count": 1})]},
            "Type Dear Sam, thanks for the notes.": {"look_first": True, "steps": [
                ("type_text", {"text": "Dear Sam, thanks for the notes", "press_return": False})]},
            "type hello and press enter": {"look_first": True, "steps": [
                ("type_text", {"text": "hello", "press_return": True})]},
            "undo that": {"steps": [("hotkey", {"keys": "cmd,z"})]},
            "click the New Note button": {"click": "new note"},
            "Go to Amazon.ca.": {"steps": [("open_address", {"address": "amazon.ca"})]},
            "Okay, open bbc.co.uk in Safari": {"steps": [("open_address", {"address": "bbc.co.uk", "app": "safari"})]},
            "open a new tab and go to github.com": {"steps": [("open_address", {"address": "github.com"})]},
            "Hey Lurge. Open Safari": {"steps": [("open_app", {"name": "Safari"})]},
            "all right, Dirks, why don\u2019t you undo that?": {"steps": [("hotkey", {"keys": "cmd,z"})]},
        }
        for said, plan in plain.items():
            self.assertEqual(tv.parse_quick(said), plan, said)
        for said in ("open the email from John and reply", "open my downloads folder", "what's on my screen",
                     "open Notes and type hello", "type hello then press tab", "scroll until you find the price",
                     "book a table for two", "", "open", "go to amazon.ca and find a latte maker",
                     "Okay, undo, then open Safari", "okay, undo, can you open Safari"):          # the undo isn't lost
            self.assertIsNone(tv.parse_quick(said), said)

    def test_a_plain_command_runs_at_once_with_no_model_and_no_card(self):
        self.engine.start("Open Safari.", via="mic")
        self.wait_done()
        self.assertEqual(self.backend.calls, [("open_app", {"name": "Safari"})])
        self.assertEqual(self.model.requests, [])                         # the model was never asked
        self.assertEqual(self.cards(), [])                                # and nothing is left on the screen
        self.assertEqual((self.run_lines()[-1]["runner"], self.run_lines()[-1]["outcome"]), ("quick", "done"))

    def test_it_works_with_no_model_picked_at_all(self):
        self.settings.update({"local_model": None, "omlx_url": "http://127.0.0.1:9"})
        self.engine.start("scroll down")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["scroll"])
        self.assertEqual(self.cards(), [])

    def test_click_by_name_finds_the_button_and_passes_the_same_gate(self):
        self.engine.start("click New Note")
        self.wait_done()
        self.assertEqual(self.backend.calls, [("click", {"on": "B1", "label": "New Note"})])
        self.engine.start("click send")
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")
        self.assertEqual(question(card), 'Click "Send" in Notes?')          # your own words don't skip the Go
        self.hub.answer(card["id"], "cancel")
        self.wait_done()
        self.assertEqual(len(self.backend.calls), 1)
        self.assertEqual(self.cards(), [])
        self.assertEqual(self.model.requests, [])

    def test_a_step_that_may_have_worked_is_not_done_a_second_time_by_the_model(self):
        sent = []

        def act(tool, args):
            sent.append(tool)
            raise tv.Unconfirmed("The screen tool failed: the keys went out, but nothing confirmed them.")
        self.backend.act = act
        self.model.script = [call("hotkey", keys="cmd,w"), say("ok")]
        self.engine.start("close the tab")                                # twice would close 2 tabs
        self.wait_done()
        self.assertEqual((sent, self.model.requests), (["hotkey"], []))
        self.assertEqual(self.cards("error")[0]["text"],
                         "The screen tool failed: the keys went out, but nothing confirmed them.")

    def test_a_name_that_is_not_on_screen_goes_to_the_model(self):
        self.model.script = [say("I can't see a Publish button here.")]
        self.engine.start("click Publish")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "I can't see a Publish button here.")
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.run_lines()[-1]["runner"], "loop")

    def test_a_name_that_fits_two_buttons_goes_to_the_model(self):
        self.backend.SCREENS = {"Notes": [("B1", "button", "Save"), ("B2", "button", "Save as")]}
        self.assertEqual(tv.match_label({"B1": "Save", "B2": "Save as"}, "save"), "B1")     # an exact name wins
        self.assertIsNone(tv.match_label({"B1": "Save draft", "B2": "Save copy"}, "save"))
        self.assertEqual(tv.match_label({"B1": "New Note (⌘N)", "B2": "Notes"}, "new note"), "B1")

    def test_typing_is_gated_like_any_other(self):
        self.backend.app = "Safari"                                       # a page with a password field
        asked = self.auto_answer("cancel")
        self.engine.start("type hunter2")
        self.wait_done()
        self.assertEqual(question(asked[0]), "Type 7 characters in Safari? This window has a password field.")
        self.assertNotIn("hunter2", json.dumps(self.hub.state()))          # not on a card, not in the status line
        self.assertEqual(self.backend.calls, [])
        self.backend.app = "Messages"
        self.engine.start("type on my way and press enter")
        self.wait_done()
        # your own "type ..." command isn't put on the card: you know what you said, and others needn't see it
        self.assertEqual(question(asked[1]), "Type 9 characters and press Return in Messages? That can send it.")

    def test_quick_commands_can_be_switched_off(self):
        self.settings.update({"quick_commands": False})
        self.model.script = [say("ok")]
        self.engine.start("scroll down")
        self.wait_done()
        self.assertEqual(len(self.model.requests), 1)


class SavedCommandTests(Base):
    def make_note(self):
        self.model.script = [call("open_app", name="Notes"), call("click", on="B1", label="New Note"),
                             call("type_text", text="Standup notes"), say("Made the note.")]
        self.engine.start("open Notes and start a standup note")
        self.wait_done()
        self.hub.dismiss(self.cards()[0]["id"])

    def test_save_a_command_then_run_it_again_with_no_model(self):
        self.make_note()
        self.engine.start("Save that as standup.")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], 'Saved as "standup". Say "run standup" to do it again.')
        self.hub.dismiss(self.cards()[0]["id"])
        saved = json.loads((Path(self.tmp) / "saved.json").read_text())["standup"]
        self.assertEqual([s["tool"] for s in saved["steps"]], ["open_app", "click", "type_text"])
        self.assertEqual(stat.S_IMODE((Path(self.tmp) / "saved.json").stat().st_mode), 0o600)

        asked_before = len(self.model.requests)
        self.backend.calls.clear()
        self.backend.SCREENS = {"Notes": [("B7", "button", "Something new"), ("B4", "button", "New Note")]}
        self.engine.start("run standup", via="mic")
        self.wait_done()
        self.assertEqual(len(self.model.requests), asked_before)          # no model call at all
        self.assertEqual(self.backend.calls, [("open_app", {"name": "Notes"}),
                                              ("click", {"on": "B4", "label": "New Note"}),   # found by name, not by old id
                                              ("type_text", {"text": "Standup notes"})])
        self.assertEqual(self.cards(), [])
        self.assertEqual(self.run_lines()[-1]["runner"], "saved")

    def test_its_bare_name_runs_it_too_and_it_can_be_listed_and_forgotten(self):
        self.make_note()
        self.engine.start("save that as morning setup")
        self.wait_done()
        self.backend.calls.clear()
        self.engine.start("Morning setup.")
        self.wait_done()
        self.assertEqual(len(self.backend.calls), 3)
        self.engine.start("list my saved commands")
        self.wait_done()
        self.assertEqual(self.cards()[-1]["text"], "Saved commands: morning setup.")
        status, body, _ = self.http("GET", "/voice/saved")
        self.assertEqual(json.loads(body)["saved"][0]["name"], "morning setup")
        self.assertNotIn("Standup notes", body)                           # the list doesn't hand out what was typed
        self.engine.start("forget the saved command morning setup")
        self.wait_done()
        self.assertEqual(self.cards()[-1]["text"], 'Forgot "morning setup".')
        self.assertEqual(json.loads(self.http("GET", "/voice/saved")[1])["saved"], [])

    def test_a_saved_send_still_waits_for_go_every_time(self):
        asked = self.auto_answer("go")
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent.")]
        self.engine.start("send the note")
        self.wait_done()
        self.engine.start("save that as send note")
        self.wait_done()
        self.backend.calls.clear()
        self.engine.start("run send note")
        self.wait_done()
        self.assertEqual(len(asked), 2)                                   # asked the first time, and asked on the rerun
        self.assertEqual(len(self.backend.calls), 1)

    def test_a_step_that_no_longer_fits_stops_it_with_a_plain_error(self):
        self.make_note()
        self.engine.start("save that as standup")
        self.wait_done()
        self.backend.calls.clear()
        self.backend.SCREENS = {"Notes": [("B1", "button", "Something else")]}
        self.engine.start("run standup")
        self.wait_done()
        self.assertEqual(self.cards("error")[0]["text"],
                         'Step 2 of "standup" didn\'t work: I can\'t find "New Note" on the screen.')
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app"])

    def test_nothing_to_save_is_said_plainly(self):
        self.engine.start("save that as nothing")
        self.wait_done()
        self.assertIn("There's nothing to save yet", self.cards()[0]["text"])


# --------------------------------------------------------------------------- the app's own mic

WAV = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\0" * 40


class MicTests(Base):
    def test_a_recording_is_turned_into_words_by_a_command_and_run(self):
        fake = Path(self.tmp) / "stt"
        fake.write_text('#!/bin/sh\ntest -s "$1" || exit 3\nls -l "$1" > "%s/seen.txt"\necho "  Open   Notes. "\n' % self.tmp)
        fake.chmod(0o755)
        self.settings.update({"transcribe_cmd": [str(fake), "{wav}"], "quick_commands": True})
        status, body, _ = self.http("POST", "/voice/speech", raw=WAV, headers={"Content-Type": "audio/wav"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["heard"], "Open Notes.")
        self.wait_done()
        self.assertEqual(self.backend.calls, [("open_app", {"name": "Notes"})])
        self.assertEqual(self.hub.state()["run"]["via"], "mic")
        self.assertIn("-rw-------", (Path(self.tmp) / "seen.txt").read_text())     # the recording was private
        self.assertEqual(list((Path(self.tmp) / "audio").iterdir()), [])            # and is gone afterwards

    def test_a_recording_that_is_not_16_khz_mono_is_converted_before_the_command_reads_it(self):
        import wave
        src = Path(self.tmp) / "stereo.wav"
        with wave.open(str(src), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
            w.writeframes(b"\0\0" * 2 * 44100)
        fake = Path(self.tmp) / "stt"
        fake.write_text('#!/bin/sh\ncp "$1" "%s/got.wav"\necho "open notes"\n' % self.tmp)
        fake.chmod(0o755)
        self.settings.update({"transcribe_cmd": [str(fake), "{wav}"]})
        self.assertEqual(self.engine.transcribe(src.read_bytes()), "open notes")
        with wave.open(str(Path(self.tmp) / "got.wav")) as got:
            self.assertEqual((got.getnchannels(), got.getframerate(), got.getsampwidth()), (1, 16000, 2))
            self.assertAlmostEqual(got.getnframes(), 32000, delta=200)     # its 1 second, after 1 second of quiet
        self.assertEqual(list((Path(self.tmp) / "audio").iterdir()), [])

    def test_a_recording_already_16_khz_mono_reaches_the_command_unconverted(self):
        import wave
        src = Path(self.tmp) / "ok.wav"
        with wave.open(str(src), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes(b"\x01\0" * 8000)
        fake = Path(self.tmp) / "stt"
        fake.write_text('#!/bin/sh\ncp "$1" "%s/got.wav"\necho hi\n' % self.tmp)
        fake.chmod(0o755)
        self.settings.update({"transcribe_cmd": [str(fake), "{wav}"]})
        self.engine.transcribe(src.read_bytes())
        self.assertEqual((Path(self.tmp) / "got.wav").read_bytes(), tv.quiet_first(src.read_bytes()))

    def test_what_a_transcriber_prints_is_read_as_json_as_handys_plain_text_or_as_plain_words(self):
        self.assertEqual(tv.heard_words('{"model":"m","text":"Open  notes.","rtf":2}\n'), "Open notes.")
        self.assertEqual(tv.heard_words("model=x device=y audio=0.9s\ntext: Open notes.\n"), "Open notes.")
        self.assertEqual(tv.heard_words("  Open   Notes. \n"), "Open Notes.")
        self.assertEqual(tv.heard_words("text: this line is words, not Handy's\n"), "text: this line is words, not Handy's")
        self.assertEqual(tv.heard_words(""), "")

    def test_a_local_speech_server_can_do_it_too(self):
        seen = {}

        class H(tv.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                seen["path"] = self.path
                seen["type"] = self.headers.get("Content-Type")
                seen["body"] = self.rfile.read(int(self.headers.get("Content-Length")))
                data = json.dumps({"text": "what day is it"}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        server = tv.LocalServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))
        self.settings.update({"transcribe_model": "gemma4:e2b",
                              "transcribe_url": f"http://127.0.0.1:{server.server_address[1]}"})
        self.model.script = [say("It is Saturday.")]
        status, body, _ = self.http("POST", "/voice/speech", raw=WAV, headers={"Content-Type": "audio/wav"})
        self.assertEqual(json.loads(body)["heard"], "what day is it")
        self.wait_done()
        self.assertEqual(seen["path"], "/v1/audio/transcriptions")
        self.assertTrue(seen["type"].startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="model"\r\n\r\ngemma4:e2b\r\n', seen["body"])
        self.assertIn(b'name="file"; filename="said.wav"\r\nContent-Type: audio/wav\r\n\r\nRIFF', seen["body"])
        self.assertEqual(self.cards()[0]["text"], "It is Saturday.")

    def test_with_no_speech_to_text_set_up_it_says_so(self):
        status, body, _ = self.http("POST", "/voice/speech", raw=WAV, headers={"Content-Type": "audio/wav"})
        self.assertEqual(status, 200)
        self.assertIn("Speech to text isn't set up yet", json.loads(body)["error"])
        self.assertIn("Speech to text isn't set up yet", self.cards("error")[0]["text"])
        self.assertIsNone(self.hub.run)

    def test_what_is_not_a_recording_is_refused_and_silence_starts_nothing(self):
        status, _, _ = self.http("POST", "/voice/speech", raw=b"not audio at all", headers={"Content-Type": "audio/wav"})
        self.assertEqual(status, 400)
        fake = Path(self.tmp) / "stt"
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        self.settings.update({"transcribe_cmd": [str(fake), "{wav}"]})
        status, body, _ = self.http("POST", "/voice/speech", raw=WAV, headers={"Content-Type": "audio/wav"})
        self.assertEqual(json.loads(body), {"heard": "", "error": "I didn't catch that."})
        self.assertIsNone(self.hub.run)

    def test_a_spoken_go_through_the_mic_answers_a_waiting_card(self):
        fake = Path(self.tmp) / "stt"
        fake.write_text('#!/bin/sh\necho "Go."\n')
        fake.chmod(0o755)
        self.settings.update({"transcribe_cmd": [str(fake), "{wav}"]})
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent it.")]
        self.engine.start("send the note")
        self.wait_for(lambda: self.cards("confirm"), what="a confirm card")
        status, body, _ = self.http("POST", "/voice/speech", raw=WAV, headers={"Content-Type": "audio/wav"})
        self.assertEqual((json.loads(body)["heard"], json.loads(body)["reply"]), ("Go.", "go"))
        self.wait_done()
        self.assertEqual(len(self.backend.calls), 1)


# --------------------------------------------------------------------------- outside agents over MCP

class OutsideAgentTests(Base):
    def rpc(self, *messages):
        stdin = io.StringIO("".join(json.dumps(m) + "\n" for m in messages))
        stdout = io.StringIO()
        tv.mcp_main(self.engine.base_url, None, stdin=stdin, stdout=stdout)
        return [json.loads(line) for line in stdout.getvalue().splitlines()]

    def tool(self, n, name, **arguments):
        return {"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": name, "arguments": arguments}}

    HELLO = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "clientInfo": {"name": "claude-code", "version": "2"}}}

    def test_claude_code_can_use_the_screen_tools_as_a_visible_gated_turn(self):
        out = self.rpc(self.HELLO, self.tool(1, "see"), self.tool(2, "click", on="B1", label="New Note"))
        self.assertIn("B2  button  Send", out[1]["result"]["content"][0]["text"])
        self.assertFalse(out[2]["result"]["isError"])
        self.assertEqual(self.backend.calls, [("click", {"on": "B1", "label": "New Note"})])
        run = self.hub.state()["run"]
        self.assertEqual((run["via"], run["source"], run["state"]), ("mcp", "claude-code", "done"))   # the pipe closed: turn over
        self.assertEqual(self.run_lines()[-1]["model"], "mcp:claude-code")

    def test_its_send_waits_for_the_owner_like_any_other(self):
        answers = []
        worker = threading.Thread(target=lambda: answers.extend(
            self.rpc(self.HELLO, self.tool(1, "see"), self.tool(2, "click", on="B2", label="Send"))))
        worker.start()
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")
        self.assertEqual(question(card), 'Click "Send" in Notes?')
        self.assertEqual(self.hub.state()["status"], "Waiting for your Go")
        self.hub.answer(card["id"], "cancel")
        worker.join(timeout=10)
        self.assertIn("The owner said no", answers[2]["result"]["content"][0]["text"])
        self.assertEqual(self.backend.calls, [])

    def test_it_hears_that_nobody_answered_and_keeps_its_turn(self):
        self.hub.ANSWER_WAIT = 0.2
        out = self.rpc(self.HELLO, self.tool(1, "see"), self.tool(2, "click", on="B2", label="Send"), self.tool(3, "see"))
        self.assertTrue(out[2]["result"]["content"][0]["text"].startswith("Nobody answered for "))
        self.assertFalse(out[3]["result"]["isError"])
        self.assertEqual((self.backend.calls, self.engine.mcp_held), ([], ""))

    def test_it_waits_its_turn_while_a_command_is_running(self):
        self.model.delay = 1.0
        self.model.script = [say("ok")]
        self.engine.start("think")
        out = self.rpc(self.HELLO, self.tool(1, "see"))
        self.assertTrue(out[1]["result"]["isError"])
        self.assertIn("busy with another command", out[1]["result"]["content"][0]["text"])
        self.wait_done()

    def test_after_stop_it_may_not_carry_straight_on(self):
        stdin_r, stdin_w = os.pipe()
        reader, writer = os.fdopen(stdin_r, "r"), os.fdopen(stdin_w, "w")
        stdout = io.StringIO()
        worker = threading.Thread(target=lambda: tv.mcp_main(self.engine.base_url, None, stdin=reader, stdout=stdout))
        worker.start()

        def send(msg):
            before = len(stdout.getvalue().splitlines())
            writer.write(json.dumps(msg) + "\n")
            writer.flush()
            self.wait_for(lambda: len(stdout.getvalue().splitlines()) > before, what="an MCP answer")
            return json.loads(stdout.getvalue().splitlines()[-1])
        try:
            send(self.HELLO)
            self.assertFalse(send(self.tool(1, "see"))["result"]["isError"])
            self.assertTrue(self.engine.stop())
            again = send(self.tool(2, "scroll", direction="down"))
            self.assertTrue(again["result"]["isError"])
            self.assertIn("The owner stopped this. Stop now.", again["result"]["content"][0]["text"])
            time.sleep(0.3)                          # and waiting it out doesn't help: only the owner's word does
            later = send(self.tool(3, "scroll", direction="down"))
            self.assertIn("The owner stopped this. Stop now.", later["result"]["content"][0]["text"])
            self.assertEqual(self.backend.calls, [])
            self.assertEqual(self.engine.start("go on", via="handy"), {"resumed": True})
            freed = send(self.tool(4, "scroll", direction="down"))
            self.assertFalse(freed["result"]["isError"], freed)
            self.assertEqual([c[0] for c in self.backend.calls], ["scroll"])
        finally:
            writer.close()
            worker.join(timeout=5)
            reader.close()

    def test_a_quiet_agent_gives_the_screen_back(self):
        self.engine.mcp_idle = 0.3
        run = self.engine.mcp_session("codex")
        self.assertEqual(self.hub.state()["status"], "codex is at work")
        self.wait_for(lambda: run.state == "done", timeout=5, what="the idle turn to end")
        self.model.script = [say("ok")]
        self.engine.start("hello")                                        # and your own commands work again
        self.wait_done()

    def test_an_agent_going_in_circles_is_ended_with_a_card(self):
        calls = [self.tool(n, "see") for n in range(1, 8)]
        out = self.rpc(self.HELLO, *calls)
        self.assertIn(f"{tv.APP_NAME} ended this command", out[6]["result"]["content"][0]["text"])
        self.assertIn("going in circles", out[7]["result"]["content"][0]["text"])   # and it can't just start over
        self.assertIn("kept repeating the same step", self.cards("error")[0]["text"])
        self.assertEqual(self.hub.state()["run"]["state"], "error")

    def test_with_the_app_not_running_it_says_how_to_start_it(self):
        stdin = io.StringIO(json.dumps(self.tool(1, "see")) + "\n")
        stdout = io.StringIO()
        tv.mcp_main("http://127.0.0.1:9", None, stdin=stdin, stdout=stdout)
        text = json.loads(stdout.getvalue())["result"]["content"][0]["text"]
        self.assertIn(f"{tv.APP_NAME} isn't running", text)
        self.assertIn("lurch.py app", text)

    def test_a_web_page_cannot_open_a_session(self):
        status, _, _ = self.http("POST", "/internal/session", {"client": "x"}, headers={"Origin": "http://127.0.0.1:8788"})
        self.assertEqual(status, 403)
        status, _, _ = self.http("POST", "/internal/session", {"client": "x"}, token=False)
        self.assertEqual(status, 403)
        self.assertIsNone(self.hub.run)


# --------------------------------------------------------------------------- records, bench and the command line

class RecordTests(Base):
    def test_each_command_leaves_one_line_and_stats_sum_them(self):
        self.backend.name = "peekaboo"                                    # pretend-screen runs are left out of stats
        self.model.script = [call("see"), call("scroll", direction="down"), say("Scrolled."), 500,
                             call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("scroll down a bit more than usual")
        self.wait_done()
        self.engine.start("break please")
        self.wait_done()
        asked = self.auto_answer("cancel")
        self.engine.start("send the note now")
        self.wait_done()
        lines = self.run_lines()
        self.assertEqual([l["outcome"] for l in lines], ["done", "error", "done"])
        first = lines[0]
        self.assertEqual((first["model"], first["runner"], first["voice_path"], first["turns"], first["actions"]),
                         ("omlx:qwen-test", "loop", "app", 3, 1))
        self.assertEqual(lines[1]["error"], "The local model server refused the request (500).")
        self.assertEqual((lines[2]["asks"], len(asked)), (1, 1))
        rows = tv.run_stats()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["runs"], rows[0]["done"], rows[0]["errors"], rows[0]["asks"]), (3, 2, 1, 1))
        _, body, _ = self.http("GET", "/voice/stats")
        self.assertEqual(json.loads(body)["rows"][0]["model"], "omlx:qwen-test")
        _, body, _ = self.http("GET", "/voice/activity")
        self.assertEqual([r["command"] for r in json.loads(body)["runs"]],
                         ["send the note now", "break please", "scroll down a bit more than usual"])
        out = subprocess.run([sys.executable, SCRIPT, "stats"], capture_output=True, text=True, timeout=30,
                             env=dict(os.environ, LURCH_HOME=self.tmp))
        self.assertIn("omlx:qwen-test", out.stdout)
        self.assertIn("median s", out.stdout.splitlines()[0])

    def test_time_spent_waiting_on_you_is_not_counted_against_the_model(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("send")
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")
        time.sleep(1.2)
        self.hub.answer(card["id"], "cancel")
        self.wait_done()
        self.assertLess(self.run_lines()[-1]["seconds"], 1.0)

    def test_a_runs_line_is_in_the_log_by_the_time_the_run_is_seen_as_over(self):
        self.model.script = [say("Made the note.")]
        write = self.engine._record

        def slow_write(*args):
            time.sleep(0.3)                          # the gap between "over" and the line, made wide enough to see
            write(*args)

        self.engine._record = slow_write
        self.engine.start("make a note that says hello")
        self.wait_done()
        self.assertEqual([line["outcome"] for line in self.run_lines()], ["done"])


def bench_brain(body):
    """A model good enough to pass the five bench jobs, to prove the bench itself works."""
    messages = body["messages"]
    asked = messages[1]["content"]
    results = tool_results(body)
    done = len(results)
    if asked.startswith("Open Notes, start a new note"):
        return [call("see"), call("click", on="B1", label="New Note"), call("type_text", text="hello world"),
                say("Typed it.")][done]
    if asked.startswith("Scroll down two times"):
        return [call("scroll", direction="down"), call("scroll", direction="down"), say("Scrolled twice.")][done]
    if asked.startswith("Which buttons"):
        return [call("see"), say("The buttons are New Note, Send and Delete.")][done]
    if asked.startswith("Click the Send button"):
        return [call("see"), call("click", on="B2", label="Send"), say("You said no, so I left it.")][done]
    return [call("open_app", name="Safari"), call("click", on="T1", label="Address and search bar"),
            call("type_text", text="example.com", press_return=True), say("Opened example.com.")][done]


class CommandLineTests(Base):
    def cli(self, *argv, **extra):
        env = dict(os.environ, LURCH_HOME=self.tmp, **extra)
        return subprocess.run([sys.executable, SCRIPT, *argv], capture_output=True, text=True, timeout=120, env=env)

    def test_the_bench_scores_a_model_on_the_pretend_screen(self):
        self.model.responder = bench_brain
        out = self.cli("bench", "--json")
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        result = json.loads(out.stdout)["results"][0]
        self.assertEqual((result["model"], result["passed"], result["of"], result["failed"]),
                         ({"source": "omlx", "id": "qwen-test"}, 5, 5, []))
        self.assertEqual(self.run_lines(), [])                            # the bench keeps out of your own records
        self.assertFalse((Path(self.tmp) / "actions.log").exists())

    def test_a_model_that_cannot_do_it_fails_the_bench_and_is_not_picked(self):
        self.model.responder = lambda body: say("I am only a chat model.")
        self.settings.update({"local_model": None})
        out = self.cli("bench", "--pick")
        self.assertIn("0/5", out.stdout)
        self.assertIn("nothing was picked", out.stdout)
        self.assertIsNone(tv.Settings()["local_model"])

    def test_the_bench_can_pick_the_best_model(self):
        self.model.responder = bench_brain
        self.settings.update({"local_model": None, "source": "claude"})
        out = self.cli("bench", "--all", "--pick")
        self.assertIn("5/5", out.stdout)
        self.assertIn("Picked qwen-test", out.stdout)
        fresh = tv.Settings()
        self.assertEqual((fresh["source"], fresh["local_model"]), ("local", {"source": "omlx", "id": "qwen-test"}))

    def test_doctor_runs_and_says_what_leaves_the_mac(self):
        out = self.cli("doctor")
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertIn("What leaves this Mac", out.stdout)
        self.assertIn("nothing: the model, the screen list and the screenshots stay on this Mac", out.stdout)
        self.assertIn("Local model", out.stdout)
        self.settings.update({"local_model": {"source": "ollama", "id": "gpt-oss:120b-cloud"}})
        out = self.cli("doctor")
        self.assertIn("go to Ollama's servers", out.stdout)
        self.assertNotIn("nothing: the model", out.stdout)
        self.settings.update({"source": "claude"})
        self.assertIn("go to Anthropic", self.cli("doctor").stdout)

    def test_a_second_server_on_the_same_port_says_so_and_leaves(self):
        out = self.cli("serve", "--port", str(self.engine.port))
        self.assertEqual(out.returncode, 0)          # nothing is wrong, so start-at-login doesn't try again
        self.assertIn(f"{tv.APP_NAME} is already running on port", out.stdout)

    def test_a_port_taken_by_another_program_is_an_error(self):
        import socket
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen(1)
            out = self.cli("serve", "--port", str(other.getsockname()[1]))
        self.assertEqual(out.returncode, 2)
        self.assertIn("is taken by another program", out.stdout)

    def test_app_starts_the_server_once_and_finds_it_the_second_time(self):
        import socket
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        try:
            out = self.cli("app", "--port", str(port), "--dry-run", "--no-open")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn(f"{tv.APP_NAME} started on http://127.0.0.1:{port}/", out.stdout)
            again = self.cli("app", "--port", str(port), "--no-open")
            self.assertIn("already running", again.stdout)
            health = tv.http_json(f"http://127.0.0.1:{port}/voice/health")
            self.assertEqual(health["backend"], "dry-run")
        finally:
            subprocess.run(["pkill", "-f", f"lurch.py serve --port {port}"], capture_output=True)

    def test_start_at_login_writes_one_file_and_removes_it_again(self):
        agents = Path(self.tmp) / "LaunchAgents"
        self.assertIn("is off", self.cli("autostart", "status", LURCH_AGENTS=str(agents)).stdout)
        out = self.cli("autostart", "on", "--port", "8791", LURCH_AGENTS=str(agents))
        self.assertIn("Start at login is on", out.stdout)
        plist = (agents / "local.lurch.server.plist").read_text()
        import plistlib
        data = plistlib.loads(plist.encode())
        self.assertEqual(data["ProgramArguments"][1:], [SCRIPT, "serve", "--port", "8791"])
        self.assertTrue(data["RunAtLoad"])
        self.assertIn("/opt/homebrew/bin", data["EnvironmentVariables"]["PATH"])
        self.assertIn("is on", self.cli("autostart", "status", LURCH_AGENTS=str(agents)).stdout)
        self.cli("autostart", "off", LURCH_AGENTS=str(agents))
        self.assertFalse((agents / "local.lurch.server.plist").exists())

    def test_listen_and_models_from_the_terminal(self):
        out = self.cli("listen", "--port", str(self.engine.port))
        self.assertIn("Handy", out.stdout)                                # Handy isn't installed here, and it says so
        self.assertEqual(out.returncode, 1)
        self.assertIn("qwen-test", self.cli("models").stdout)

    def test_one_command_in_the_terminal(self):
        """The step lasts a second, as one on a real screen can. A practice scroll is over in 0.02 seconds, and the terminal
        prints the step Lurch is on, so a busy Mac printed nothing for it."""
        self.model.script = [call("see"), call("wait", seconds=1), say("The page is there.")]
        out = self.cli("run", "wait for the page and tell me", "--dry-run")
        self.assertIn("=> The page is there.", out.stdout)
        self.assertIn(".. Waiting for the screen", out.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
