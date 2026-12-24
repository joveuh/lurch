"""Tests for the table on the Safety page: which steps Lurch does by itself, and which ask the owner first.

On 2026-12-23 the owner asked Lurch to put questions to a chat page, and it stopped for a Go at every Return and every
Send. On 2026-12-24 a search stopped for a card, and there was no way to be asked about deleting alone. So each kind of
step has a row of its own (`step_<kind>`), and the owner's command is the Go for each row that says "Do it". An outside
agent still waits, whatever the rows say.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from pretend_screen import PretendMac  # noqa: E402
from safety_rows import ALL, LEVELS  # noqa: E402
from test_lurch import Base, call, say, question  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402

HERE = Path(__file__).resolve().parent
BRAVE = "Brave Browser"
BOX = {"id": "T1", "role": "text entry area", "label": "Message Test Chat", "value": ""}
CARD = {"id": "T2", "role": "text field", "label": "Card number", "value": ""}


def button(label, n=1, role="button"):
    return {"id": f"B{n}", "role": role, "label": label, "value": ""}


class DecideTests(unittest.TestCase):
    """A step against the 3 ways to fill in the table that the older setting turned into."""

    EVERY = "sending paying nothing"

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.settings = tv.Settings(Path(folder) / "settings.json")

    def asks(self, tool, front=BRAVE, label=None, role="", focus=None, secret=False, risks=frozenset(), typed="",
             own=True, **args):
        """The ways to fill in the table at which a step waits for a Go, as one word for each: "sending paying"."""
        waits = []
        for level, rows in LEVELS.items():
            self.settings.update(rows)
            if tv.decide(tool, args, settings=self.settings, front_app=front, element_label=label, element_role=role,
                         focus=focus, secret_on_screen=secret, risks=risks, typed_before=typed, own=own)[0] == "ask":
                waits.append(level)
        return " ".join(waits)

    def click(self, label, **more):
        return self.asks("click", label=label, role="button", on="B1", **more)

    def test_only_sending_is_covered_at_paying(self):
        for label in ("Send", "Resend", "Submit", "Post", "Publish", "Apply", "Invite Jane Doe to connect", "Connect"):
            self.assertEqual(self.click(label), "sending", label)
        self.assertEqual(self.asks("menu_click", path="Message > Send"), "sending")
        self.assertEqual(self.asks("hotkey", front="Mail", keys="cmd,shift,d"), "sending")
        self.assertEqual(self.asks("hotkey", front="Mail", keys="cmd,return"), "sending")
        self.assertEqual(self.asks("press", front="Messages", key="return"), "sending")
        self.assertEqual(self.asks("type_text", focus="field", text="hello", press_return=True), "sending")
        self.assertEqual(self.asks("press", key="return"), "sending")

    def test_booking_paying_deleting_and_the_rest_still_ask_at_paying(self):
        for label in ("Book", "Booking", "Reserve", "Reservation", "Confirm", "Sign", "Subscribe", "Unsubscribe",
                      "Log out", "Quit", "Place order", *tv.STRICT_WORDS):
            self.assertEqual(self.click(label), "sending paying", label)
        self.assertEqual(self.asks("menu_click", path="File > Delete"), "sending paying")
        self.assertEqual(self.asks("press", front="Mail", key="delete"), "sending paying")
        for keys in ("cmd,q", "cmd,shift,q", "cmd,delete"):
            self.assertEqual(self.asks("hotkey", front="Notes", keys=keys), "sending paying", keys)

    def test_one_word_that_still_asks_is_enough(self):
        for label in ("Send payment", "Submit order", "Post and delete", "Apply and sign", "Confirm and send"):
            self.assertEqual(self.click(label), "sending paying", label)
        self.settings.update(LEVELS["paying"])
        self.assertEqual(tv.decide("click", {"on": "B1", "label": "Send payment"}, settings=self.settings,
                                   front_app=BRAVE, element_label="Send", element_role="button", own=True),
                         ("ask", 'the name has "payment"'))              # the model's own word for it counts too

    def test_the_owners_own_words_ask_and_a_removed_word_for_paying_does_too(self):
        self.settings.update({"stop_words": ["send", "launch"]})
        self.assertEqual(self.click("Launch"), "sending paying")
        self.assertEqual(self.click("Send and launch"), "sending paying")
        self.assertEqual(self.click("Payment"), "")                      # the owner took it off the list
        self.assertEqual(self.click("Send payment"), "sending paying")   # but a Send that pays is no plain Send

    def test_what_it_cannot_tell_always_asks(self):
        self.assertEqual(self.click("", own=False), self.EVERY)
        self.assertEqual(self.asks("press", front="Notes", focus="tabbed", key="space"), self.EVERY)
        self.assertEqual(self.asks("press", front="Messages", focus="tabbed", key="return"), self.EVERY)
        self.assertEqual(self.asks("type_text", front="Notes", secret=True, text="x"), self.EVERY)
        self.assertEqual(self.asks("type_text", front="Notes", secret=None, text="x"), self.EVERY)
        self.assertEqual(self.asks("hotkey", front="Notes", secret=True, keys="cmd,v"), self.EVERY)

    def test_return_in_a_page_that_may_pay_delete_or_sign_in_goes_by_those_rows_too(self):
        for step in ({"tool": "press", "key": "return"}, {"tool": "hotkey", "keys": "cmd,return"},
                     {"tool": "hotkey", "keys": "ctrl,m"},
                     {"tool": "type_text", "focus": "field", "text": "x", "press_return": True},
                     {"tool": "type_text", "focus": "field", "text": "x\n"}):
            self.assertEqual(self.asks(**step), "sending", step)
            for kind in ("pay", "delete", "agree"):
                self.assertEqual(self.asks(**step, risks=frozenset({kind})), "sending paying", (step, kind))
            self.assertEqual(self.asks(**step, risks=None), self.EVERY, step)      # nobody has looked
        self.assertEqual(self.asks("press", focus="search", risks=frozenset({"pay"}), key="return"), "")

    def test_what_return_in_a_page_could_do(self):
        def risks(*elements):
            found = tv.page_risks([BOX, *elements])
            return " ".join(sorted(found))
        self.assertIsNone(tv.page_risks([]))
        self.assertEqual(risks(button("Send")), "")
        self.assertEqual(risks(button("Place order")), "pay")
        self.assertEqual(risks(button("Delete chat", role="link")), "delete")
        self.assertEqual(risks(CARD), "pay")
        self.assertEqual(risks({**BOX, "role": "secure text field", "label": "Password"}), "agree")
        self.assertEqual(risks(CARD, button("Remove item")), "delete pay")
        self.assertEqual(risks(button("Your order has shipped", role="text")), "")     # only words to read
        self.assertEqual(risks(button("Subscribe")), "")                               # half the web has that button

    def test_what_asks_at_every_level(self):
        every = self.EVERY
        self.assertEqual(self.asks("click", front="Terminal", label="OK", role="button", on="B1"), every)
        self.assertEqual(self.asks("open_app", name="Terminal"), every)
        self.assertEqual(self.asks("close_window", app="Terminal"), every)
        self.assertEqual(self.asks("press", front=None, key="return"), every)
        self.assertEqual(self.asks("press", front="Xcode", key="return"), every)         # it can run a command there,
        self.assertEqual(self.asks("hotkey", front="Xcode", keys="cmd,return"), every)   # and that can change any file
        self.assertEqual(self.asks("hotkey", front="Notes", keys="cmd,space"), every)
        self.assertEqual(self.asks("type_text", focus="search", text="javascript:alert(1)"), every)
        self.assertEqual(self.asks("type_text", focus="search", typed="java", text="script:alert(1)"), every)
        self.settings.update({"auto_mode": False})
        self.assertEqual(self.asks("scroll", direction="down"), every)

    def test_a_step_the_command_covers_says_what_it_would_have_asked(self):
        seen = dict(settings=self.settings, front_app=BRAVE, element_label="Send", element_role="button")
        self.assertEqual(tv.decide("click", {"on": "B1"}, own=True, **seen), ("ask", 'the name has "send"'))
        self.settings.update({"step_message": "do"})
        self.assertEqual(tv.decide("click", {"on": "B1"}, own=True, **seen), ("allow", 'the name has "send"'))
        self.assertEqual(tv.decide("click", {"on": "B1"}, own=False, **seen), ("ask", 'the name has "send"'))
        self.assertEqual(tv.decide("click", {"on": "B1"}, own=True, **{**seen, "element_label": "Next"}), ("allow", ""))

    def test_whose_command_can_stand_as_the_go(self):
        self.settings.update(ALL["do"])
        for via in ("mic", "typed", "handy", "direct"):
            self.assertEqual(tv.steps_that_wait(self.settings, via), (), via)
        others = tuple(kind for kind in tv.STEPS if kind != "own")       # that row counts once the owner added a word
        for via in ("mcp", "api", "page", "bench", "ask", ""):
            self.assertEqual(tv.steps_that_wait(self.settings, via), others, via)
        for person, waits in ((True, ()), (False, others)):              # a coding agent can run lurch.py too
            with mock.patch.object(tv.sys, "stdin", mock.Mock(isatty=lambda: person)):
                self.assertEqual(tv.steps_that_wait(self.settings, "terminal"), waits)
        with mock.patch.object(tv.sys, "stdin", None):
            self.assertEqual(tv.steps_that_wait(self.settings, "terminal"), others)
        self.settings.update({"auto_mode": False})
        self.assertEqual(tv.steps_that_wait(self.settings, "mic"), others)
        self.settings.update({"stop_words": ["send", "launch"]})
        self.assertIn("own", tv.steps_that_wait(self.settings, "mic"))

    def test_a_row_takes_only_its_3_choices(self):
        self.assertTrue(self.settings.update({"step_pay": "never"}))
        self.assertEqual(self.settings["step_pay"], "word")
        for odd in ("never", None, ["do"], True):
            self.settings.path.write_text(json.dumps({"step_pay": odd}))
            self.assertEqual(tv.Settings(self.settings.path)["step_pay"], "word")
        self.settings.update({"step_pay": "ask"})
        self.assertEqual(tv.Settings(self.settings.path)["step_pay"], "ask")


# 1 or more steps of each kind, each of which is that kind and no other: (tool, app, name of the element, its role,
# what the keyboard is on, what the page could do, arguments)
def step(tool, front=BRAVE, label=None, role="button", focus=None, risks=frozenset(), **args):
    return tool, dict(front_app=front, element_label=label, element_role=role, focus=focus, risks=risks), args


KINDS = {
    "search": (step("press", focus="search", key="return"), step("press", "Slack", focus="search", key="return"),
               step("type_text", focus="search", text="bread", press_return=True), step("click", label="Search"),
               step("click", label="Submit search")),
    "message": (step("click", label="Send"), step("click", label="Resend"), step("click", label="Reply"),
                step("press", "Messages", key="return"), step("press", "Slack", focus="field", key="return"),
                step("hotkey", "Mail", keys="cmd,shift,d"), step("menu_click", "Mail", path="Message > Send")),
    "post": (step("click", label="Post"), step("click", label="Publish"), step("menu_click", path="File > Publish")),
    "form": (step("click", label="Submit"), step("click", label="Apply now"), step("press", focus="field", key="return"),
             step("type_text", focus="field", text="Ann Lee", press_return=True)),
    "invite": (step("click", label="Invite Jane Doe to connect"), step("click", label="Connect")),
    "agree": (step("click", label="Sign in"), step("click", label="Confirm")),
    "book": (step("click", label="Book"), step("click", label="Reserve a table")),
    "pay": tuple(step("click", label=label) for label in ("Pay $20", "Buy now", "Place order", "Checkout", "Transfer",
                                                          "Donate", "Subscribe")),
    "delete": (*(step("click", label=label) for label in ("Delete", "Remove", "Move to Trash", "Erase", "Unsubscribe")),
               step("press", "Mail", key="delete"), step("hotkey", "Finder", keys="cmd,delete")),
    "quit": (step("click", "Notes", label="Quit"), step("hotkey", "Notes", keys="cmd,q"),
             step("menu_click", "Notes", path="Notes > Quit Notes")),
    "restart": (step("click", label="Log out"), step("click", "Finder", label="Restart"),
                step("menu_click", "Finder", path="Apple > Shut Down..."), step("hotkey", "Notes", keys="cmd,shift,q"),
                step("hotkey", "Notes", keys="cmd,ctrl,q")),
    "own": (step("click", label="Launch"),),
}


class EveryRowTests(unittest.TestCase):
    """Every row with every choice, in the code that decides."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.settings = tv.Settings(Path(folder) / "settings.json")
        self.settings.update({"stop_words": [*tv.DEFAULT_STOP_WORDS, "launch"]})

    def held(self, step, own=True):
        """"do", "ask" or "word": what happens with a step."""
        tool, seen, args = step
        held, _ = tv.held_for_go(tool, args, settings=self.settings, own=own, **seen)
        return "word" if any(one.word for one in held) else "ask" if held else "do"

    def test_each_choice_of_each_row_changes_its_own_steps_and_no_other(self):
        self.assertEqual(set(KINDS), set(tv.STEPS))
        for kind in KINDS:
            for choice in tv.STEP_CHOICES:
                for rest in tv.STEP_CHOICES:
                    self.settings.update({**ALL[rest], f"step_{kind}": choice})
                    for other, steps in KINDS.items():
                        for one in steps:
                            self.assertEqual(self.held(one), choice if other == kind else rest, (kind, choice, rest, one))

    def test_do_it_never_covers_a_task_that_someone_else_gave(self):
        for kind, steps in KINDS.items():
            start = tv.STEPS[kind].start
            for choice, want in (("do", "ask" if start == "do" else start), ("ask", "ask"), ("word", "word")):
                self.settings.update(ALL[choice])
                for one in steps:
                    self.assertEqual(self.held(one, own=False), want, (kind, choice, one))

    def test_with_auto_mode_off_do_it_doesnt_count(self):
        self.settings.update({**ALL["do"], "auto_mode": False})
        for kind, steps in KINDS.items():
            for one in steps:
                self.assertEqual(self.held(one), "word" if tv.STEPS[kind].start == "word" else "ask", one)

    def test_what_a_new_copy_does(self):
        start = {kind: tv.DEFAULTS[f"step_{kind}"] for kind in tv.STEPS}
        self.assertEqual(start, {"search": "do", "message": "ask", "post": "ask", "form": "ask", "invite": "ask",
                                 "agree": "ask", "book": "ask", "pay": "word", "delete": "word", "quit": "ask",
                                 "restart": "word", "own": "ask"})
        self.assertEqual(sorted(tv.DEFAULT_STOP_WORDS), sorted(w for step in tv.STEPS.values() for w in step.words
                                                               if w not in tv.ALWAYS_STOP_WORDS))

    def test_the_strictest_row_wins_when_a_step_is_of_2_kinds(self):
        self.settings.update({**ALL["do"], "step_pay": "word"})
        self.assertEqual(self.held(step("click", label="Submit payment")), "word")
        self.settings.update({"step_pay": "do", "step_form": "ask"})
        self.assertEqual(self.held(step("click", label="Submit payment")), "ask")

    def test_a_reply_or_a_connect_in_an_app_is_no_message(self):
        for label in ("Reply", "Connect"):                 # in Mail, Reply opens a draft
            self.assertEqual(self.held(step("click", "Mail", label=label)), "do")
        self.assertEqual(self.held(step("click", label="Reply to all of these reviews")), "do")

    def test_which_fields_are_for_searching(self):
        for role, name in (("search text field", ""), ("combo box", "Search"), ("text field", "Search Amazon"),
                           ("text field", "Search Mail"), ("text field", "Address and search bar"),
                           ("AXTextField", "Search products and brands"), ("text field", "YouTube search bar")):
            self.assertEqual(tv.field_kind(role, name), "search", (role, name))
        for role, name in (("text field", "Message #job-search"), ("text entry area", "Reply to the search team"),
                           ("text field", "Email"), ("text field", "Research topic"), ("text field", ""),
                           ("text field", "What are you looking for in a flat?")):
            self.assertEqual(tv.field_kind(role, name), "field", (role, name))
        self.assertEqual(tv.field_kind("search", "Site search"), "other")          # the part of a page around it
        self.assertEqual(tv.field_kind("secure text field", "Search"), "secret")


