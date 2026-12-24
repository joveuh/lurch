"""Tests for a task of several parts, which gets 1 more turn to check each one before its answer reaches the owner.

The same with the real Claude is the `posts` task of tests/whole_tasks.py.
Run everything with:  python3 -m unittest discover -s tests
"""
import json
import os
import sys
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

FIRST, CHECKED = "The first one is drafted.", "4 of 4 are done."


class WhichCommandsHaveParts(unittest.TestCase):
    def test_words_that_ask_for_several_things(self):
        for words in ("draft these recipes in the right folders", "Reply to all of the invitations",
                      "do each one", "invite both people", "do the next 3 people", "open three tabs",
                      "get me apples, pears and plums", "add flour, oats, and honey to the basket",
                      "go on with the rest", "work down the list", "do it according to the instructions",
                      "answer the messages from Ann", "you need to write a note for every guest"):
            self.assertTrue(tv.has_parts(words), words)

    def test_words_that_ask_for_1_thing(self):
        for words in ("open Safari", "search for espresso makers", "show me my emails", "open the settings",
                      "scroll down 3 times", "wait 5 seconds", "find one under 300 dollars with more than 4.5 stars",
                      "all right, open Notes", "can you see this at all", "scroll all the way down",
                      "select all and copy it", "Hey, Lurch, open Safari and go to the news",
                      "open Mail, go to the inbox, and say hi", "do the next person", "continue",
                      "sort by rating and open the cheapest one", "No, wait, and then close it"):
            self.assertFalse(tv.has_parts(words), words)


class OneMoreTurnForTheParts(Base):
    def do(self, text, *script, via="page"):
        """Give 1 command and return what the model was told last in each request."""
        self.model.script, begun = list(script), len(self.model.requests)
        self.engine.start(text, via=via)
        self.wait_done()
        return [str(r["messages"][-1]["content"]) for r in self.model.requests[begun:]]

    def answers(self):
        return [c["text"] for c in self.cards("answer")]

    def asked(self, sent):
        return sum("Lurch adds this before your answer" in words for words in sent)

    def test_the_parts_are_checked_before_the_answer_goes_out(self):
        sent = self.do("draft these posts", call("open_app", name="Notes"), say(FIRST), say(CHECKED))
        self.assertEqual(self.asked(sent), 1)
        self.assertEqual(self.answers(), [CHECKED])                      # the first answer is never shown
        history = self.model.requests[-1]["messages"]                    # and it is the same conversation
        self.assertIn(FIRST, [m.get("content") for m in history if m["role"] == "assistant"])

    def test_a_part_that_is_left_gets_done_in_that_turn(self):
        sent = self.do("draft these posts", call("open_app", name="Notes"), say(FIRST),
                       call("open_app", name="Reminders"), say(CHECKED))
        self.assertEqual((self.asked(sent), self.answers()), (1, [CHECKED]))
        self.assertEqual(self.backend.app, "Reminders")

    def test_1_time_for_each_command(self):
        sent = self.do("open all of them", call("open_app", name="Notes"), say(FIRST), say(CHECKED), say("never"))
        self.assertEqual((len(sent), self.answers()), (3, [CHECKED]))

    def test_a_command_with_1_part_gets_none(self):
        sent = self.do("open Notes for me please", call("open_app", name="Notes"), say("Notes is open."))
        self.assertEqual((len(sent), self.answers()), (2, ["Notes is open."]))

    def test_none_when_nothing_was_done_on_the_screen(self):
        self.assertEqual(len(self.do("what do these posts say", say("They are about bread."))), 1)

    def test_none_after_words_that_asked_for_nothing(self):
        sent = self.do("all of them were lovely", call("open_app", name="Notes"), say("QUIET"))
        self.assertEqual((self.asked(sent), self.answers()), (0, []))

    def test_none_after_a_step_the_owner_refused(self):
        self.auto_answer("cancel")
        sent = self.do("send all of them", call("see"), call("click", on="B2", label="Send"), say("I didn't send it."))
        self.assertEqual(self.asked(sent), 0)

    def test_an_empty_2nd_answer_leaves_the_1st(self):
        self.do("draft these posts", call("open_app", name="Notes"), say(FIRST), say("QUIET"))
        self.assertEqual(self.answers(), [FIRST])
        for card in self.cards():
            self.hub.dismiss(card["id"])
        self.do("draft these posts", call("open_app", name="Notes"), say(FIRST), say(""))
        self.assertEqual(self.answers(), [FIRST])

    def test_go_on_keeps_the_parts_of_the_command_before_it(self):
        self.settings.update({"memory_minutes": 3})
        self.do("draft these posts", call("open_app", name="Notes"), say(FIRST), say(CHECKED))
        sent = self.do("go on", call("open_app", name="Reminders"), say(FIRST), say(CHECKED))
        self.assertEqual(self.asked(sent), 1)

    def test_places_added_1_at_a_time_while_it_works_are_parts(self):
        def add(words, then):
            def reply(body):
                self.engine.start(words, via="mic")
                return then
            return reply
        sent = self.do("draft a post for the bakers",
                       add("You're also supposed to make one in the garden forum.", call("open_app", name="Notes")),
                       say(FIRST), say(CHECKED), via="mic")
        self.assertEqual((self.asked(sent), self.answers()), (1, [CHECKED]))

    def test_words_added_that_put_nothing_beside_the_task_start_no_check(self):
        def reply(body):
            self.engine.start("that one is too slow", via="mic")
            return call("open_app", name="Notes")
        sent = self.do("open Notes for me", reply, say("Notes is open."), via="mic")
        self.assertEqual(self.asked(sent), 0)

    def test_the_prompt_says_to_count_and_to_say_how_many(self):
        prompt = tv.system_prompt()
        self.assertIn("count them before your first step", prompt)
        self.assertIn("say how many of how many are done", prompt)
        self.assertIn("Do what the new command asks and nothing more.", prompt)


