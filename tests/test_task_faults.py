"""Tests for 2 faults of the tasks of 2026-12-24.

A sentence that joined a task while it ran was missing from `runs.jsonl`, so the record showed Lurch splitting the
screen and typing into a search page with nothing that asked for it. And speech to text made "You can click." of a
request to quit an app: the model looked at the screen and clicked the button it thought most likely.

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


class WhatJoinedIsInTheRecord(Base):
    def test_a_sentence_that_joined_a_task_stands_in_its_line_of_runs_jsonl(self):
        self.model.delay = 0.35
        self.model.script = [call("see"), call("see"), say("Done.")]
        self.engine.start("open the corner shop and find oat milk", via="mic")
        self.wait_for(lambda: self.model.requests, what="the model's first request")
        self.engine.start("and then put the window on the left half", via="mic")
        self.wait_done()
        line = self.run_lines()[-1]
        self.assertEqual((line["command"], line["added"], line["joined"]),
                         ("open the corner shop and find oat milk", ["and then put the window on the left half"], 1))

    def test_what_a_joined_type_command_typed_is_kept_by_its_length_only(self):
        self.model.delay = 0.35
        self.model.script = [call("see"), call("see"), say("Done.")]
        self.engine.start("open the corner shop", via="mic")
        self.wait_for(lambda: self.model.requests, what="the model's first request")
        self.engine.start("type harbour lights", via="mic")
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["added"], ["type (14 characters)"])

    def test_a_task_that_nothing_joined_has_an_empty_list(self):
        self.model.script = [say("Done.")]
        self.engine.start("open the corner shop", via="mic")
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["added"], [])


class TheQuestion(unittest.TestCase):
    def test_a_verb_with_nothing_to_act_on_gets_a_question(self):
        for said, asks in (("You can click.", "Click what?"), ("Okay, just open", "Open what?"), ("quit", "Quit what?"),
                           ("Could you type?", "Type what?"), ("search", "Search for what?")):
            self.assertEqual(tv.names_nothing(said), asks, said)

    def test_a_sentence_that_names_something_or_points_at_something_goes_on(self):
        for said in ("You can click it.", "Click the search button", "Quit the browser", "open Notes", "Send it",
                     "go on", "do the same", "scroll down", "stop", "what did you note?", "send", "Send."):
            self.assertIsNone(tv.names_nothing(said), said)


class NamesNothing(Base):
    def test_the_bubble_asks_and_nothing_is_looked_at_or_pressed(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("I clicked Send.")]
        self.engine.start("You can click.", via="mic")
        self.wait_done()
        self.assertEqual((self.model.requests, self.backend.calls), ([], []))
        self.assertEqual([card["text"] for card in self.cards("answer")], ["Click what?"])
        line = self.run_lines()[-1]
        self.assertEqual((line["outcome"], line["runner"], line["actions"], line["looks"]), ("done", "asked", 0, 0))

    def test_the_next_sentence_is_a_command_of_its_own_that_knows_what_was_asked(self):
        self.settings.update({"memory_minutes": 120})
        self.engine.start("You can click.", via="mic")
        self.wait_done()
        self.model.script = [say("Done.")]
        self.engine.start("the button that makes a new note", via="mic")
        self.wait_done()
        sent = str(self.model.requests[-1])
        self.assertIn("You can click.", sent)
        self.assertIn("Click what?", sent)

    def test_the_same_words_answer_a_question_that_lurch_just_asked(self):
        self.settings.update({"memory_minutes": 120})
        self.model.script = [say("Notes is in front. What would you like me to do there?")] * 2      # asked again, it asks again
        self.engine.start("look at the notes app", via="mic")
        self.wait_done()
        self.assertTrue(self.engine.memory.entries[-1]["answer"].endswith("?"))
        self.model.script = [say("Done.")]
        asked = len(self.model.requests)
        self.engine.start("Open.", via="mic")
        self.wait_done()
        self.assertGreater(len(self.model.requests), asked)

    def test_the_prompt_tells_a_model_the_same_for_words_no_list_can_hold(self):
        for words in ("take no step, and ask in 1 short sentence", "A command in the record is over.",
                      "Never type your answer, or an account of what you did, into an app or a web page"):
            self.assertIn(words, tv.SYSTEM_PROMPT)
        self.assertNotIn("what the owner told you once still holds", tv.SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