class CarryOverTests(unittest.TestCase):
    """The 2 settings that the table replaced, `ask_before` and `go_word`, as saved by an older copy of Lurch."""

    SENDING = ("message", "post", "form", "invite")

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.path = Path(folder) / "settings.json"

    def older(self, sealed, **file):
        """The settings and the record of what the owner agreed to, as an older copy left them. `file` is what somebody
        wrote into the settings file after that. Returns the settings as this copy reads them."""
        plain = {key: tv.DEFAULTS[key] for key in tv.SAFETY_KEYS if key not in tv._STEP_KEYS}
        self.path.write_text(json.dumps({**plain, "notify": False, **sealed, **file}))
        body = json.dumps({**plain, **sealed}, indent=2) + "\n"
        mark = tv.Settings(self.path)._seal_mark
        tv._write_private(self.path.with_suffix(".seal"), lambda inode: f"{mark(inode, body)}\n{body}")
        return tv.Settings(self.path)

    def rows(self, settings):
        return {kind: settings[f"step_{kind}"] for kind in tv.STEPS}

    def test_each_older_value(self):
        start = {kind: step.start for kind, step in tv.STEPS.items()}
        for level, does in (("sending", ()), ("paying", self.SENDING), ("nothing", tuple(tv.STEPS))):
            for word in (True, False, None):
                saved = {"ask_before": level, **({} if word is None else {"go_word": word})}
                want = {**start, **({k: "ask" for k, v in start.items() if v == "word"} if word is False else {}),
                        **{kind: "do" for kind in does}}
                got = tv.carry_over(saved)
                self.assertEqual(got, {f"step_{kind}": choice for kind, choice in want.items()}, saved)

    def test_what_the_owner_had_chosen_comes_along_with_no_card(self):
        for level in ("sending", "paying", "nothing"):
            for word in (True, False):
                saved = {"ask_before": level, "go_word": word}
                settings = self.older(saved)
                want = {key[5:]: choice for key, choice in tv.carry_over(saved).items()}
                self.assertEqual((self.rows(settings), settings.pending), (want, {}), saved)
                settings.update({"notify": True})                   # saved the new way, and read again
                again = tv.Settings(self.path)
                self.assertEqual((self.rows(again), again.pending), (want, {}), saved)
                self.assertNotIn("ask_before", self.path.read_text() + self.path.with_suffix(".seal").read_text())

    def test_an_older_value_changed_in_the_file_still_takes_a_go(self):
        settings = self.older({"ask_before": "sending", "go_word": True}, ask_before="paying", go_word=False)
        self.assertEqual(self.rows(settings), {kind: step.start for kind, step in tv.STEPS.items()})
        self.assertEqual(settings.pending, {**{f"step_{kind}": "do" for kind in self.SENDING},
                                            "step_pay": "ask", "step_delete": "ask", "step_restart": "ask"})

    def test_an_odd_older_value_counts_as_the_strictest(self):
        for odd in ("never", None, ["nothing"], 3):
            self.assertEqual(tv.carry_over({"ask_before": odd})["step_message"], "ask", odd)

    def test_a_row_that_is_saved_already_wins(self):
        self.assertEqual(tv.carry_over({"ask_before": "nothing", "step_pay": "word"})["step_pay"], "word")
        self.assertEqual(tv.carry_over({"step_pay": "ask", "notify": True}), {"step_pay": "ask", "notify": True})

    def test_a_step_asks_after_the_update_as_it_did_before(self):
        settings = tv.Settings(self.path)
        for level, waits in (("sending", "message post form invite agree book pay delete quit restart"),
                             ("paying", "agree book pay delete quit restart"), ("nothing", "")):
            settings.update(tv.carry_over({"ask_before": level}))
            got = " ".join(kind for kind, steps in KINDS.items() if kind != "own" and all(
                tv.held_for_go(tool, args, settings=settings, own=True, **seen)[0] for tool, seen, args in steps))
            self.assertEqual(got, waits, level)


