"""Tests for invitations: LinkedIn's Connect button can send a request to a person with 1 click.

On 2026-12-22 the owner told Lurch to "send connection requests to these people". The button there is called
"Invite Jane Doe to connect", and no word in that name made it wait for the owner's Go.

Run everything with:  python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import call, say, question  # noqa: E402
from test_review3 import Gate  # noqa: E402

INVITE, PLAIN, SEND = "Invite Jane Doe to connect", "Send without a note", "Send"


class Invitations(Gate):
    def setUp(self):
        super().setUp()
        self.backend.app = "Brave Browser"
        self.backend.elements = lambda: [
            {"id": f"B{n}", "role": "button", "label": label, "value": ""}
            for n, label in enumerate((INVITE, PLAIN, SEND, "Next", "Invite Ann Lee to connect"), 1)]
        self.asked = []

    def go_for_each(self, *steps):
        """Run these clicks, say Go to every card, and return the cards' questions."""
        self.model.script = [call("see"), *steps, say("Done.")]
        self.engine.start("send the requests", via="mic")
        seen = set()
        while not self.hub.run.finished:
            for card in self.cards("confirm"):
                if card["waiting"] and card["id"] not in seen:
                    seen.add(card["id"])
                    self.asked.append(question(card))
                    self.hub.answer(card["id"], "go")
            tv.time.sleep(0.02)
        self.wait_done()
        return self.asked

    def test_which_buttons_wait(self):
        for label, front, want in ((INVITE, "Brave Browser", "ask"), ("Invite", "Slack", "ask"),
                                   ("Connect", "Google Chrome", "ask"), ("connect ", "Safari", "ask"),
                                   ("Connect", "Notes", "allow"), ("Connect to a server", "Safari", "allow"),
                                   ("Invitations", "Safari", "allow"), ("Next", "Safari", "allow")):
            self.assertEqual(self.decide("click", front=front, label=label, role="button", on="B1"), want, (label, front))

    def test_a_saved_word_list_without_it_still_asks(self):
        self.settings.update({"stop_words": ["send"]})
        self.assertEqual(tv.decide("click", {"on": "B1", "label": INVITE}, settings=self.settings,
                                   front_app="Safari", element_label=INVITE, element_role="button", focus=None,
                                   secret_on_screen=False), ("ask", 'the name has "invite"'))

    def test_one_go_sends_one_request(self):
        asked = self.go_for_each(call("click", on="B1", label=INVITE), call("click", on="B2", label=PLAIN))
        self.assertEqual(asked, ['Click "Invite Jane Doe to connect" in Brave Browser?'])
        self.assertEqual([args["label"] for tool, args in self.backend.calls], [INVITE, PLAIN])

    def test_the_next_person_is_asked_about_again(self):
        asked = self.go_for_each(call("click", on="B1", label=INVITE), call("click", on="B2", label=PLAIN),
                                 call("click", on="B5", label="Invite Ann Lee to connect"),
                                 call("click", on="B2", label=PLAIN))
        self.assertEqual(asked, ['Click "Invite Jane Doe to connect" in Brave Browser?',
                                 'Click "Invite Ann Lee to connect" in Brave Browser?'])

    def test_that_go_covers_nothing_else(self):
        for steps in ((call("click", on="B3", label=SEND),),                                        # another Send
                      (call("click", on="B4", label="Next"), call("click", on="B2", label=PLAIN)),   # a step between
                      (call("click", on="B2", label=PLAIN), call("click", on="B2", label=PLAIN))):   # and only once
            self.asked = []
            asked = self.go_for_each(call("click", on="B1", label=INVITE), *steps)
            self.assertEqual(len(asked), 2, steps)

    def test_the_card_for_connect_says_what_it_can_send(self):
        self.assertEqual(tv.confirm_question("click", {"on": "B1"}, "Safari", "Connect", "it can send an invitation", "button"),
                         'Click "Connect" in Safari? That can send an invitation.')

    def test_without_an_invitation_the_second_button_asks(self):
        self.assertEqual(len(self.go_for_each(call("click", on="B2", label=PLAIN))), 1)

    def test_with_auto_mode_off_each_click_asks(self):
        self.settings.update({"auto_mode": False})
        self.assertEqual(len(self.go_for_each(call("click", on="B1", label=INVITE), call("click", on="B2", label=PLAIN))), 2)


if __name__ == "__main__":
    unittest.main()
