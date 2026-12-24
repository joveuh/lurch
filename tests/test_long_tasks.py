"""Tests for long tasks: the owner's own task goes past 40 steps and 5 minutes while its steps bring something new,
asks when they don't and at the far ceiling, and everyone else's task asks where it always did. And for whose notes
are meant.

The same with the real Claude is in tests/talk_bench.py, cases 51 to 56.
Run everything with:  python3 -m unittest discover -s tests
"""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say, question  # noqa: E402


class FeedBackend(tv.DryRunBackend):
    """A page of made-up posts, 3 on the screen at a time. Each turn of the wheel shows 3 more, until the last."""

    settle = 0.01               # as on a real screen, a scroll that shows something new is no repeat of itself

    def __init__(self):
        super().__init__()
        self.posts, self.top, self.clock = 1000, 0, None

    def elements(self):
        rows = [("AXStaticText", f"Post {n}") for n in range(self.top + 1, min(self.top + 3, self.posts) + 1)]
        if self.clock is not None:                  # a page that changes by itself and brings nothing
            self.clock += 1
            rows.append(("AXStaticText", f"Updated 12:{self.clock % 60:02d}, {self.clock} minutes ago, "
                                         f"{self.clock % 100}% loaded"))
        return [{"id": f"E{n}", "role": role, "label": label, "value": ""} for n, (role, label) in enumerate(rows, 1)]

    def act(self, tool, args):
        if tool == "scroll":
            self.top = min(self.top + 3, max(0, self.posts - 3))
        return super().act(tool, args)


def scrolls(count):
    return [call("scroll", direction="down") for _ in range(count)]


class LongBase(Base):
    def setUp(self):
        super().setUp()
        self.backend = self.engine.backend = self.engine.tools.backend = FeedBackend()
        self.settings.update({"max_actions": 4, "max_total_actions": 20})

    def done(self):
        return len(self.backend.calls)

    def start(self, *script, via="typed"):
        self.model.script = [*script, say("Done.")]
        self.engine.start("copy all of the posts", via=via)

    def next_card(self, after=None):
        return self.wait_for(lambda: next((c for c in self.cards("confirm") if c["id"] != after), None),
                             what="the card")


class ATaskThatGetsSomewhereGoesOn(LongBase):
    def test_new_text_takes_it_past_the_first_limit(self):
        asked = self.auto_answer("cancel")
        self.start(call("see"), *scrolls(12))
        self.wait_done()
        self.assertEqual((asked, self.done()), ([], 12))
        went = [line for line in self.log_lines() if line["outcome"].startswith("went past the cap")]
        self.assertEqual(len(went), 1)                      # said once, not at every step after

    def test_new_notes_count_while_the_screen_stands_still(self):
        asked, self.backend.posts = self.auto_answer("cancel"), 3
        steps = [step for n in range(12) for step in (call("save_note", text=f"post {n}", list="posts"), *scrolls(1))]
        self.start(call("see"), *steps)
        self.wait_done()
        self.assertEqual((asked, self.done()), ([], 12))

    def test_a_task_past_its_minutes_goes_on(self):
        asked = self.auto_answer("cancel")

        def late(body):
            self.hub.run.cap_deadline = time.time() - 1
            return call("scroll", direction="down")
        self.start(call("see"), *scrolls(2), late, *scrolls(2))
        self.wait_done()
        self.assertEqual((asked, self.done()), ([], 5))

    def test_a_local_model_has_turns_enough_to_reach_the_ceiling(self):
        with mock.patch.object(tv.LocalLoopRunner, "MAX_TURNS", 3):
            self.start(call("see"), *scrolls(8))
            self.wait_done()
        self.assertEqual((self.done(), self.cards("error")), (8, []))


class ATaskThatGetsNowhereAsks(LongBase):
    def test_no_new_text_brings_the_card_at_the_first_limit(self):
        self.backend.posts = 3
        self.start(call("see"), *scrolls(12))
        card = self.next_card()
        self.assertEqual(question(card), "4 actions so far on this command. The last 4 steps showed nothing new. Go on?")
        self.assertEqual(self.done(), 4)

    def test_it_asks_once_the_new_text_has_run_out(self):
        self.backend.posts = 24                             # 7 scrolls show something new, and then the end
        self.settings.update({"max_total_actions": 200})
        self.start(call("see"), *scrolls(8), call("scroll", direction="up"), *scrolls(8))
        card = self.next_card()
        self.assertEqual(question(card), "11 actions so far on this command. The last 4 steps showed nothing new. Go on?")
        self.assertEqual(self.done(), 11)

    def test_10_steps_with_nothing_new_are_enough_at_the_real_limits(self):
        self.backend.posts = 3 * 36                         # 35 scrolls show something new
        self.settings.update({"max_actions": 40, "max_total_actions": 400})
        self.start(call("see"), *scrolls(60))
        self.hub.answer(self.next_card()["id"], "cancel")
        self.wait_done()
        self.assertEqual(self.done(), 45)

    def test_a_clock_and_a_percent_are_nothing_new(self):
        self.backend.posts, self.backend.clock = 3, 0
        self.start(call("see"), *scrolls(12))
        self.next_card()
        self.assertEqual(self.done(), 4)

    def test_the_same_note_again_is_nothing_new(self):
        self.backend.posts = 3
        steps = [step for _ in range(12) for step in (call("save_note", text="post 1", list="posts"), *scrolls(1))]
        self.start(call("see"), *steps)
        card = self.next_card()
        self.assertEqual(self.done(), 4)
        self.assertEqual(question(card), "4 actions so far on this command, and I saved 1 note in the list 'posts'. The "
                                       "last 4 steps showed nothing new. Go on?")

    def test_only_looking_counts_too(self):
        self.backend.posts = 3
        self.settings.update({"max_actions": 2})            # so the look cap is 6
        self.start(*[step for _ in range(8) for step in (call("see"), call("wait", seconds=0))])
        card = self.next_card()
        self.assertEqual(question(card), "It has looked at the screen 6 times on this command. The last 2 steps showed "
                                       "nothing new. Go on?")