class EngineTests(Base):
    """Whole commands on the dry-run screen, with a browser in front."""

    def setUp(self):
        super().setUp()
        self.backend.app = BRAVE
        self.page(BOX, button("Send"))
        self.asked = self.auto_answer("cancel")

    def page(self, *elements):
        self.backend.elements = lambda: [dict(e) for e in elements]

    def do(self, level, *steps, via="mic", text="put these 2 questions to the test chat"):
        """Run the steps at a level. Returns the questions on the cards, all of them answered No."""
        self.settings.update(LEVELS[level])
        self.backend.calls.clear()
        self.asked.clear()
        self.model.script = [call("see"), *steps, say("Done.")]
        self.engine.start(text, via=via)
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["asks"], len(self.asked))
        return [question(card) for card in self.asked]

    ASK = (call("click", on="T1", label="Message Test Chat"),
           call("type_text", text="What is the capital of Peru?", press_return=True),
           call("click", on="B1", label="Send"))
    TYPE = 'Type "What is the capital of Peru?" and press Return in Brave Browser? That can submit the form.'
    SEND = 'Click "Send" in Brave Browser?'

    def outcomes(self, count):
        return [line["outcome"] for line in self.log_lines()[-count:]]

    def test_the_owners_command_is_the_go_for_sending(self):
        for level in ("paying", "nothing"):
            self.assertEqual(self.do(level, *self.ASK), [], level)
            self.assertEqual([tool for tool, _ in self.backend.calls], ["click", "type_text", "click"])
            self.assertEqual(self.outcomes(3), ["done", "done on your command", "done on your command"])

    def test_at_the_default_both_steps_show_a_card(self):
        self.assertEqual(self.do("sending", *self.ASK), [self.TYPE, self.SEND])
        self.assertEqual([tool for tool, _ in self.backend.calls], ["click"])

    def test_an_outside_agent_waits_at_every_level(self):
        for level in LEVELS:
            self.settings.update(LEVELS[level])
            self.asked.clear()
            run = self.engine.mcp_session("codex")
            self.engine.tools.execute(run, "see", {})
            for name, args in (("click", {"on": "T1"}), ("type_text", {"text": "x", "press_return": True}),
                               ("click", {"on": "B1"})):
                self.engine.tools.execute(run, name, args)
            self.assertEqual(len(self.asked), 2, level)
            self.engine.mcp_end(run.id)

    def test_no_level_takes_a_card_from_an_outside_agent(self):
        self.settings.update({"always_ask_apps": ["Xcode"]})
        self.page(BOX, button("Send"), button("Place order", 2), button("Delete", 3), button("Next", 4))
        steps = (("click", {"on": "B1"}), ("click", {"on": "B2"}), ("click", {"on": "B3"}), ("click", {"on": "B4"}),
                 ("press", {"key": "return"}), ("hotkey", {"keys": "cmd,return"}), ("hotkey", {"keys": "cmd,q"}),
                 ("menu_click", {"path": "File > Send"}), ("open_app", {"name": "Xcode"}))
        cards = {}
        for level in LEVELS:
            self.settings.update(LEVELS[level])
            self.asked.clear()
            run = self.engine.mcp_session("codex")
            for name, args in steps:
                self.engine.tools.execute(run, "see", {})
                self.engine.tools.execute(run, name, args)
            cards[level] = [(question(card), bool(card["word"])) for card in self.asked]
            self.engine.mcp_end(run.id)
        self.assertEqual(len(cards["sending"]), 8)               # all but the click on Next
        self.assertEqual(cards["paying"], cards["sending"])
        self.assertEqual(cards["nothing"], cards["sending"])

    def test_a_script_or_another_page_waits_too(self):
        for via in ("api", "page"):
            self.assertEqual(self.do("nothing", *self.ASK, via=via), [self.TYPE, self.SEND], via)

    def test_the_model_hears_that_return_sent_the_text(self):
        typed = call("type_text", text="What is the capital of Peru?", press_return=True)
        for app, sent in ((BRAVE, True), ("Slack", True), ("Notes", False)):
            self.backend.app = app
            self.do("paying", self.ASK[0], typed)
            told = self.last_tool_results()[-1]
            self.assertIn("Return was pressed after the text", told, app)
            self.assertEqual("so it was sent. Don't click Send" in told, sent, app)
            self.assertEqual("A look taken right after Return can still show the text in the field" in told, sent, app)
        self.do("paying", self.ASK[0], call("type_text", text="What is the capital of Peru?"))
        self.assertNotIn("Return was pressed", self.last_tool_results()[-1])

    def test_paying_and_deleting_still_wait_for_the_cards_word(self):
        for label in ("Send payment", "Place order", "Delete"):
            self.page(BOX, button(label))
            self.assertEqual(self.do("paying", call("click", on="B1", label=label)),
                             [f'Click "{label}" in Brave Browser?'])
            self.assertTrue(self.asked[0]["word"], label)
            self.assertEqual(self.backend.calls, [])
            self.assertEqual(self.do("nothing", call("click", on="B1", label=label)), [])
            self.assertEqual(self.outcomes(1), ["done on your command"])

    def test_a_click_on_what_has_no_name_goes_ahead_at_every_level(self):
        self.page(BOX, button(""), button("button", 2))
        for level in LEVELS:
            for on in ("B1", "B2"):
                self.assertEqual(self.do(level, call("click", on=on)), [], (level, on))
                self.assertEqual([tool for tool, _ in self.backend.calls], ["click"])
                self.assertEqual(self.outcomes(1), ["done"])

    def test_what_macos_says_is_there_decides_when_the_look_has_no_name(self):
        self.page(BOX, {**button(""), "frame": [100, 100, 40, 40]})
        for name, levels in (("Send", ("sending",)), ("Pay now", ("sending", "paying")),
                             ("Delete", ("sending", "paying")), ("Next", ())):
            asked_at = []
            self.backend.names_at = lambda point: (asked_at.append(point),
                                                   [{**button(name), "frame": [100, 100, 40, 40]}])[1]
            for level in LEVELS:
                self.assertEqual(self.do(level, call("click", on="B1")),
                                 [f'Click "{name}" in Brave Browser?'] if level in levels else [], (name, level))
            self.assertEqual(set(asked_at), {(120, 120)})

    def test_the_models_own_word_for_it_still_counts(self):
        self.page(BOX, button(""))
        self.assertEqual(self.do("paying", call("click", on="B1", label="Delete")),
                         ['Click an unnamed button in Brave Browser, which the model calls "Delete"? I can\'t read its name.'])

    def test_the_name_of_a_tall_part_of_a_page_isnt_the_name_of_an_empty_spot(self):
        self.page(BOX, {**button("", role="group"), "frame": [100, 100, 500, 40]})
        around = {"id": "at1", "role": "group", "label": "Timeline of posts", "value": "", "frame": [100, 0, 600, 900]}
        self.backend.names_at = lambda point: [around]
        self.assertEqual(self.do("sending", call("click", on="B1")), [])
        self.backend.names_at = lambda point: [{**around, "label": "Delete", "frame": [320, 100, 60, 40]}]      # but a small one is
        self.assertEqual(self.do("sending", call("click", on="B1")), ['Click "Delete" in Brave Browser?'])

    def test_an_outside_agent_waits_for_what_has_no_name_and_macos_isnt_asked(self):
        self.page(BOX, button(""))
        self.backend.names_at = lambda point: self.fail("the look's own answer stands")
        for level in LEVELS:
            self.settings.update(LEVELS[level])
            self.asked.clear()
            run = self.engine.mcp_session("codex")
            self.engine.tools.execute(run, "see", {})
            self.engine.tools.execute(run, "click", {"on": "B1"})
            self.assertEqual([question(c) for c in self.asked], ["Click an unnamed button in Brave Browser? I can't read its name."])
            self.assertTrue(self.asked[0]["word"])
            self.engine.mcp_end(run.id)
        self.assertEqual(self.backend.calls, [])

    def test_with_auto_mode_off_it_waits_like_every_step(self):
        self.page(BOX, button(""))
        self.settings.update({"auto_mode": False})
        self.assertEqual(len(self.do("nothing", call("click", on="B1"))), 1)

    def test_return_on_a_checkout_page_waits(self):
        for more in (CARD, button("Place order")):
            self.page(BOX, more)
            self.assertEqual(self.do("paying", *self.ASK[:2]), [
                'Type "What is the capital of Peru?" and press Return in Brave Browser? That can submit the form, and '
                "this page has a card field or a button for paying."])
            self.assertTrue(self.asked[0]["word"])

    def test_return_in_a_window_nobody_could_read_waits(self):
        self.page()
        self.assertEqual(self.do("paying", call("press", key="return")),
                         ["Press Return in Brave Browser? That can submit the form."])

    def test_the_always_ask_apps_still_ask_at_nothing_and_say_what_is_at_stake(self):
        self.settings.update({"always_ask_apps": ["Xcode"]})
        self.backend.app = "Xcode"
        self.assertEqual(self.do("nothing", call("press", key="return")),
                         ["Press Return in Xcode? That can run a command."])

    def test_a_password_field_still_gets_nothing(self):
        self.page({**BOX, "role": "secure text field", "label": "Password"})
        self.do("nothing", call("click", on="T1", label="Password"), call("type_text", text="hunter2"))
        self.assertEqual([tool for tool, _ in self.backend.calls], ["click"])

    def test_with_auto_mode_off_every_step_asks(self):
        self.settings.update({"auto_mode": False})
        self.assertEqual(len(self.do("nothing", call("click", on="T1", label="Message Test Chat"))), 1)

    def test_a_plain_command_counts_as_the_owners_too(self):
        self.settings.update({"quick_commands": True})
        self.assertEqual(self.do("paying", text="click Send", via="typed"), [])
        self.assertEqual(self.outcomes(1), ["done on your command"])


