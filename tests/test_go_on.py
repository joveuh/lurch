"""Tests for going on: a model picks a way instead of asking, a long list is collected whole, and a task that a
limit ended says how far it got.

The same with the real Claude is in tests/talk_bench.py, cases 49 and 50.
Run everything with:  python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

TWO_WAYS = "I can scroll and copy them a few at a time, or request an archive. Which would you like?"


class WhatOffersAChoice(unittest.TestCase):
    def test_questions_that_leave_the_way_to_the_owner(self):
        for answer in (TWO_WAYS,
                       "Should I scroll through all of them, or request an archive instead?",
                       "Want me to copy them in batches or ask the site for a file?",
                       "There are 193 posts. Do you want me to keep going?",
                       "Should I continue?",
                       "I saved 12. Would you like me to carry on?",
                       "The site shows 4 at a time or sends a file. Which should I use?",
                       "Let me know which you\u2019d prefer.",
                       "How would you like me to proceed?"):
            self.assertTrue(tv.offers_choice(answer), answer)

    def test_answers_that_don_t(self):
        for answer in ("LinkedIn is open.",
                       "I saved all 18 posts, or 19 with the pinned one.",
                       "Do you want me to send it?",
                       "Is there anything else?",
                       "The post asks \"coffee or tea?\"",
                       "The page asks whether you want coffee or tea.",
                       "Which browser do you mean?",
                       "Which one do you mean?",
                       "Tell me which account to use.",
                       "Did you mean the Jane Doe in Boston or in Austin?"):
            self.assertFalse(tv.offers_choice(answer), answer)


class OneMoreTurn(Base):
    def do(self, text, *script, via="page"):
        self.model.script = list(script)
        self.engine.start(text, via=via)
        self.wait_done()
        return [r["messages"][1]["content"] for r in self.model.requests]

    def answers(self):
        return [c["text"] for c in self.cards("answer")]

    def test_a_choice_question_gets_1_more_turn_that_goes_on(self):
        sent = self.do("copy all of the posts", say(TWO_WAYS), call("save_note", text="post 1", list="posts"),
                       say("I saved the posts by scrolling."))
        self.assertEqual(self.answers(), ["I saved the posts by scrolling."])      # the question is never shown
        self.assertNotIn("Lurch adds this", sent[0])
        self.assertIn("Lurch adds this", sent[1])
        self.assertIn("request an archive", sent[1])
        self.assertIn("call ask_user", sent[1])
        self.assertTrue(sent[1].startswith("copy all of the posts"))

    def test_it_says_what_was_done_already(self):
        sent = self.do("copy all of the posts", call("save_note", text="post 1", list="posts"), say(TWO_WAYS),
                       say("Done."))
        self.assertIn("You did: saved a note in the list 'posts'.", sent[-1])

    def test_only_once_whatever_the_model_says_then(self):
        sent = self.do("copy all of the posts", say(TWO_WAYS), say(TWO_WAYS), say("never asked for"))
        self.assertEqual(len(sent), 2)
        self.assertEqual(self.answers(), [TWO_WAYS])

    def test_it_may_ask_what_only_the_owner_knows(self):
        self.model.script = [say("Should I use the first account or the second?"),
                             call("ask_user", question="Which of your accounts?"), say("Done.")]
        self.engine.start("copy all of the posts", via="page")
        card = self.wait_for(lambda: self.cards("question"), what="the question")[0]
        self.hub.answer(card["id"], "the second")
        self.wait_done()
        self.assertEqual(self.answers(), ["Done."])

    def test_not_after_a_step_the_owner_refused(self):
        self.auto_answer("cancel")
        sent = self.do("send it", call("see"), call("click", on="B2", label="Send"),
                       say("Should I save it as a draft or delete it?"), say("never asked for"))
        self.assertEqual(self.answers(), ["Should I save it as a draft or delete it?"])
        self.assertFalse(any("Lurch adds this" in words for words in sent))

    def test_not_for_an_answer_that_only_says_something(self):
        self.assertEqual(len(self.do("what does the note say", say("It says hello."))), 1)

    def test_claude_code_gets_the_same_words(self):
        self.settings.update({"source": "claude"})
        words = []

        def follow(runner, run, proc, given, open_=False):
            words.append(given)
            return TWO_WAYS if len(words) == 1 else "Done."
        with mock.patch.object(tv.ClaudeCodeRunner, "_follow", follow), \
                mock.patch.object(tv.ClaudeCodeRunner, "spawn", lambda *a, **k: None), \
                mock.patch.object(tv.Engine, "_write_title", lambda *a: None):
            self.engine.start("copy all of the posts", via="page")
            self.wait_done()
        self.assertEqual(len(words), 2)
        self.assertIn("Lurch adds this", words[1])
        self.assertEqual(self.answers(), ["Done."])

    def test_the_prompt_says_to_pick_a_way(self):
        prompt = tv.system_prompt()
        self.assertIn("don't ask which", prompt)
        self.assertIn("A long job is no reason to ask or to stop.", prompt)
        self.assertIn("never ends in a question that offers ways", prompt)
        self.assertIn("without clicks or the clipboard", prompt)


class Feed(tv.DryRunBackend):
    """A page that shows 1 post at a time, a new one after each scroll, up to `posts`."""
    settle, QUICK_WAIT, FRONT_POLL = 0.01, 0.0, 0.001

    def __init__(self, posts=100):
        super().__init__()
        self.posts, self.at = posts, 0

    def elements(self):
        return [{"id": "T1", "role": "text", "label": f"post {self.at}", "value": ""}]

    def act(self, tool, args):
        if tool == "scroll":
            self.at = min(self.at + 1, self.posts - 1)
        return super().act(tool, args)


class LongLists(Base):
    def scrolls(self, posts, times):
        self.engine.tools.backend = self.backend = Feed(posts)
        run = self.hub.run = tv.Run("read every post", "mic", "Claude", self.settings)
        self.engine.tools.execute(run, "see", {})
        return [self.engine.tools.execute(run, "scroll", {"direction": "down"})["text"] for _ in range(times)]

    def test_scrolls_that_show_something_new_are_not_going_in_circles(self):
        self.assertIn("post 30", self.scrolls(100, 30)[-1])

    def test_scrolls_that_show_nothing_new_still_end_the_task(self):
        with self.assertRaises(tv.GiveUp):
            self.scrolls(1, 30)

    def test_a_look_gives_a_long_text_whole_and_judges_it_by_a_short_name(self):
        post = "A long post about the trip. " * 30
        found = tv.elements_from_json({"ui_elements": [
            {"id": "elem_1", "role": "AXStaticText", "label": "", "value": post},
            {"id": "elem_2", "role": "AXButton", "label": "B" * 300, "value": ""}]})
        self.assertEqual(len(found[0]["label"]), 120)
        text = tv.screen_text("Brave Browser", found)
        self.assertIn(post.strip(), text)
        self.assertNotIn("B" * 121, text)                    # a button's name stays short

    def test_and_a_screen_full_of_them_is_bounded(self):
        found = tv.elements_from_json({"ui_elements": [
            {"id": f"elem_{n}", "role": "AXStaticText", "label": "", "value": f"{n} " + "word " * 700}
            for n in range(20)]})
        text = tv.screen_text("Brave Browser", found)
        self.assertLess(len(text), 20_000)
        self.assertIn("elem_19", text)
        self.assertIn(" ...", text)

    def test_the_notes_hold_at_least_500_000_characters(self):
        self.assertGreaterEqual(tv.Notes.LIMIT, 500_000)
        run = self.hub.run = tv.Run("copy the posts", "mic", "Claude", self.settings)
        for n in range(100):
            out = self.engine.tools.execute(run, "save_note", {"text": f"{n} " + "w" * 5_000, "list": "posts"})
            self.assertFalse(out["is_error"], out["text"])
        self.assertGreater((Path(self.tmp) / "notes.txt").stat().st_size, 500_000)

    def test_a_long_list_is_read_a_page_at_a_time_the_newest_first_shown(self):
        self.engine.tools.reader = lambda: "claude"
        self.settings.update({"source": "claude"})
        run = self.hub.run = tv.Run("copy the posts", "mic", "Claude", self.settings)
        for n in range(1, 41):
            self.engine.tools.execute(run, "save_note", {"text": f"item {n:02d} " + "w" * 900, "list": "posts"})

        def read(**args):
            run.last_call = None
            return self.engine.tools.execute(run, "read_notes", {"list": "posts", **args})["text"]
        newest = read()
        self.assertLess(len(newest), tv.Notes.PAGE + 600)
        self.assertIn("item 40", newest)
        self.assertNotIn("item 01", newest)
        self.assertRegex(newest, r"^These are notes \d+ to 40 of 40\.")
        oldest = read(start=1)
        self.assertIn("item 01", oldest)
        self.assertNotIn("item 40", oldest)
        seen, start = set(), 1
        while start <= 40:                                    # page by page, every note comes once
            page = read(start=start)
            found = [n for n in range(1, 41) if f"item {n:02d}" in page]
            self.assertFalse(seen & set(found))
            seen |= set(found)
            start = max(found) + 1
        self.assertEqual(seen, set(range(1, 41)))


class ALimitSaysHowFar(Base):
    def setUp(self):
        super().setUp()
        self.settings.update({"memory_minutes": 120, "max_actions": 1})

    def start(self, *script):
        self.model.script = list(script)
        self.engine.start("copy all of the posts", via="page")

    COLLECT = (call("open_app", name="Safari"), call("save_note", text="post 1", list="posts"),
               call("save_note", text="post 2", list="posts"), call("open_app", name="Notes"), say("Done."))

    def check_it_goes_on(self):
        self.model.script = [say("Going on.")]
        self.engine.start("go on", via="page")
        self.wait_done()
        sent = self.model.requests[-1]["messages"][1]["content"]
        self.assertIn('"copy all of the posts"', sent)
        self.assertIn("saved a note in the list 'posts', again", sent)
        self.assertIn("2 notes in the list 'posts'", sent)
        self.assertTrue(sent.endswith("The owner's new command: go on"))

    def test_a_no_at_the_cap(self):
        self.auto_answer("cancel")
        self.start(*self.COLLECT)
        self.wait_done()
        said = self.wait_for(lambda: self.cards("answer"), what="the card")[0]["text"]
        self.assertEqual(said, "I stopped there. I saved 2 notes in the list 'posts' so far. Say \"go on\" and I "
                               "carry on from there.")
        self.assertEqual(self.run_lines()[-1]["outcome"], "stopped")
        self.check_it_goes_on()

    def test_a_cap_nobody_answers(self):
        self.hub.ANSWER_WAIT = 0.3
        self.start(*self.COLLECT)
        self.wait_done()
        said = self.cards("error")[0]["text"]
        self.assertIn("Nobody answered", said)
        self.assertIn("I saved 2 notes in the list 'posts' so far. Say \"go on\"", said)
        self.check_it_goes_on()

    def test_a_local_model_that_took_too_many_turns(self):
        self.settings.update({"max_actions": 40})
        with mock.patch.object(tv.LocalLoopRunner, "MAX_TURNS", 3):
            self.start(*self.COLLECT)
            self.wait_done()
        said = self.cards("error")[0]["text"]
        self.assertIn("too many turns", said)
        self.assertIn("I saved 2 notes in the list 'posts' so far. Say \"go on\"", said)

    def test_with_no_notes_it_counts_the_steps(self):
        self.auto_answer("cancel")
        self.start(call("open_app", name="Safari"), call("open_app", name="Notes"), say("Done."))
        self.wait_done()
        said = self.wait_for(lambda: self.cards("answer"), what="the card")[0]["text"]
        self.assertIn("I got 1 step in.", said)

    def test_the_owner_s_own_stop_adds_nothing(self):
        self.settings.update({"max_actions": 40})
        self.start(call("save_note", text="post 1", list="posts"), lambda body: __import__("time").sleep(1) or say("x"))
        self.wait_for(lambda: not len(self.model.script), what="the second request")
        self.engine.stop()
        self.wait_done()
        self.assertEqual(self.cards("answer") + self.cards("error"), [])


if __name__ == "__main__":
    unittest.main()
