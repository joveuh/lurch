"""Tests for what a step that can't go as sent costs: a stale id, and an answer without the screen.

On 2026-12-24 a click used an id from the list before the step ahead of it, 3 times in 2 tasks, and a refused step came
back without the screen, so the next calls were refused too.

Run everything with:  python3 -m unittest discover -s tests
"""
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

MILK, OAT = "Add to cart - Fine Milk 4L", "Add to cart - Plain Milk 4L"


def element(key, role, name, frame=None, **more):
    return {"id": key, "role": role, "label": name, "value": "", **({"frame": list(frame)} if frame else {}), **more}


class NamedInstead(Base):
    ROWS = [element("B1", "group", "group"), element("B2", "button", MILK), element("B3", "button", OAT)]

    def meant(self, on, said, rows=None):
        found = tv.named_instead(rows or self.ROWS, on, said)
        return found and found["id"]

    def test_the_only_element_with_the_name_is_meant(self):
        self.assertEqual(self.meant("B1", MILK), "B2")           # the id is another thing now
        self.assertEqual(self.meant("B9", MILK), "B2")           # the id is gone
        self.assertEqual(self.meant("B3", MILK), "B2")           # a neighbour, which shares words with the name
        self.assertEqual(self.meant("B1", "  Add to cart  -  Fine Milk 4L "), "B2")

    def test_the_id_stands_when_its_element_has_the_name(self):
        self.assertIsNone(self.meant("B2", MILK))

    def test_2_or_none_with_the_name_say_nothing(self):
        self.assertIsNone(self.meant("B1", MILK, self.ROWS + [element("B4", "button", MILK)]))
        self.assertIsNone(self.meant("B1", "Add to cart - Rye Bread"))
        self.assertIsNone(self.meant("B1", "Add to cart"))       # part of a name isn't the name
        self.assertIsNone(self.meant("B1", ""))
        self.assertIsNone(self.meant("B1", None))

    def test_a_kind_is_no_name(self):
        self.assertIsNone(self.meant("B9", "group"))

    def test_a_text_that_its_button_says_counts_once_and_what_has_no_size_not_at_all(self):
        rows = [element("B1", "button", MILK, (10, 10, 100, 30)), element("T1", "text", MILK, (20, 15, 60, 20)),
                element("B2", "button", MILK, flat=True)]
        self.assertEqual(self.meant("B9", MILK, rows), "B1")

    def test_a_long_text_goes_by_the_name_the_list_shows(self):
        whole = "A post that goes on " * 10
        rows = [element("T1", "text", whole[:120].strip(), text=whole.strip())]
        self.assertEqual(self.meant("B9", whole, rows), "T1")