class OneMoreMessageForClaudeCode(Base):
    """The same with `claude -p`: 1 program takes a second message after its answer."""
    CLAUDE = textwrap.dedent('''\
        #!/usr/bin/env python3
        import json, os, sys
        args = sys.argv[1:]
        def note(**what):
            with open(os.environ["PARTS_LOG"], "a") as fh:
                fh.write(json.dumps(what) + "\\n")
        note(args=args)
        lines = iter(sys.stdin.readline, "") if "--input-format" in args else [sys.stdin.read()]
        for n, line in enumerate(lines):
            if not line.strip():
                break
            note(line=line)
            print(json.dumps({"type": "result", "is_error": False, "duration_api_ms": 1000 * (n + 1),
                              "usage": {"output_tokens": 5}, "result": ["%s", "%s"][min(n, 1)]}), flush=True)
        note(closed=True)
        ''') % (FIRST, CHECKED)

    def setUp(self):
        super().setUp()
        fake = Path(self.tmp) / "claude"
        fake.write_text(self.CLAUDE)
        fake.chmod(0o755)
        self.seen = Path(self.tmp) / "seen"
        os.environ["PARTS_LOG"] = str(self.seen)
        self.addCleanup(os.environ.pop, "PARTS_LOG", None)
        self.settings.update({"source": "claude", "claude_bin": str(fake)})
        self.engine._write_title = lambda run: None
        check = self.engine.check_parts

        def acted(run, answer):                   # the stand-in calls no screen tool, so a step is noted for it
            run.trail.append(("open_app", "Notes", "done"))
            return check(run, answer)
        self.engine.check_parts = acted

    def said(self, text, via="page"):
        self.engine.start(text, via=via)
        self.wait_done()
        lines = [json.loads(line) for line in self.seen.read_text().splitlines()]
        return lines, [json.loads(x["line"])["message"]["content"] if x["line"].startswith("{") else x["line"]
                       for x in lines if "line" in x]

    def check(self, lines, words):
        self.assertEqual(len(words), 2)
        self.assertIn("Lurch adds this before your answer", words[1])
        self.assertEqual([c["text"] for c in self.cards("answer")], [CHECKED])
        self.wait_for(lambda: '"closed"' in self.seen.read_text(), what="its input to close")
        run = self.run_lines()[-1]
        self.assertEqual((run["model_seconds"], run["tokens_out"]), (2.0, 10))     # the 2nd time holds the 1st

    def test_a_program_of_its_own_gets_both_messages(self):
        lines, words = self.said("draft these posts")
        self.assertIn("--input-format", lines[0]["args"])
        self.check(lines, words)

    def test_a_program_started_while_the_owner_spoke_gets_both(self):
        self.addCleanup(self.engine.drop_ahead)
        self.assertEqual(self.http("POST", "/voice/listening", {"on": True})[0], 200)
        self.wait_for(lambda: self.seen.exists() and self.engine.ahead, what="the waiting program")
        self.engine.start_ahead = lambda: None          # no 2nd one, which would write in the same file
        self.check(*self.said("draft these posts", via="mic"))

    def test_a_command_with_1_part_is_sent_as_before(self):
        lines, words = self.said("open Notes for me please")
        self.assertNotIn("--input-format", lines[0]["args"])
        self.assertEqual(words, ["open Notes for me please"])

    def test_a_check_that_fails_leaves_the_answer(self):
        fake = Path(self.tmp) / "claude"
        fake.write_text(self.CLAUDE.replace('"is_error": False', '"is_error": n > 0'))
        self.said("draft these posts")
        self.assertEqual([c["text"] for c in self.cards("answer")], [FIRST])
        self.assertEqual(self.cards("error"), [])


if __name__ == "__main__":
    unittest.main()