class SpokenGoTests(Base):
    """Every card is answered by voice. One for a step that pays, deletes or could shows a word, and needs it."""

    def setUp(self):
        super().setUp()
        self.backend.app = BRAVE
        self.settings.update({**LEVELS["paying"], "notify": True})

    def card(self, *steps, via="mic", text="do it for me", look=(BOX, button("Delete"))):
        """Run the steps up to the card."""
        self.backend.elements = lambda: [dict(e) for e in look]
        self.backend.calls.clear()
        self.model.script = [call("see"), *steps, say("Done.")]
        self.engine.start(text, via=via)
        return self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="the card")

    def delete(self, **more):
        return self.card(call("click", on="B1", label="Delete"), **more)

    def hear(self, words, via="mic"):
        return self.engine.start(words, via=via)

    def done(self):
        self.wait_done()
        return [tool for tool, _ in self.backend.calls]

    # what each kind of card is about, and whether it shows a word
    CARDS = (
        ("Click \"Send\"", False, BRAVE, "sending", [call("click", on="B1", label="Send")], button("Send")),
        ("Click \"Book\"", False, BRAVE, "paying", [call("click", on="B1", label="Book")], button("Book")),
        ("Press cmd+q", False, "Notes", "paying", [call("hotkey", keys="cmd,q")], button("x")),
        ("Click \"Pay $20\"", True, BRAVE, "paying", [call("click", on="B1", label="Pay $20")], button("Pay $20")),
        ("Click \"Delete\"", True, BRAVE, "paying", [call("click", on="B1", label="Delete")], button("Delete")),
        ("Press Delete", True, "Mail", "paying", [call("press", key="delete")], button("x")),
        ("Press Return", True, BRAVE, "paying", [call("press", key="return")], CARD),
        ("Press Return", True, "Xcode", "nothing", [call("press", key="return")], button("x")),
        ("Press cmd+space", True, "Notes", "nothing", [call("hotkey", keys="cmd,space")], button("x")),
        ("Open System Settings", False, BRAVE, "nothing", [call("open_app", name="System Settings")], button("x")))

    def test_every_kind_of_card_is_answered_by_voice(self):
        for words, guarded, app, level, steps, thing in self.CARDS:
            for via in ("mic", "typed", "handy"):
                self.backend.app = app
                self.settings.update(LEVELS[level])
                card = self.card(*steps, look=(BOX, thing))
                self.assertIn(words, question(card))
                self.assertEqual(bool(card["word"]), guarded, words)
                answer = self.hear(f"Go {card['word']}." if guarded else "Go.", via=via)
                self.assertEqual((answer.get("answered"), answer.get("reply")), (card["id"], "go"), words)
                self.assertEqual(len(self.done()), 1, words)

    def test_the_card_about_too_many_steps_takes_a_plain_go(self):
        self.settings.update({"max_actions": 1})
        card = self.card(call("click", on="T1"), call("click", on="T1"))
        self.assertEqual((question(card), card["word"]), ("1 actions so far on this command. The last step showed nothing new. Go on?", None))
        self.assertEqual(self.hear("yes")["reply"], "go")
        self.assertEqual(len(self.done()), 2)

    def test_the_word_and_a_yes_in_any_order(self):
        for said in ("Go {}", "go, {}!", "Yes, {}.", "{} go", "go ahead {} please", "hey Lurch, go {}", "do it, {}"):
            card = self.delete()
            self.assertEqual(self.hear(said.format(card["word"].capitalize())).get("reply"), "go", said)
            self.assertEqual(self.done(), ["click"], said)

    def test_a_yes_without_the_word_or_with_another_one_is_no_go(self):
        card = self.delete()
        other = next(word for word in tv.GO_WORDS if word != card["word"])
        for said in ("go", "yes", "go ahead", "yes please", "send it", f"go {other}", f"Yes, {other}.", card["word"], f"go {card['word']}s"):
            self.assertEqual(self.hear(said), {"needs_word": card["id"], "run_id": card["run_id"]}, said)
        shown = self.cards("confirm")[0]
        self.assertEqual((shown["word"], shown["missed"], shown["waiting"]), (card["word"], True, True))
        self.assertEqual(self.hub.state()["status"], "Say go and the word on the card")
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.hear("no")["reply"], "cancel")
        self.assertEqual(self.done(), [])
        self.assertEqual(self.hub.run.joined, 0)                         # no model read any of it

    def test_a_no_never_needs_the_word(self):
        for said in ("no", "nope", "cancel", "No {}", "no, change the name first", "go {} but change the name first"):
            card = self.delete()
            self.assertEqual(self.hear(said.format(card["word"])).get("reply"), "cancel", said)
            self.assertEqual(self.done(), [], said)

    def test_a_go_that_began_before_the_card_doesnt_count(self):
        card = self.delete()
        self.engine.start(f"go {card['word']}", via="mic", spoken_at=card["ts"] - 1)
        self.assertTrue(self.cards("confirm")[0]["waiting"])
        self.assertNotIn(card["word"], json.dumps(self.hub.run.added))
        self.hear("no")
        self.done()

    def test_the_word_is_in_no_models_input_and_in_nothing_spoken_or_written(self):
        said = []
        self.settings.update({"speak": "all"})
        self.engine.speaker.say = said.append
        for reply in ("go {}", "please also open the {} notes afterwards", "maybe {}"):
            self.model.requests.clear()
            card = self.delete()
            word = card["word"]
            self.hear(reply.format(word))
            self.hear(f"go {word}") if self.cards("confirm") else None
            self.done()
            self.hear(f"go {word}")                                      # and once more, too late
            self.wait_done()
            told = json.dumps([self.model.requests, said, self.backend.notified, self.log_lines(), self.run_lines()])
            self.assertNotIn(word, told.lower(), reply)
            self.assertIn("Delete", told)
        self.assertIn("Say go and the word on the card, or say no.", said[0])

    def test_the_words(self):
        self.assertEqual(len(set(tv.GO_WORDS)), len(tv.GO_WORDS))
        self.assertGreaterEqual(len(tv.GO_WORDS), 50)
        spoken = {word for phrase in (*tv.SPOKEN_GO, *tv.SPOKEN_NO, *tv.SPOKEN_STOP, *tv.SPOKEN_RESUME) for word in phrase.split()}
        for word in tv.GO_WORDS:
            self.assertRegex(word, r"^[a-z]{5,7}$")
            self.assertNotIn(word, spoken)
            self.assertIsNone(tv.stop_word_in(word, [*tv.DEFAULT_STOP_WORDS, *tv.STRICT_WORDS]))
            self.assertNotEqual(tv.pick_go_word(" ".join(w for w in tv.GO_WORDS if w != word)), "")
            self.assertEqual(tv.pick_go_word(" ".join(w for w in tv.GO_WORDS if w != word)), word)

    def test_a_word_that_the_task_or_the_last_cards_had_is_never_picked(self):
        most = " ".join(tv.GO_WORDS[3:])
        seen = []
        for _ in range(3):
            card = self.delete(text=f"delete the note about the {most}")
            seen.append(card["word"])
            self.hear("no")
            self.done()
        self.assertEqual(sorted(seen), sorted(tv.GO_WORDS[:3]))

    def test_with_ask_me_a_plain_go_answers_a_card_about_deleting(self):
        self.settings.update({"step_delete": "ask"})
        card = self.delete()
        self.assertIsNone(card["word"])
        self.assertEqual(self.hear("go")["reply"], "go")
        self.assertEqual(self.done(), ["click"])

    def test_with_the_word_a_card_about_sending_needs_it_too(self):
        self.settings.update({"step_message": "word"})
        card = self.card(call("click", on="B1", label="Send"), look=(BOX, button("Send")))
        self.assertIn("needs_word", self.hear("go"))
        self.assertEqual(self.hear(f"go {card['word']}")["reply"], "go")
        self.assertEqual(self.done(), ["click"])

    def test_with_spoken_answers_off_the_word_counts_for_nothing_and_stays_out_of_the_model(self):
        self.settings.update({"voice_confirm": False})
        card = self.delete()
        with self.assertRaises(tv.Busy):
            self.hear(f"go {card['word']}")
        self.assertTrue(self.hub.answer(card["id"], "cancel"))
        self.assertEqual(self.done(), [])

    def test_what_the_bubble_hears_in_2_pieces_is_1_answer(self):
        card = self.delete()
        word = card["word"].capitalize()
        self.assertEqual(self.engine.hearing("Go."), {"heard": "Go.", "unfinished": True, "now": False})
        self.assertEqual(self.engine.hearing(f"{word}.", "Go."), {"heard": f"Go. {word}.", "unfinished": False, "now": True})
        self.assertTrue(self.engine.hearing(f"Go {word}.", "and then open")["now"])
        self.assertTrue(self.engine.hearing("No.")["now"])
        self.assertEqual(self.hear(f"Go. {word}.")["reply"], "go")
        self.done()

    def test_an_outside_agents_card_is_answered_by_voice_too(self):
        self.backend.elements = lambda: [dict(BOX), button("")]
        run = self.engine.mcp_session("codex")
        self.engine.tools.execute(run, "see", {})
        out = []

        def step():
            run.in_tool += 1
            out.append(self.engine.tools.execute(run, "click", {"on": "B1"}))
            run.in_tool -= 1
        worker = threading.Thread(target=step, daemon=True)
        worker.start()
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="the card")
        self.assertIn("needs_word", self.hear("go"))
        self.assertEqual(self.hear(f"go {card['word']}")["reply"], "go")
        worker.join(5)
        self.assertNotIn(card["word"], json.dumps(out, default=str))
        self.assertEqual([tool for tool, _ in self.backend.calls], ["click"])
        self.engine.mcp_end(run.id)


