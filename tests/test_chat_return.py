"""Return in a chat box sends what is in it, so it waits for a Go in any app, listed or not.

On 2026-12-24 a task typed "milk, eggs and bread" into the Claude app's Prompt field and pressed Return. The app was
not on the list of apps where Return sends, so the message went out with no card.

Run everything with:  python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402


class ChatReturn(Base):
    def reasons(self, tool, front, field, **args):
        return [why for why, _ in tv.reasons_to_ask(tool, args, settings=self.settings, front_app=front,
                                                    element_label=None, focus="field", field_label=field)]

    def keyboard_in(self, app, field):
        """The app in front is `app`, and the keyboard is in its field named `field`."""
        plain = self.backend.see

        def see(_app=None):
            seen = plain()
            box = {"id": "elem_900", "role": "text entry area", "label": field, "value": ""}
            return {**seen, "elements": [*seen["elements"], box], "keyboard": "elem_900"}
        self.backend.see = see
        self.backend.app = app

    def test_return_in_a_field_named_like_a_chat_box_can_send(self):
        for app, field in (("Claude", "Prompt"), ("Some New Chat App", "Message Sam"), ("Notes", "Reply to thread"),
                           ("TextEdit", "Chat with the team"), ("Reminders", "Add a comment")):
            self.assertIn("Return can send here", self.reasons("press", app, field, key="return"), (app, field))
            self.assertIn("Return can send here",
                          self.reasons("type_text", app, field, text="milk", press_return=True), (app, field))

    def test_return_in_any_other_field_is_as_it_was(self):
        for field in ("text entry area", "", "Title", "Promptness score", "Commentary"):
            self.assertNotIn("Return can send here", self.reasons("press", "Notes", field, key="return"), field)
        self.assertNotIn("Return can send here", self.reasons("type_text", "Claude", "Prompt", text="milk"))

    def test_the_assistant_apps_are_on_the_list_of_apps_where_return_sends(self):
        for app in ("Claude", "ChatGPT"):
            self.assertIn(app, tv.DEFAULT_ENTER_SENDS_APPS)

    def test_a_task_that_presses_return_in_an_unlisted_chat_app_gets_a_card(self):
        self.settings.update({"enter_sends_apps": []})          # the name of the field alone has to do it
        self.keyboard_in("Some New Chat App", "Prompt")
        self.model.script = [call("see"), call("press", key="return"), say("ok")]
        self.engine.start("type milk, eggs and bread", via="mic")
        self.wait_for(lambda: self.cards("confirm"), what="a card for the Return")

    def test_a_task_that_presses_return_in_a_note_gets_no_card(self):
        self.keyboard_in("Notes", "text entry area")
        self.model.script = [call("see"), call("press", key="return"), say("ok")]
        self.engine.start("type milk, eggs and bread", via="mic")
        self.wait_done()
        self.assertEqual(self.cards("confirm"), [])


if __name__ == "__main__":
    unittest.main()