class FailedSteps(Base):
    def screen(self, *rows):
        self.backend.SCREENS = {"Notes": [tuple(row) for row in rows]}

    def run_calls(self, *calls, after=None):
        """The answers to these calls. `after` is what the first click changes the screen to."""
        plain = self.backend.act

        def act(tool, args):
            out = plain(tool, args)
            if after:
                self.screen(*after)
            return out
        self.backend.act = act
        self.model.script = [*calls, say("ok")]
        self.engine.start("go")
        self.wait_done()
        return self.last_tool_results()

    def test_a_click_with_a_stale_id_presses_the_element_that_has_the_name_and_says_so(self):
        self.screen(("B1", "button", "Close"), ("B2", "button", MILK))
        results = self.run_calls(call("see"), call("click", on="B1", label="Close"), call("click", on="B2", label=MILK),
                                 after=[("B2", "group", "group"), ("B7", "button", MILK)])
        self.assertEqual([args["on"] for tool, args in self.backend.calls], ["B1", "B7"])
        self.assertIn(f'B2 is "group" now, so the click went to B7, the only element on the list named "{MILK}".',
                      results[2])

    def test_a_stale_id_gets_the_card_of_the_button_that_is_really_pressed(self):
        cards = self.auto_answer("cancel")
        self.screen(("B1", "text field", "Title"), ("B2", "button", "Post"))
        self.run_calls(call("see"), call("click", on="B1", label="Post"))        # a click into a text field gets no card
        self.assertEqual([(card["text"].splitlines()[0], card["setting"]) for card in cards],
                         [('Click "Post" in Notes?', 'Safety setting: "Post or publish".')])
        self.assertEqual(self.backend.calls, [])

    def test_a_stale_id_of_a_button_that_asks_gets_no_card_for_a_text_field(self):
        cards = self.auto_answer("cancel")
        self.screen(("B1", "button", "Post"), ("T1", "text field", "Post body text field"))
        self.run_calls(call("see"), call("click", on="B1", label="Post body text field"))
        self.assertEqual((cards, [args["on"] for _, args in self.backend.calls]), ([], ["T1"]))

    def test_2_elements_with_the_name_are_refused_as_before_and_the_screen_comes_with_it(self):
        self.screen(("B1", "button", "Close"), ("B2", "button", MILK), ("B3", "button", MILK))
        results = self.run_calls(call("see"), call("click", on="B1", label=MILK))
        self.assertEqual(self.backend.calls, [])
        self.assertIn(f'B1 is "Close", not "{MILK}". Check the latest screen list', results[1])
        self.assertIn("The screen as it is now is below, so don't call see.\n\nThe screen now:\n", results[1])
        self.assertIn(f"B3  button  {MILK}", results[1])

    def test_a_refusal_never_tells_the_model_to_call_see_when_the_screen_is_there(self):
        for said, left in (("Nothing was done. Call see, then go on.", "Nothing was done. Go on."),
                           ("Nothing was clicked. Call see.", "Nothing was clicked."),
                           ("Call see, then click it where it is now.", "Click it where it is now."),
                           ("Call see and send the step again.", "Send the step again."),
                           ("Call see to check before you open it again.", "Call see to check before you open it again.")):
            self.assertEqual(tv.without_call_see(said), left, said)

    def test_a_call_with_arguments_that_will_not_do_gets_no_look(self):
        results = self.run_calls(call("see"), call("click"), call("type_text"), call("press", key="nope"),
                                 call("click", on=["B1"]), call("type_text", text="q", app="Safari"))
        for said in results[1:]:
            self.assertNotIn("The screen now:", said)

    def test_a_screen_that_may_not_be_shown_is_not_shown(self):
        self.settings.update({"blocked_apps": ["Notes"]})
        results = self.run_calls(call("click", on="B1", label="New Note"))
        self.assertIn("Notes is off limits", results[0])
        self.assertNotIn("New Note  ", results[0])
        self.assertNotIn("The screen now:", results[0])

    def failing(self, exc):
        self.screen(("B1", "button", "Close"))
        with mock.patch.object(self.backend, "act", side_effect=exc):
            self.model.script = [call("see"), call("click", on="B1", label="Close"), say("ok")]
            self.engine.start("go")
            self.wait_done()
        return self.last_tool_results()[1]

    def test_a_step_that_failed_shows_the_screen(self):
        said = self.failing(tv.ToolError("Something else is at that place now"))
        self.assertTrue(said.startswith("Something else is at that place now. The screen as it is now is below"), said)
        self.assertIn("B1  button  Close", said)

    def test_a_screen_tool_that_took_too_long_is_not_asked_again_at_once(self):
        self.assertEqual(self.failing(tv.unseen_error("The screen tool took too long.")), "The screen tool took too long.")

    def test_without_the_look_after_each_step_there_is_none_after_a_failed_one(self):
        self.settings.update({"auto_look": False})
        self.assertEqual(self.failing(tv.ToolError("It went away. Call see.")), "It went away. Call see.")

    def test_a_look_that_fails_too_leaves_the_words_as_they_were(self):
        self.screen(("B1", "button", "Close"))

        def act(tool, args):
            self.backend.fail_see = True
            raise tv.ToolError("It went away.")
        with mock.patch.object(self.backend, "act", act):
            self.model.script = [call("see"), call("click", on="B1", label="Close"), say("ok")]
            self.engine.start("go")
            self.wait_done()
        self.assertEqual(self.last_tool_results()[1], "It went away.")

    def test_the_model_is_told(self):
        prompt = tv.system_prompt()
        self.assertIn("shows you the screen as it is now too", prompt)
        self.assertIn("Don't call wait or see for it", prompt)


if __name__ == "__main__":
    import unittest
    unittest.main()