class TheFarCeiling(LongBase):
    def test_it_asks_although_the_task_gets_somewhere_and_a_spoken_yes_goes_on(self):
        self.settings.update({"max_total_actions": 10})
        self.start(call("see"), *scrolls(30))
        card = self.next_card()
        self.assertEqual((question(card), card["word"]), ("10 actions so far on this command. Go on?", None))
        self.assertEqual(self.done(), 10)
        self.assertEqual(self.engine.start("yes", via="mic")["reply"], "go")
        card = self.next_card(after=card["id"])
        self.assertEqual(question(card), "20 actions so far on this command. Go on?")
        self.assertEqual(self.done(), 20)
        self.hub.answer(card["id"], "cancel")
        self.wait_done()
        self.assertEqual(self.done(), 20)
        said = self.wait_for(lambda: self.cards("answer"), what="the card")[0]["text"]
        self.assertIn('Say "go on"', said)

    def test_the_minutes_of_the_ceiling(self):
        self.settings.update({"max_total_minutes": 60})

        def late(body):
            self.hub.run.cap_deadline = time.time() - 56 * 60         # 5 minutes and 56 more: over 60
            return call("scroll", direction="down")
        self.start(call("see"), *scrolls(2), late, *scrolls(2))
        card = self.next_card()
        self.assertEqual(question(card), "This command has run over 60 minutes. Go on?")
        self.assertEqual(self.done(), 2)

    def test_a_ceiling_no_higher_than_the_limit_turns_going_past_off(self):
        self.settings.update({"max_total_actions": 1})
        self.start(call("see"), *scrolls(12))
        self.next_card()
        self.assertEqual(self.done(), 4)

    def test_400_steps_and_60_minutes_as_it_comes(self):
        self.assertEqual((tv.DEFAULTS["max_total_actions"], tv.DEFAULTS["max_total_minutes"]), (400, 60))


class EveryoneElseAsksWhereTheyAlwaysDid(LongBase):
    def setUp(self):
        super().setUp()
        self.settings.update({"max_actions": 40, "max_total_actions": 400})

    def test_an_outside_agent_gets_the_card_at_40_steps(self):
        run = self.engine.mcp_session("codex")
        asked = self.auto_answer("cancel")
        self.engine.tools.execute(run, "see", {})
        with self.assertRaises(tv.Stopped):
            for _ in range(60):
                self.engine.tools.execute(run, "scroll", {"direction": "down"})
        self.assertEqual(self.done(), 40)
        self.assertEqual([question(card) for card in asked], ["40 actions so far on this command. Go on?"])

    def test_a_script_and_another_web_page_do_too(self):
        asked = self.auto_answer("cancel")
        for number, via in enumerate(("api", "page"), 1):
            self.backend.calls, self.backend.top = [], 0
            self.start(call("see"), *scrolls(45), via=via)
            self.wait_done()
            self.assertEqual(self.done(), 40, via)
            self.assertEqual([question(card) for card in asked], ["40 actions so far on this command. Go on?"] * number)

    def test_the_owner_s_own_goes_on(self):
        asked = self.auto_answer("cancel")
        self.start(call("see"), *scrolls(45))
        self.wait_done()
        self.assertEqual((asked, self.done()), ([], 45))


class WhoseNotes(unittest.TestCase):
    def test_words_that_may_mean_lurch_s_own_notes_open_no_app(self):
        for said in ("show me my notes", "Show me the notes.", "show notes", "show me my note"):
            self.assertIsNone(tv.parse_quick(said), said)
        for said in ("read me your notes", "what did you note?", "show me the notes you took"):
            plan = tv.parse_quick(said)
            if plan:                            # it finds no app of that name among the open ones, so a model takes it
                self.assertIsNone(tv.find_app(plan["steps"][0][1]["name"], ["Notes", "Safari"]), said)

    def test_the_notes_app_by_its_name_still_opens(self):
        for said in ("open Notes", "open the Notes app", "show me the Notes app", "show me the notes window",
                     "go to notes", "switch to Notes"):
            self.assertEqual(tv.parse_quick(said)["steps"][0][0], "open_app", said)

    def test_the_model_is_told_which_notes_are_meant(self):
        for words in ("read me your notes", "show me my notes", "Apple's Notes app is a different place",
                      "open my Notes app"):
            self.assertIn(words, tv.system_prompt())


if __name__ == "__main__":
    unittest.main()
