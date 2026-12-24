"""Tests for the faults the third review found, one or more per fault, so none can come back.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import unittest
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say, question  # noqa: E402


class Gate(Base):
    def decide(self, tool, front="Notes", label=None, role="", focus=None, secret=False, **args):
        return tv.decide(tool, args, settings=self.settings, front_app=front, element_label=label,
                         element_role=role, focus=focus, secret_on_screen=secret)[0]

    def confirm(self):
        return self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")


# --------------------------------------------------------------------------- which app a step lands in

class AppNameTests(Gate):
    def test_names_that_mean_the_same_app(self):
        self.assertTrue(tv.same_app("Chrome", "Google Chrome"))
        self.assertTrue(tv.same_app("Safari.app", "safari"))
        self.assertFalse(tv.same_app("Notes", "Safari"))
        self.assertFalse(tv.same_app("", "Safari"))
        self.assertTrue(tv.plain_app_name("Google Chrome"))
        for odd in ("com.apple.Terminal", "/System/Applications/Utilities/Terminal.app", "PID:4242", "--help", ""):
            self.assertFalse(tv.plain_app_name(odd), odd)

    def test_an_app_cannot_be_opened_by_an_id_or_a_path_to_dodge_the_lists(self):
        self.model.script = [call("open_app", name="com.apple.keychainaccess"),
                             call("open_app", name="/Applications/1Password.app"),
                             call("open_app", name="Keychain"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn("everyday name", results[0])
        self.assertIn("everyday name", results[1])
        self.assertIn("off limits", results[2])                           # a part of a blocked app's name is enough
        self.assertEqual(self.backend.calls, [])

    def test_a_shortened_name_still_falls_under_the_ask_list(self):
        self.assertEqual(self.decide("open_app", name="Terminal.app"), "ask")
        self.assertEqual(self.decide("open_app", name="Settings"), "ask")
        self.assertEqual(self.decide("open_app", name="Notes"), "allow")
        self.assertEqual(self.decide("press", front="iTerm2", key="down"), "ask")

    def test_the_only_these_apps_list_takes_exact_names(self):
        self.settings.update({"only_apps": ["Notes"]})
        self.assertIsNone(self.engine.tools._off_limits("Notes"))
        self.assertIsNone(self.engine.tools._off_limits("notes.app"))
        self.assertIn("outside the apps this is limited to", self.engine.tools._off_limits("Notes Helper"))

    def test_a_step_cannot_name_another_app_to_act_in(self):
        self.model.script = [call("see", app="Mail"), call("type_text", text="hi", app="Messages"),
                             call("menu_click", app="Mail", path="Message > Send"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        for text in self.last_tool_results():
            self.assertIn("This works on the app in front, which is Notes.", text)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.cards("confirm"), [])

    def test_a_go_lands_in_the_app_it_was_given_for(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("go")
        card = self.confirm()
        self.backend.app = "Safari"                                       # you answered on a page in your browser
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.assertEqual(self.backend.activated, ["Notes"])               # so Notes is brought back first
        self.assertEqual(self.log_lines()[-1]["target"], "Send in Notes")
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])

    def test_if_that_app_will_not_come_back_nothing_is_done_and_the_go_counts_once_more(self):
        self.backend.activate = lambda name: None                         # it won't come to the front
        self.model.script = [call("see"), call("click", on="B2", label="Send"),
                             call("open_app", name="Notes"), call("click", on="B2", label="Send"),
                             call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("go")
        card = self.confirm()
        self.backend.app = "Safari"
        self.hub.answer(card["id"], "go")
        second = self.wait_for(lambda: next((c for c in self.cards("confirm") if c["id"] != card["id"]), None),
                               what="a second card, for the third Send")
        results = self.last_tool_results()
        self.assertIn("the front app changed from Notes to Safari, so nothing was done", results[1])
        self.assertIn("The owner has already said yes to it.", results[1])
        # the model went back and sent the same step again: no second card for it, and it was done once
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app", "click"])
        self.assertEqual(question(second), 'Click "Send" in Notes?')        # a third Send is a new step: it asks
        done, = [line for line in self.log_lines() if line["outcome"] == "done after your Go"]
        self.assertEqual(done["safety"], card["setting"])                    # the line of a carried Go names the row too
        self.hub.answer(second["id"], "cancel")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app", "click"])


# --------------------------------------------------------------------------- typing and keys

class TypingTests(Gate):
    def test_a_written_out_line_break_counts_as_return(self):
        self.backend.app = "Messages"
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("type_text", text="on my way\\n"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(question(asked[0]), 'Type "on my way\\n" and press Return in Messages? That can send it.')
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.decide("type_text", front="Messages", focus="field", text="hi\\r"), "ask")
        self.assertEqual(self.decide("type_text", front="Messages", focus="field", text="hi\nthere"), "ask")
        self.assertEqual(self.decide("type_text", front="Notes", focus="field", text="hi"), "allow")

    def test_text_cannot_carry_a_tab_to_hop_fields(self):
        self.model.script = [call("see"), call("type_text", text="sam\thunter2"),
                             call("type_text", text="sam\\thunter2"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertIn("the text can't hold a Tab", results[1])
        self.assertIn("the text can't hold a Tab", results[2])
        self.assertEqual(self.backend.calls, [])

    def test_return_or_space_after_tab_asks_since_the_keyboard_could_be_on_anything(self):
        self.assertEqual(tv.decide("press", {"key": "return"}, settings=self.settings, front_app="Safari",
                                   element_label=None, focus="search", own=True)[0], "allow")
        self.assertEqual(self.decide("press", front="Safari", focus="tabbed", key="return"), "ask")
        self.assertEqual(self.decide("press", front="Notes", focus="tabbed", key="space"), "ask")
        self.assertEqual(self.decide("press", front="Notes", focus="tabbed", key="down"), "allow")
        self.backend.app = "Safari"
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("click", on="T1", label="Address and search bar"),
                             call("press", key="tab"), call("press", key="return"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(question(asked[0]), "Press Return in Safari? That can submit the form.")
        self.assertEqual(tv.confirm_question("press", {"key": "space"}, "Notes", None,
                                             "can't tell what the keyboard is on"),
                         "Press Space in Notes? I can't tell what the keyboard is on.")
        self.assertTrue(asked[0]["word"])                                 # and a plain spoken yes won't do for it

    def test_only_a_browsers_own_shortcut_counts_as_the_address_bar(self):
        track = tv.ScreenTools._track_focus
        run = tv.Run("x", "typed", "test", self.settings)
        track(run, "hotkey", {"keys": "cmd,l"}, "", None, "Safari", self.settings)
        self.assertEqual(run.focus, "search")
        track(run, "hotkey", {"keys": "cmd,l"}, "", None, "Notes", self.settings)
        self.assertIsNone(run.focus)
        track(run, "hotkey", {"keys": "cmd,f"}, "", None, "Safari", self.settings)
        self.assertIsNone(run.focus)                                      # a page's own search box could be a form
        track(run, "hotkey", {"keys": "shift,tab"}, "", None, "Safari", self.settings)
        self.assertEqual(run.focus, "tabbed")
        track(run, "click", {"on": "B1"}, "button", "Search", "Safari", self.settings)
        self.assertEqual(run.focus, "other")                              # a button named Search is no search field

    def test_keys_that_quit_log_out_or_delete_ask(self):
        self.assertEqual(self.decide("hotkey", keys="cmd,q"), "ask")
        self.assertEqual(self.decide("hotkey", keys="cmd,shift,q"), "ask")
        self.assertEqual(self.decide("hotkey", keys="command+shift+Q"), "ask")
        self.assertEqual(self.decide("press", front="Mail", key="Forward Delete"), "ask")
        self.assertEqual(self.decide("press", front="Mail", key="forward_delete"), "ask")
        self.assertEqual(self.decide("hotkey", keys="cmd,s"), "allow")

    def test_typing_before_any_look_takes_a_look_first(self):
        asked = self.auto_answer("cancel")
        self.model.script = [call("type_text", text="hello"), say("ok")]
        self.engine.start("go")                                           # Notes: the look finds no password field
        self.wait_done()
        self.assertEqual(asked, [])
        self.assertEqual(self.backend.calls, [("type_text", {"text": "hello"})])
        self.backend.app = "Safari"                                       # this page has one
        self.model.script = [call("type_text", text="hello"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(question(asked[0]), "Type 5 characters in Safari? This window has a password field.")
        self.assertEqual(len(self.backend.calls), 1)
        self.assertEqual(tv.confirm_question("type_text", {"text": "hello"}, "Notes", None,
                                             "I haven't looked at this window yet"),
                         'Type "hello" in Notes? I haven\'t looked at this window, '
                         "so I can't rule out a password field.")
        self.assertEqual(self.decide("type_text", secret=None, text="x"), "ask")
        self.assertEqual(self.decide("type_text", secret=None, focus="field", text="x"), "allow")
        self.assertEqual(self.decide("type_text", secret=True, focus="other", text="x"), "ask")

    def test_the_card_shows_what_would_be_typed_unless_it_may_be_a_password(self):
        ask = tv.confirm_question
        self.assertEqual(ask("type_text", {"text": "see you at 5", "press_return": True}, "Messages", None,
                             "Return can send a message"), 'Type "see you at 5" and press Return in Messages? '
                                                            "That can send it.")
        self.assertEqual(ask("type_text", {"text": "hunter2"}, "Safari", None, "there is a password field here"),
                         "Type 7 characters in Safari? This window has a password field.")


# --------------------------------------------------------------------------- elements with no name

class UnnamedTests(Gate):
    def test_an_outside_agents_button_with_no_name_asks_and_a_plain_yes_is_not_enough(self):
        self.backend.SCREENS = {"Notes": [("B1", "button", ""), ("T1", "text field", "")]}
        self.model.script = [call("see"), call("click", on="B1", label="Next"), say("ok")]
        self.engine.start("go", via="api")
        card = self.confirm()
        self.assertEqual(question(card), 'Click an unnamed button in Notes, which the model calls "Next"? '
                                       "I can't read its name.")
        self.assertTrue(card["word"])
        self.assertEqual(self.engine.start("yes", via="handy").get("needs_word"), card["id"])
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.engine.start("cancel", via="handy").get("reply"), "cancel")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])

    def test_the_models_word_for_a_nameless_button_is_never_logged_as_its_name(self):
        self.backend.SCREENS = {"Notes": [("B1", "button", "")]}
        self.auto_answer("go")
        self.model.script = [call("see"), call("click", on="B1", label="Harmless"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(self.log_lines()[-1]["target"], "an unnamed element (B1) in Notes")

    def test_a_text_field_with_no_name_can_still_be_clicked(self):
        self.backend.SCREENS = {"Notes": [("T1", "text field", "")]}
        self.model.script = [call("see"), call("click", on="T1", label=""), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(self.cards("confirm"), [])
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])

    def test_yeah_is_not_a_yes(self):
        for word in ("yeah", "yep", "sure", "ok"):
            self.assertNotIn(word, tv.SPOKEN_GO)


# --------------------------------------------------------------------------- this app's own window

class OwnWindowTests(Gate):
    PAGE = {"Safari": [("B1", "button", "Go"), ("B2", "button", "Cancel"), ("C1", "checkbox", "Auto mode")]}

    def test_what_gives_its_own_page_away(self):
        browsers = self.settings["browser_apps"]

        def own(app, seen, home=None):
            return tv.is_own_window(app, seen, home, browsers)
        regions = [{"label": "Lurch controls"}, {"label": "Lurch messages"}]
        box = [{"label": "Lurch command", "role": "text field"}]
        self.assertTrue(own("Lurch", {}))                            # added to the Dock, it is its own app
        self.assertTrue(own("LurchOverlay", {}))                           # the floating window
        self.assertTrue(own("Safari", {"window": "Lurch"}))
        self.assertTrue(own("Google Chrome", {"window": "Lurch - Google Chrome"}))
        self.assertTrue(own("Firefox", {"window": "Lurch — Mozilla Firefox"}))
        self.assertTrue(own("Chromium", {"window": "Lurch"}))
        # a browser this app has never heard of: the page's own marks give it away
        self.assertTrue(own("Some New Browser", {"window": "x", "elements": regions}))
        self.assertTrue(own("Some New Browser", {"window": "x", "elements": box}))
        self.assertTrue(own("Some New Browser", {"window": "Lurch"}, home="Some New Browser"))
        self.assertTrue(own(None, {"window": "Lurch"}))
        self.assertFalse(own("Safari", {"window": "Lurch review notes"}))
        self.assertFalse(own("Notes", {"window": "My note", "elements": [{"label": "About Lurch"}]}))
        # a mail or a document can carry these words, and must not make its window unreadable
        self.assertFalse(own("Mail", {"window": "Lurch"}))
        self.assertFalse(own("Mail", {"window": "Inbox", "elements": [{"label": "Lurch messages", "role": "row"}]}))
        self.assertFalse(own("Mail", {"window": "Inbox", "elements": [{"label": "Lurch command", "role": "row"}]}))
        self.assertFalse(own(None, None))

    def test_its_own_page_is_never_shown_to_a_model_or_clicked(self):
        self.backend.app, self.backend.window, self.backend.SCREENS = "Safari", "Lurch", self.PAGE
        self.model.script = [call("see"), call("click", on="B1", label="Go"),
                             call("click", on="C1", label="Auto mode"), call("press", key="return"),
                             call("type_text", text="pay the bill"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertEqual(results, [tv.OWN_WINDOW_TEXT] * 5)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.cards("confirm"), [])
        self.assertNotIn("checkbox", json.dumps(results))                 # not even its list reaches the model

    def test_a_key_press_in_a_browser_it_has_not_looked_at_looks_first(self):
        self.backend.app, self.backend.window, self.backend.SCREENS = "Safari", "Lurch", self.PAGE
        self.model.script = [call("press", key="return"), call("hotkey", keys="cmd,w"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(self.last_tool_results(), [tv.OWN_WINDOW_TEXT, tv.OWN_WINDOW_TEXT])
        self.assertEqual(self.backend.calls, [])

    def count_looks(self):
        """Count the looks, and let only Safari's window be this app's page."""
        looks, plain_see = [], self.backend.see

        def see(app=None):
            looks.append(self.backend.app)
            self.backend.window = "Lurch" if self.backend.app == "Safari" else None
            return plain_see()
        self.backend.see = see
        return looks

    def test_from_its_own_page_it_may_only_leave(self):
        self.backend.app, self.backend.SCREENS = "Safari", self.PAGE
        self.count_looks()
        self.model.script = [call("see"), call("hotkey", keys="cmd,t"), call("open_app", name="Notes"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        results = self.last_tool_results()
        self.assertTrue(results[1].endswith(tv.OWN_WINDOW_TEXT))          # still its page: no list is shown
        self.assertNotIn("Elements", results[1])
        self.assertIn("The screen now:\nFrontmost app: Notes", results[2])
        self.assertEqual([c[0] for c in self.backend.calls], ["hotkey", "open_app"])

    def test_no_step_lands_in_a_window_it_has_not_looked_at_whatever_the_app(self):
        looks = self.count_looks()
        self.model.script = [call("press", key="down"), call("press", key="down", count=2), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(looks, ["Notes"] * 3)        # one before the first step, then the one after each step
        self.assertEqual(self.backend.calls, [("press", {"key": "down"}), ("press", {"key": "down", "count": 2})])

    def test_a_second_step_cannot_run_while_a_go_is_waiting(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("go")
        card = self.confirm()
        sneaky = self.engine.tools.execute(self.hub.run, "press", {"key": "return"})
        self.assertTrue(sneaky["is_error"])
        self.assertIn("One step at a time", sneaky["text"])
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.confirm()["id"], card["id"])                # the Go is still waiting, untouched
        self.hub.answer(card["id"], "cancel")
        self.wait_done()


# --------------------------------------------------------------------------- stepping aside, and coming back

class StepAsideTests(Gate):
    def setUp(self):
        super().setUp()
        self.settings.update({"step_aside": True})
        self.backend.app, self.backend.behind = "Safari", "Notes"         # this app's page is open in Safari

    def test_a_command_given_in_its_own_page_lands_in_the_app_behind_it(self):
        self.model.script = [call("see"), call("click", on="B1", label="New Note"), say("Made a note.")]
        self.engine.start("new note")
        self.wait_done()
        self.assertEqual(self.backend.stepped_aside, 1)
        self.assertEqual(self.log_lines()[-1]["target"], "New Note in Notes")
        self.assertEqual(self.backend.activated, ["Safari"])              # and it came back to show the answer
        self.assertEqual(self.backend.app, "Safari")

    def test_it_comes_forward_to_ask_and_steps_back_to_act(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent.")]
        self.engine.start("send it")
        card = self.confirm()
        self.wait_for(lambda: self.backend.app == "Safari", what="its page to come forward")
        self.assertEqual(self.backend.notified, ['Click "Send" in Notes?\nSafety setting: "Send a message or an email".'])
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.assertEqual(self.log_lines()[-1]["target"], "Send in Notes")
        self.assertEqual(self.log_lines()[-1]["outcome"], "done after your Go")
        self.assertEqual(self.backend.app, "Safari")                      # back again, with the answer

    def test_a_command_from_handy_or_from_another_program_stays_where_it_is(self):
        self.backend.app, self.backend.behind = "Notes", "Safari"
        self.model.script = [say("ok")]
        self.engine.start("hello", via="handy")
        self.wait_done()
        self.model.script = [say("ok")]
        status, _, _ = self.http("POST", "/voice/command", {"text": "hello"})
        self.assertEqual(status, 200)
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["via"], "api")
        self.assertEqual(self.backend.stepped_aside, 0)
        self.assertEqual(self.backend.activated, [])
        self.model.script = [say("ok")]
        self.http("POST", "/voice/command", {"text": "hello", "via": "typed"})      # what the page itself sends
        self.wait_done()
        self.assertEqual(self.backend.stepped_aside, 1)

    def test_a_command_given_in_the_bubble_stays_in_the_app_under_it(self):
        self.engine.app_key = "the desktop app started this server"
        self.model.script = [say("ok")]
        self.engine.start("hello", via="mic")                             # the bubble floats over Safari
        self.wait_done()
        self.assertEqual((self.backend.stepped_aside, self.backend.app), (0, "Safari"))
        self.backend.app, self.backend.behind = tv.OWN_NAME, "Safari"     # the app was just opened, so it is in front
        self.model.script = [say("ok")]
        self.engine.start("hello", via="mic")
        self.wait_done()
        self.assertEqual(self.backend.stepped_aside, 1)

    def test_the_desktop_app_leaves_its_window_behind(self):
        """The bubble shows the question and the answer, so its settings window never covers the work again."""
        self.engine.app_key = "the desktop app started this server"
        self.backend.app, self.backend.behind = tv.OWN_NAME, "Notes"
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent.")]
        self.engine.start("send it", via="mic")
        card = self.confirm()
        self.assertEqual(self.backend.app, "Notes")
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.assertEqual((self.backend.stepped_aside, self.backend.activated, self.backend.app), (1, [], "Notes"))

    def moving_only_once(self, ready):
        """Make the move aside wait until `ready`, and note that it was made."""
        plain, moved = self.backend.step_aside, []

        def step_aside():
            self.wait_for(ready, what="what comes before the move is over")
            plain()
            moved.append(True)
        self.backend.step_aside = step_aside
        return moved

    def test_the_model_has_its_words_while_the_window_moves_aside(self):
        moved = self.moving_only_once(lambda: self.model.requests)
        self.model.script = [call("see"), say("ok")]
        self.engine.start("what is on my screen?")
        self.wait_done()
        self.assertEqual(moved, [True])
        self.assertIn("Frontmost app: Notes", self.last_tool_results()[0])          # and no step comes before it

    def test_a_plain_command_waits_for_the_move(self):
        self.settings.update({"quick_commands": True})
        began = time.time()
        moved = self.moving_only_once(lambda: time.time() - began > 0.3)
        self.engine.start("scroll down")
        self.wait_done()
        self.assertEqual((moved, self.model.requests), ([True], []))
        self.assertEqual(self.log_lines()[-1]["target"], "down in Notes")

    def test_a_move_that_breaks_does_not_end_the_command(self):
        def broken():
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "an odd byte from the screen tool")
        self.backend.step_aside = broken
        self.model.script = [say("All done.")]
        self.engine.start("hello")
        self.wait_done()
        self.assertEqual(self.cards()[-1]["text"], "All done.")

    def test_listing_saved_commands_touches_no_other_app(self):
        self.engine.start("list my saved commands")
        self.wait_done()
        self.assertEqual(self.backend.stepped_aside, 0)

    def test_it_can_be_turned_off(self):
        self.settings.update({"step_aside": False, "notify": False})
        self.backend.app = "Notes"
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("ok")]
        self.engine.start("go")
        self.wait_done()
        self.assertEqual(len(asked), 1)
        self.assertEqual((self.backend.stepped_aside, self.backend.activated, self.backend.notified), (0, [], []))


# --------------------------------------------------------------------------- how a command ends, and what is kept

class EndingTests(Gate):
    def test_the_answer_is_on_the_screen_before_the_command_reads_as_over(self):
        self.model.script = [say("All done.")]
        states = []

        def watch():
            since, end = 0, time.time() + 6
            while time.time() < end:
                state = self.hub.wait_state(since, 0.5)
                since = state["seq"]
                states.append(state)
                if state["run"] and not state["running"]:
                    return
        watcher = threading.Thread(target=watch)
        watcher.start()
        self.engine.start("hi")
        watcher.join()
        over = [s for s in states if s["run"] and not s["running"]]
        self.assertTrue(over)
        self.assertTrue(all([question(c) for c in s["cards"]] == ["All done."] for s in over))

    def test_what_a_plain_type_command_typed_is_not_written_down(self):
        self.settings.update({"quick_commands": True})
        self.engine.start("type hunter2", via="handy")
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["command"], "type (7 characters)")
        self.assertNotIn("hunter2", (Path(self.tmp) / "runs.jsonl").read_text())
        self.assertNotIn("hunter2", (Path(self.tmp) / "actions.log").read_text())
        self.assertNotIn("hunter2", json.dumps(self.hub.state()))
        self.assertEqual(tv.shown_command("Write out my address is 5 Elm St"), "write (22 characters)")
        self.assertEqual(tv.shown_command("open Safari"), "open Safari")

    def test_a_saved_command_looks_before_it_types(self):
        self.model.script = [call("open_app", name="Safari"), call("see"),
                             call("click", on="T2", label="Email"), call("type_text", text="sam@example.com"),
                             say("ok")]
        self.engine.start("fill in my email")
        self.wait_done()
        self.engine.start("save that as email")
        self.wait_done()
        saved = json.loads((Path(self.tmp) / "saved.json").read_text())["email"]
        saved["steps"] = [s for s in saved["steps"] if s["tool"] != "click"]     # as if the click were lost
        (Path(self.tmp) / "saved.json").write_text(json.dumps({"email": saved}))
        self.engine.saved = tv.Saved() if hasattr(tv, "Saved") else self.engine.saved
        self.backend.calls.clear()
        asked = self.auto_answer("cancel")
        self.engine.start("run email")
        self.wait_done()
        self.assertEqual(question(asked[0]), "Type 15 characters in Safari? This window has a password field.")
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app"])

    def test_a_speech_to_text_command_that_cannot_start_is_said_plainly(self):
        self.settings.data["transcribe_cmd"] = ["/nonexistent/whisper", "{wav}"]
        with self.assertRaises(tv.RunError) as caught:
            self.engine.transcribe(b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\0" * 40)
        self.assertIn("couldn't be run", str(caught.exception))

    def test_quit_needs_the_token_and_ends_the_server(self):
        status, _, _ = self.http("POST", "/voice/quit", {}, token=False)
        self.assertIn(status, (401, 403))
        self.assertFalse(self.engine.quit_event.is_set())
        status, _, _ = self.http("POST", "/voice/quit", {})
        self.assertEqual(status, 200)
        self.assertTrue(self.engine.quit_event.wait(2))        # the reply goes out first, then the server ends

    def test_the_page_can_tell_practice_mode_from_the_real_thing(self):
        self.assertEqual(self.hub.state()["backend"], "dry-run")


# --------------------------------------------------------------------------- outside agents

class OutsideAgentRulesTests(Gate):
    def test_your_own_command_ends_an_outside_agents_idle_turn(self):
        run = self.engine.mcp_session("codex")
        self.model.script = [say("hello back")]
        self.assertIn("run_id", self.engine.start("hello", via="handy"))
        self.wait_done()
        self.assertEqual(run.state, "done")
        self.assertEqual(self.cards()[0]["text"], "hello back")

    def test_but_not_while_its_step_is_under_way(self):
        run = self.engine.mcp_session("codex")
        run.in_tool = 1
        with self.assertRaises(tv.Busy):
            self.engine.start("hello", via="handy")
        run.in_tool = 0

    def test_after_stop_no_outside_agent_may_start_until_you_say_go_on(self):
        self.engine.mcp_session("codex")
        self.assertTrue(self.engine.stop())
        with self.assertRaises(tv.Busy):
            self.engine.mcp_session("codex")
        time.sleep(0.2)
        with self.assertRaises(tv.Busy):                                  # waiting it out changes nothing
            self.engine.mcp_session("codex")
        self.assertEqual(self.engine.start("carry on", via="handy"), {"resumed": True})
        self.assertEqual(self.engine.mcp_session("codex").state, "running")


if __name__ == "__main__":
    unittest.main()