class WhoCanChangeItTests(Base):
    def test_no_tool_reaches_a_setting_and_its_own_safety_page_is_off_limits(self):
        self.settings.update(LEVELS["nothing"])
        self.backend.app = "Safari"
        self.backend.window = tv.OWN_NAME
        self.backend.elements = lambda: [button("Quit an app: Do it", role="radio button"),
                                         button("Auto mode", 2, "checkbox")]
        self.model.script = [call("see"), call("click", on="B1", label="Quit an app: Do it"),
                             call("click", x=5, y=5), call("press", key="down"), call("type_text", text="n"),
                             call("change_settings", step_quit="do"), say("ok")]
        self.engine.start("change your safety setting", via="mic")
        self.wait_done()
        results = self.last_tool_results()
        self.assertEqual(results[:5], [tv.OWN_WINDOW_TEXT] * 5)
        self.assertIn("There is no tool called change_settings", results[5])
        self.assertEqual(self.backend.calls, [])

    def test_its_safety_page_in_a_pane_of_another_app_is_off_limits_too(self):
        self.settings.update(LEVELS["nothing"])
        self.backend.app = "Claude"
        self.backend.elements = lambda: [button(f"{tv.APP_NAME} controls", 1, "group"),
                                         button(f"{tv.APP_NAME} messages", 2, "group"),
                                         button("Quit an app: Do it", 3, "radio button")]
        told = tv.own_page_text("Claude", self.settings["browser_apps"])
        self.assertNotEqual(told, tv.OWN_WINDOW_TEXT)
        self.model.script = [call("see"), call("click", on="B3", label="Quit an app: Do it"), call("click", x=5, y=5),
                             call("press", key="down"), call("type_text", text="n", press_return=True), say("ok")]
        self.engine.start("open the Claude app", via="mic")
        self.wait_done()
        self.assertEqual(self.last_tool_results(), [told] * 5)
        self.assertEqual(self.backend.calls, [])

    def test_only_its_own_page_may_change_it(self):
        def post(token=True, **headers):
            self.settings.update({"step_pay": "word"})
            status, text, _ = self.http("POST", "/voice/settings", {"step_pay": "do", "notify": False},
                                        headers=headers, token=token)
            return status, self.settings["step_pay"], text
        self.assertEqual(post(Origin=self.engine.base_url)[:2], (200, "do"))
        self.assertEqual(post()[:2], (200, "do"))                        # no page behind it: a program of the owner's
        status, choice, text = post(Origin="http://localhost:3000")      # a page that was given the token
        self.assertEqual((status, choice), (400, "word"))
        self.assertIn("own window", text)
        self.assertFalse(self.settings["notify"])                        # the rest of what it sent still counts
        self.assertEqual(post(Origin="https://example.com")[:2], (403, "word"))
        self.assertEqual(post(token=False)[:2], (403, "word"))

    def test_another_page_can_loosen_no_row(self):
        for kind in tv.STEPS:
            for kept, wanted in (("word", "ask"), ("word", "do"), ("ask", "do")):
                self.settings.update({f"step_{kind}": kept})
                status, _, _ = self.http("POST", "/voice/settings", {f"step_{kind}": wanted},
                                         headers={"Origin": "http://localhost:3000"})
                self.assertEqual((status, self.settings[f"step_{kind}"]), (400, kept), (kind, wanted))


