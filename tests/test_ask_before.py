"""Tests for the Safety setting "Ask for a Go before" (`ask_before`).

On 2026-12-23 the owner asked Lurch to put questions to a chat page, and it stopped for a Go at every Return and every
Send. At "paying" and "nothing" the owner's own command is that Go. An outside agent still waits at every level.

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
from test_lurch import Base, call, say  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402

HERE = Path(__file__).resolve().parent
BRAVE = "Brave Browser"
BOX = {"id": "T1", "role": "text entry area", "label": "Message Test Chat", "value": ""}
CARD = {"id": "T2", "role": "text field", "label": "Card number", "value": ""}


def button(label, n=1, role="button"):
    return {"id": f"B{n}", "role": role, "label": label, "value": ""}


class DecideTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.settings = tv.Settings(Path(folder) / "settings.json")

    def asks(self, tool, front=BRAVE, label=None, role="", focus=None, secret=False, pays=False, typed="", **args):
        """The levels at which a step waits for a Go, as one word for each: "sending paying"."""
        return " ".join(level for level in tv.ASK_LEVELS
                        if tv.decide(tool, args, settings=self.settings, front_app=front, element_label=label,
                                     element_role=role, focus=focus, secret_on_screen=secret, pays=pays,
                                     typed_before=typed, level=level)[0] == "ask")

    def click(self, label, **more):
        return self.asks("click", label=label, role="button", on="B1", **more)

    def test_only_sending_is_covered_from_paying_on(self):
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
        self.assertEqual(tv.decide("click", {"on": "B1", "label": "Send payment"}, settings=self.settings,
                                   front_app=BRAVE, element_label="Send", element_role="button", level="paying"),
                         ("ask", 'the name has "payment"'))              # the model's own word for it counts too

    def test_the_owners_own_words_ask_and_a_removed_word_for_paying_does_too(self):
        self.settings.update({"stop_words": ["send", "launch"]})
        self.assertEqual(self.click("Launch"), "sending paying")
        self.assertEqual(self.click("Send and launch"), "sending paying")
        self.assertEqual(self.click("Payment"), "")                      # the owner took it off the list
        self.assertEqual(self.click("Send payment"), "sending paying")   # but a Send that pays is no plain Send

    def test_what_it_cannot_tell_still_asks_at_paying(self):
        self.assertEqual(self.click(""), "sending paying")
        self.assertEqual(self.asks("press", front="Notes", focus="tabbed", key="space"), "sending paying")
        self.assertEqual(self.asks("press", front="Messages", focus="tabbed", key="return"), "sending paying")
        self.assertEqual(self.asks("type_text", front="Notes", secret=True, text="x"), "sending paying")
        self.assertEqual(self.asks("type_text", front="Notes", secret=None, text="x"), "sending paying")
        self.assertEqual(self.asks("hotkey", front="Notes", secret=True, keys="cmd,v"), "sending paying")

    def test_return_in_a_page_that_may_pay_still_asks_at_paying(self):
        for step in ({"tool": "press", "key": "return"}, {"tool": "hotkey", "keys": "cmd,return"},
                     {"tool": "hotkey", "keys": "ctrl,m"},
                     {"tool": "type_text", "focus": "field", "text": "x", "press_return": True},
                     {"tool": "type_text", "focus": "field", "text": "x\n"}):
            self.assertEqual(self.asks(**step, pays=False), "sending", step)
            self.assertEqual(self.asks(**step, pays=True), "sending paying", step)
            self.assertEqual(self.asks(**step, pays=None), "sending paying", step)      # nobody has looked
        self.assertEqual(self.asks("press", focus="search", pays=True, key="return"), "")

    def test_what_may_pay(self):
        self.assertIsNone(tv.may_pay([]))
        self.assertIs(tv.may_pay([BOX, button("Send")]), False)
        self.assertIs(tv.may_pay([BOX, button("Place order")]), True)
        self.assertIs(tv.may_pay([BOX, button("Delete chat", role="link")]), True)
        self.assertIs(tv.may_pay([BOX, CARD]), True)
        self.assertIs(tv.may_pay([BOX, {**BOX, "role": "secure text field", "label": "Password"}]), True)
        self.assertIs(tv.may_pay([BOX, button("Your order has shipped", role="text")]), False)     # only words to read

    def test_what_asks_at_every_level(self):
        every = "sending paying nothing"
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
        self.assertEqual(tv.decide("click", {"on": "B1"}, **seen), ("ask", 'the name has "send"'))
        self.assertEqual(tv.decide("click", {"on": "B1"}, level="paying", **seen), ("allow", 'the name has "send"'))
        self.assertEqual(tv.decide("click", {"on": "B1"}, level="paying", **{**seen, "element_label": "Next"}),
                         ("allow", ""))

    def test_whose_command_can_stand_as_the_go(self):
        self.settings.update({"ask_before": "nothing"})
        for via in ("mic", "typed", "handy", "direct"):
            self.assertEqual(tv.ask_level(self.settings, via), "nothing", via)
        for via in ("mcp", "api", "page", "bench", "ask", ""):
            self.assertEqual(tv.ask_level(self.settings, via), "sending", via)
        for person, level in ((True, "nothing"), (False, "sending")):       # a coding agent can run lurch.py too
            with mock.patch.object(tv.sys, "stdin", mock.Mock(isatty=lambda: person)):
                self.assertEqual(tv.ask_level(self.settings, "terminal"), level)
        with mock.patch.object(tv.sys, "stdin", None):
            self.assertEqual(tv.ask_level(self.settings, "terminal"), "sending")
        self.settings.update({"auto_mode": False})
        self.assertEqual(tv.ask_level(self.settings, "mic"), "sending")

    def test_the_setting(self):
        self.assertEqual(self.settings["ask_before"], "sending")
        self.assertTrue(self.settings.update({"ask_before": "never"}))
        self.assertEqual(self.settings["ask_before"], "sending")
        for odd in ("never", None, ["nothing"], True):
            self.settings.path.write_text(json.dumps({"ask_before": odd}))
            self.assertEqual(tv.Settings(self.settings.path)["ask_before"], "sending")
        self.settings.update({"ask_before": "paying"})
        self.assertEqual(tv.Settings(self.settings.path)["ask_before"], "paying")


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
        self.settings.update({"ask_before": level})
        self.backend.calls.clear()
        self.asked.clear()
        self.model.script = [call("see"), *steps, say("Done.")]
        self.engine.start(text, via=via)
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["asks"], len(self.asked))
        return [card["text"] for card in self.asked]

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
        for level in tv.ASK_LEVELS:
            self.settings.update({"ask_before": level})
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
        for level in tv.ASK_LEVELS:
            self.settings.update({"ask_before": level})
            self.asked.clear()
            run = self.engine.mcp_session("codex")
            for name, args in steps:
                self.engine.tools.execute(run, "see", {})
                self.engine.tools.execute(run, name, args)
            cards[level] = [(card["text"], bool(card["word"])) for card in self.asked]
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
        for level in tv.ASK_LEVELS:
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
            for level in tv.ASK_LEVELS:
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
        for level in tv.ASK_LEVELS:
            self.settings.update({"ask_before": level})
            self.asked.clear()
            run = self.engine.mcp_session("codex")
            self.engine.tools.execute(run, "see", {})
            self.engine.tools.execute(run, "click", {"on": "B1"})
            self.assertEqual([c["text"] for c in self.asked], ["Click an unnamed button in Brave Browser? I can't read its name."])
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
            self.assertEqual(self.do("paying", *self.ASK[:2]), [self.TYPE])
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
        self.settings.update({"ask_before": "paying", "notify": True})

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
                self.settings.update({"ask_before": level})
                card = self.card(*steps, look=(BOX, thing))
                self.assertIn(words, card["text"])
                self.assertEqual(bool(card["word"]), guarded, words)
                answer = self.hear(f"Go {card['word']}." if guarded else "Go.", via=via)
                self.assertEqual((answer.get("answered"), answer.get("reply")), (card["id"], "go"), words)
                self.assertEqual(len(self.done()), 1, words)

    def test_the_card_about_too_many_steps_takes_a_plain_go(self):
        self.settings.update({"max_actions": 1})
        card = self.card(call("click", on="T1"), call("click", on="T1"))
        self.assertEqual((card["text"], card["word"]), ("1 actions so far on this command. The last step showed nothing new. Go on?", None))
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

    def test_switched_off_a_plain_go_answers_every_card(self):
        self.settings.update({"go_word": False})
        card = self.delete()
        self.assertIsNone(card["word"])
        self.assertEqual(self.hear("go")["reply"], "go")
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
        self.settings.update({"ask_before": "nothing"})
        self.backend.app = "Safari"
        self.backend.window = tv.OWN_NAME
        self.backend.elements = lambda: [button("Ask for a Go before", role="pop up button"),
                                         button("Auto mode", 2, "checkbox")]
        self.model.script = [call("see"), call("click", on="B1", label="Ask for a Go before"),
                             call("click", x=5, y=5), call("press", key="down"), call("type_text", text="n"),
                             call("change_settings", ask_before="nothing"), say("ok")]
        self.engine.start("change your safety setting", via="mic")
        self.wait_done()
        results = self.last_tool_results()
        self.assertEqual(results[:5], [tv.OWN_WINDOW_TEXT] * 5)
        self.assertIn("There is no tool called change_settings", results[5])
        self.assertEqual(self.backend.calls, [])

    def test_its_safety_page_in_a_pane_of_another_app_is_off_limits_too(self):
        self.settings.update({"ask_before": "nothing"})
        self.backend.app = "Claude"
        self.backend.elements = lambda: [button(f"{tv.APP_NAME} controls", 1, "group"),
                                         button(f"{tv.APP_NAME} messages", 2, "group"),
                                         button("Ask for a Go before", 3, "pop up button")]
        told = tv.own_page_text("Claude", self.settings["browser_apps"])
        self.assertNotEqual(told, tv.OWN_WINDOW_TEXT)
        self.model.script = [call("see"), call("click", on="B3", label="Ask for a Go before"), call("click", x=5, y=5),
                             call("press", key="down"), call("type_text", text="n", press_return=True), say("ok")]
        self.engine.start("open the Claude app", via="mic")
        self.wait_done()
        self.assertEqual(self.last_tool_results(), [told] * 5)
        self.assertEqual(self.backend.calls, [])

    def test_only_its_own_page_may_change_it(self):
        def post(token=True, **headers):
            self.settings.update({"ask_before": "sending"})
            status, text, _ = self.http("POST", "/voice/settings", {"ask_before": "nothing", "notify": False},
                                        headers=headers, token=token)
            return status, self.settings["ask_before"], text
        self.assertEqual(post(Origin=self.engine.base_url)[:2], (200, "nothing"))
        self.assertEqual(post()[:2], (200, "nothing"))                   # no page behind it: a program of the owner's
        status, level, text = post(Origin="http://localhost:3000")       # a page that was given the token
        self.assertEqual((status, level), (400, "sending"))
        self.assertIn("own window", text)
        self.assertFalse(self.settings["notify"])                        # the rest of what it sent still counts
        self.assertEqual(post(Origin="https://example.com")[:2], (403, "sending"))
        self.assertEqual(post(token=False)[:2], (403, "sending"))


class PromptTests(Base):
    HELD = "Some steps are held for the owner's yes: sending"

    def test_the_model_is_told_what_waits(self):
        prompts = [tv.system_prompt(level) for level in tv.ASK_LEVELS]
        self.assertEqual(prompts[0], tv.SYSTEM_PROMPT)
        self.assertIn(self.HELD, prompts[0])
        for prompt in prompts[1:]:
            self.assertNotIn(self.HELD, prompt)
            self.assertIn("without asking first", prompt)
        self.assertIn("booking, paying, deleting and system settings", prompts[1])
        self.assertIn("Use that or the Send button, never both", prompts[0])
        for prompt in prompts:
            self.assertNotIn("{", prompt)
            self.assertIn("If a step is refused, do not try it another way.", prompt)
            self.assertIn('Lurch\'s settings, under Safety, "Ask for a Go before"', prompt)     # the owner's to change
            self.assertIn("Never open or change those settings yourself", prompt)

    def test_each_model_gets_the_words_for_its_run(self):
        self.settings.update({"ask_before": "paying"})
        for via, level in (("mic", "paying"), ("page", "sending")):
            self.model.requests.clear()
            self.engine.start("hello there", via=via)
            self.wait_done()
            self.assertEqual(self.model.requests[0]["messages"][0]["content"], tv.system_prompt(level))
            args = tv.ClaudeCodeRunner(self.engine).command(self.hub.run, True, None)
            self.assertEqual(args[args.index("--system-prompt") + 1], tv.system_prompt(level))

    def test_a_program_started_ahead_is_only_for_a_run_with_the_same_words(self):
        runner = tv.ClaudeCodeRunner(self.engine)
        with mock.patch.object(self.engine, "take_ahead", return_value=None) as take, \
                mock.patch.object(runner, "spawn", side_effect=FileNotFoundError):
            for level, via, taken in (("paying", "mic", 1), ("paying", "api", 0), ("sending", "api", 1)):
                self.settings.update({"ask_before": level})
                take.reset_mock()
                with self.assertRaises(tv.RunError):
                    runner.run(tv.Run("hi", via, "Claude", self.settings))
                self.assertEqual(take.call_count, taken, (level, via))


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class SafetyPageTests(Base):
    def test_the_safety_tab(self):
        shutil.copy(HERE / "web" / "settings_page.test.mjs", Path(WEB) / "settings_page.test.mjs")
        proc = subprocess.run(["node", "settings_page.test.mjs", self.engine.base_url, "askBefore", ""], cwd=WEB,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("settings page: all checks passed", proc.stdout)
        self.assertEqual(self.settings["ask_before"], "nothing")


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
        self.settings.update({"ask_before": level})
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