class PromptTests(Base):
    def test_the_model_is_told_what_waits(self):
        def lines(waits):
            prompt = tv.system_prompt(waits)
            self.assertNotIn("{", prompt)
            self.assertIn("Use that or the Send button, never both", prompt)
            self.assertIn("If a step is refused, do not try it another way.", prompt)
            self.assertIn('Lurch\'s settings, under Safety, "Which steps ask you first"', prompt)      # the owner's to change
            self.assertIn("Never open or change those settings yourself", prompt)
            return next((line for line in prompt.splitlines() if "without asking first" in line), ""), \
                next(line for line in prompt.splitlines() if "held for the owner's yes:" in line)
        for kind, one in tv.STEPS.items():
            does, waits = lines((kind,))
            self.assertIn(one.doing, waits)
            self.assertNotIn(one.doing, does)
            for other, more in tv.STEPS.items():
                if other not in (kind, "own"):
                    self.assertIn(more.doing, does)
                    self.assertNotIn(more.doing, waits)
        self.assertIn("System Settings", lines(())[1])                    # some steps wait whatever the rows say
        self.assertEqual(lines(tuple(tv.STEPS))[0], "")

    def test_the_words_of_a_new_copy(self):
        self.assertEqual(tv.SYSTEM_PROMPT, tv.system_prompt(tv.steps_that_wait(self.settings, "mic")))
        self.assertIn("do them without asking first: searching. Do only what they asked for.", tv.SYSTEM_PROMPT)

    def test_each_model_gets_the_words_for_its_run(self):
        self.settings.update(LEVELS["paying"])
        for via, form in (("mic", False), ("page", True)):
            self.model.requests.clear()
            self.engine.start("hello there", via=via)
            self.wait_done()
            waits = tv.steps_that_wait(self.settings, via)
            self.assertEqual("form" in waits, form, via)
            self.assertEqual(self.model.requests[0]["messages"][0]["content"], tv.system_prompt(waits))
            args = tv.ClaudeCodeRunner(self.engine).command(self.hub.run, True, None)
            self.assertEqual(args[args.index("--system-prompt") + 1], tv.system_prompt(waits))

    def test_a_program_started_ahead_is_only_for_a_run_with_the_same_words(self):
        runner = tv.ClaudeCodeRunner(self.engine)
        with mock.patch.object(self.engine, "take_ahead", return_value=None) as take, \
                mock.patch.object(runner, "spawn", side_effect=FileNotFoundError):
            for rows, via, taken in ((LEVELS["paying"], "mic", 1), (LEVELS["paying"], "api", 0),
                                     (LEVELS["sending"], "api", 0), (ALL["ask"], "api", 1)):       # 0: its searches wait
                self.settings.update(rows)
                take.reset_mock()
                with self.assertRaises(tv.RunError):
                    runner.run(tv.Run("hi", via, "Claude", self.settings))
                self.assertEqual(take.call_count, taken, (rows, via))


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class SafetyPageTests(Base):
    def test_the_safety_tab(self):
        shutil.copy(HERE / "web" / "settings_page.test.mjs", Path(WEB) / "settings_page.test.mjs")
        proc = subprocess.run(["node", "settings_page.test.mjs", self.engine.base_url, "stepsTable", ""], cwd=WEB,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("settings page: all checks passed", proc.stdout)
        self.assertEqual([self.settings[f"step_{kind}"] for kind in ("message", "pay", "delete")], ["word", "do", "ask"])


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class ChatPageTests(unittest.TestCase):
    """The same task on a chat page, with the real clicking, typing and reading of the screen."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.settings = tv.Settings(Path(folder) / "settings.json")
        self.settings.update({"notify": False})
        self.mac = PretendMac(self.settings, Path(folder) / "shots", WEB)
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        self.engine = tv.Engine(settings=self.settings, backend=self.mac, port=0)
        self.asked = []
        self.engine.hub.ask_confirm = lambda run, question, **_: (self.asked.append(question), False)[1]

    def task(self, level, via, page="chat.html"):
        """Type a question with Return, then type another and click Send. Returns what the page was sent."""
        self.settings.update(LEVELS[level])
        self.asked.clear()
        run = self.engine.hub.run = tv.Run("ask the test chat these questions", via, "Claude", self.settings)
        self.mac.browser("reset", url="http://127.0.0.1:36621/" + page)

        def use(tool, **args):
            return self.engine.tools.execute(run, tool, args)["text"]

        def click(name):
            use("click", on=next(key for key, label in run.labels.items() if label == name), label=name)
        use("see")
        click("Message Test Chat")
        use("type_text", text="First question?", press_return=True)
        use("see")
        click("Message Test Chat")
        use("hotkey", keys="cmd,a")
        use("type_text", text="Second question?")
        click("Send")
        return [e["value"] for e in self.mac.browser("events") if e["type"] == "sent"]

    def test_both_questions_are_sent_with_no_card(self):
        self.assertEqual(self.task("paying", "mic"), ["First question?", "Second question?"])
        self.assertEqual(self.asked, [])

    def test_the_default_and_an_outside_agent_get_2_cards(self):
        for level, via in (("sending", "mic"), ("sending", "mcp"), ("paying", "mcp"), ("nothing", "mcp")):
            self.assertEqual(self.task(level, via), [], (level, via))
            self.assertEqual(len(self.asked), 2, (level, via))

    def test_return_waits_when_the_page_also_sells_something(self):
        self.assertEqual(len(self.task("paying", "mic", "chat.html?pay=1")), 1)     # the click on Send went through
        self.assertEqual(len(self.asked), 1)
        self.assertIn("press Return", self.asked[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
