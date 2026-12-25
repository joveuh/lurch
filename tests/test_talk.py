"""Tests for a person who keeps talking, interrupts, changes their mind, asks for time and has 2 screens.

The owner asked for this on 2026-12-23. The numbers in the names are the cases they were written down as. What a
model judges is in talk_bench.py, which uses a real one. Practice screen and stand-in servers only.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_bubble import HERE, REFUSED, WEB  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402
from test_real_clicks import BRAVE, Mac, window  # noqa: E402

MAIN = {"frame": [0, 0, 1496, 967], "main": True, "builtin": True}
LEFT = {"frame": [-1920, -200, 1920, 1080], "main": False, "builtin": False}


def two_screens(backend):
    """2 screens, a second one on the left, with a browser window on each and Notes in front."""
    backend.displays = [dict(LEFT), dict(MAIN)]
    backend.on_desk = [{"id": 11, "pid": 1, "app": "Notes", "title": "Shopping", "frame": [100, 100, 800, 600]},
                       {"id": 22, "pid": 2, "app": "Brave Browser", "title": "Flights", "frame": [50, 60, 1200, 800]},
                       {"id": 33, "pid": 2, "app": "Brave Browser", "title": "Bank", "frame": [-1800, -100, 1000, 700]},
                       {"id": 44, "pid": 3, "app": "1Password", "title": "Vault", "frame": [0, 0, 500, 500]}]


class Words(unittest.TestCase):
    def test_what_is_a_yes(self):
        for said in ("go", "yes", "do it", "yes please", "send it", "yes send it", "go ahead and send it",
                     "yes go ahead and post it", "book that", "yes please send it"):
            self.assertTrue(tv.is_go(said), said)
        for said in ("yeah", "yep", "sure", "okay", "yeah send it", "don't send it", "send the other one"):
            self.assertFalse(tv.is_go(said), said)

    def test_what_turns_a_go_down(self):
        for text in ("Wait, change the name first.", "No, not that one.", "Yes, but change the name first.",
                     "Um, hold on.", "Not yet.", "Actually, don't.", "Go ahead but fix the date first."):
            self.assertTrue(tv.says_no(text), text)
        for text in ("Let me go over the list first.", "That looks right.", "Yes."):
            self.assertFalse(tv.says_no(text), text)

    def test_what_interrupts(self):
        for text in ("Wait.", "Oh, hang on a sec.", "Lurch, stop at the third one.", "No wait, open Reminders.",
                     "Scratch that."):
            self.assertTrue(tv.interrupts(text), text)
        for text in ("And type hello in it.", "How many are left?", "The bus stop is there.", "Waiting is fine."):
            self.assertFalse(tv.interrupts(text), text)

    def test_what_only_asks_for_time(self):
        for text in ("Wait.", "Wait a minute.", "Hold on a second.", "One moment.", "Give me a minute.",
                     "Not yet.", "No, wait.", "Don't do anything yet.", "Pause.",
                     "Don't do anything yet, I'm thinking out loud.", "Okay, hold on, wait a sec."):
            self.assertTrue(tv.asks_for_time(text), text)
        for text in ("Wait one minute, then refresh the page.", "Wait 30 seconds.", "Hold on to that file.",
                     "Don't do it.", "Wait, change the name."):
            self.assertFalse(tv.asks_for_time(text), text)

    def test_the_end_of_thinking_out_loud(self):
        for text in ("Okay, do it.", "Go ahead.", "All right, you can start."):
            self.assertTrue(tv.says_do_it(text), text)
        for text in ("I don't want to do it.", "Then they go on."):
            self.assertFalse(tv.says_do_it(text), text)


class Talk(Base):
    def working(self, *steps, delay=1.0):
        """A task under way whose model takes `delay` seconds over its first step, so words said now come before it."""
        self.model.script = [lambda body: time.sleep(delay) or steps[0], *steps[1:]]
        self.engine.start("open the notes app", via="mic")
        self.wait_for(lambda: self.model.requests, what="the model's first request")

    def held(self):
        """What is set once a step waits for the owner to speak again."""
        waits, listen = threading.Event(), self.engine.tools._listen

        def noted(*args):
            waits.set()
            return listen(*args)
        self.engine.tools._listen = noted
        return waits

    def sent(self):
        return json.dumps(self.model.requests)

    def waiting_go(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Done.")]
        self.engine.start("send the note", via="mic")
        return self.wait_for(lambda: self.hub.run and self.hub.waiting_confirm(self.hub.run))

    def test_8_a_no_with_words_closes_the_card_and_the_model_hears_them(self):
        card = self.waiting_go()
        self.engine.start("Wait, change the name first.", via="mic")
        self.wait_done()
        self.assertEqual(card.reply, "cancel")
        self.assertEqual(self.backend.calls, [])
        self.assertIn("didn't say Go. They said: \\\"Wait, change the name first.\\\"", self.sent())
        self.assertEqual(self.run_lines()[-1]["missed"], 0)

    def test_9_words_that_are_no_yes_and_no_no_leave_the_card_up(self):
        card = self.waiting_go()
        self.assertIn("joined", self.engine.start("Let me go over the list first.", via="mic"))
        self.assertIsNone(card.reply)
        self.hub.answer(card.id, "cancel")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])

    def test_10_a_yes_said_before_the_card_came_up_is_no_go(self):
        card = self.waiting_go()
        time.sleep(0.5)
        before = card.ts - 0.3
        self.assertFalse(self.engine.hearing("yes", "", before)["now"])
        self.assertIn("joined", self.engine.start("yes", via="mic", spoken_at=before))
        self.assertIsNone(card.reply)
        self.assertTrue(self.engine.hearing("yes, send it", "", card.ts + 0.5)["now"])
        self.engine.start("yes, send it", via="mic", spoken_at=card.ts + 0.5)
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])

    def test_10_the_page_says_how_long_ago_words_were_said(self):
        card = self.waiting_go()
        time.sleep(0.5)
        _, body, _ = self.http("POST", "/voice/command", {"text": "yes", "via": "mic", "spoken_ago": 1500})
        self.assertIn("joined", body)
        self.assertIsNone(card.reply)
        self.hub.answer(card.id, "cancel")
        self.wait_done()

    def test_11_stop_ends_it_and_a_bus_stop_does_not(self):
        self.working(call("see"), call("see"), say("Done."))
        self.assertIn("joined", self.engine.start("And that's where the bus stop is.", via="mic"))
        self.assertTrue(self.engine.start("Stop, stop, stop!", via="mic")["stopped"])
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["outcome"], "stopped")

    def test_words_that_interrupt_hold_up_the_step_and_no_look(self):
        self.working(call("open_app", name="Safari"), call("open_app", name="Reminders"), say("Done."))
        self.engine.start("No wait, open Reminders.", via="mic")
        self.wait_done()
        self.assertEqual([c[1]["name"] for c in self.backend.calls], ["Reminders"])
        self.assertIn("Not done, because the owner just said: \\\"No wait, open Reminders.\\\"", self.sent())
        self.assertEqual(self.run_lines()[-1]["missed"], 0)

    def test_words_said_while_a_step_is_on_its_way_reach_the_model_before_the_next(self):
        act = self.backend.act

        def slow(tool, args):                                  # the owner speaks while the click is on its way
            if not self.backend.calls:
                self.engine.start("And type hello in it.", via="mic")
            return act(tool, args)
        self.backend.act = slow
        self.working(call("click", on="B1", label="New Note"), say("Done."), say("Done."), delay=0)
        self.wait_done()
        self.assertIn("And type hello in it.", json.dumps(self.model.requests[1]))
        line = self.run_lines()[-1]
        self.assertEqual((line["joined"], line["missed"]), (1, 0))

    def test_12_after_wait_a_minute_nothing_happens_until_they_speak(self):
        began, waits = time.time(), self.held()
        self.working(call("open_app", name="Safari"), call("open_app", name="Safari"), say("Done."))
        self.assertIn("holding", self.engine.start("Wait a minute.", via="mic"))
        self.assertTrue(waits.wait(30))
        time.sleep(1.0)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual((self.cards(), len(self.model.requests)), ([], 1))
        self.assertEqual(self.hub.state()["run"]["pill"], "Listening")
        self.hub.run.holding_since -= 60
        self.assertEqual(self.hub.state()["run"]["pill"], 'On hold. Say "go on".')
        self.assertFalse(self.engine.hearing("okay")["unfinished"])            # words that count here
        self.engine.start("Okay, go on.", via="mic")
        self.wait_done()
        self.assertIn("this step wasn't done. Then they said: \\\"Okay, go on.\\\"", self.sent())
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app"])
        self.assertLess(self.run_lines()[-1]["seconds"], time.time() - began - 0.9)      # that second isn't counted

    def test_12_stop_ends_a_wait_at_once(self):
        waits = self.held()
        self.working(call("see"), say("Done."))
        self.engine.start("Hold on.", via="mic")
        self.assertTrue(waits.wait(30))
        self.engine.start("Stop.", via="mic")
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["outcome"], "stopped")

    def test_13_a_minute_the_owner_asked_for_is_a_minute(self):
        asked = []
        with mock.patch.object(tv.ScreenTools, "_listen", lambda tools, run, seconds, still: asked.append(seconds)):
            self.model.script = [call("wait", seconds=60), call("hotkey", keys="cmd,r"), say("Refreshed.")]
            self.engine.start("Wait one minute, then refresh the page.", via="mic")
            self.wait_done()
        self.assertEqual(asked, [60.0])
        self.assertEqual([c[0] for c in self.backend.calls], ["hotkey"])
        self.assertIn("The time is over and they said nothing.", self.sent())

    def test_13_words_end_a_long_wait(self):
        self.model.script = [call("wait", seconds=60), say("Done.")]
        self.engine.start("Wait a minute, then refresh the page.", via="mic")
        self.wait_for(lambda: self.hub.run and self.hub.run.waiting_words, what="the wait")
        self.assertRegex(self.hub.state()["run"]["pill"], r"^Waiting until \d+:\d\d$")
        began = time.time()
        self.engine.start("Forget the minute, do it now.", via="mic")
        self.wait_done()
        self.assertLess(time.time() - began, 5)
        self.assertIn("Forget the minute, do it now.", self.sent())
        self.assertIn("of the 60 seconds are left", self.sent())

    def test_a_wait_with_no_seconds_lasts_until_they_speak(self):
        self.model.script = [call("wait"), call("wait"), say("Done.")]
        self.engine.start("I'm going to explain what I want.", via="mic")
        for words in ("A note about Friday.", "Okay, do it."):
            self.wait_for(lambda: self.hub.run.open_wait, what="the wait")
            self.assertEqual(self.hub.state()["run"]["pill"], "Listening")
            self.engine.start(words, via="mic")
            self.wait_for(lambda: words in self.sent(), what="the words to arrive")
        self.wait_done()

    def test_14_a_different_task_after_wait_a_minute(self):
        waits = self.held()
        self.working(call("open_app", name="Safari"), call("open_app", name="Reminders"), say("Done."))
        self.engine.start("Wait a minute.", via="mic")
        self.assertTrue(waits.wait(30))
        self.engine.start("Open Reminders instead.", via="mic")
        self.wait_done()
        self.assertEqual([c[1]["name"] for c in self.backend.calls], ["Reminders"])

    def test_15_quiet_with_no_word_about_waiting_holds_nothing(self):
        self.working(call("open_app", name="Safari"), say("Done."), delay=0.2)
        self.hub.listen_since -= 3600
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["open_app"])

    def test_16_wait_with_nothing_running_starts_nothing_and_keeps_listening(self):
        self.hub.set_listening(True)
        for text in ("Wait a minute.", "Hold on a second.", "Give me a minute."):
            self.assertEqual(self.engine.start(text, via="mic"), {"ignored": True}, text)
        self.assertTrue(self.hub.listening)
        self.assertEqual(self.engine.hearing("hold on", "Open the"),
                         {"heard": "Open the", "unfinished": True, "now": False, "waits": True})

    def test_17_thinking_out_loud_is_kept_until_they_say_to_do_it(self):
        self.model.script = [say("Done.")]
        for text in ("Don't do anything yet, I'm thinking out loud.", "I want a note about Friday.",
                     "It should say we meet at 3."):
            self.assertEqual(self.engine.start(text, via="mic"), {"holding": True}, text)
        self.assertEqual(self.model.requests, [])
        self.assertIn("run_id", self.engine.start("Okay, do it.", via="mic"))
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["command"],
                         "I want a note about Friday. It should say we meet at 3. Okay, do it.")

    def test_18_words_that_ask_for_nothing_show_no_card(self):
        self.model.script = [say("Quiet.")]
        self.engine.start("Can you close the door please? Thanks.", via="mic")
        self.wait_done()
        self.assertEqual(self.cards(), [])
        self.assertIs(self.run_lines()[-1]["quiet"], True)

    def test_5_a_question_gets_its_answer_while_the_work_goes_on(self):
        answer = dict(call("open_app", name="Reminders"), content="There are 2 left.")
        narration = dict(call("open_app", name="Safari"), content="Opening Safari now.")
        self.working(narration, answer, say("Done."))
        self.engine.start("How many are left?", via="mic")          # asked before the first step is taken
        self.wait_done()
        self.assertEqual([c["text"] for c in self.cards("answer")], ["There are 2 left.", "Done."])

    def test_a_long_talk_that_holds_a_sentence_says_so(self):
        heard = self.engine.hearing("Open Notes. And the thing about the")
        self.assertEqual((heard["unfinished"], heard.get("whole")), (True, True))
        self.assertNotIn("whole", self.engine.hearing("Okay. And the thing about the"))


class Screens(Base):
    def setUp(self):
        super().setUp()
        two_screens(self.backend)
        self.run_ = tv.Run("move it", "mic", "Claude", self.settings)
        self.hub.run = self.run_

    def tool(self, tool_, **args):
        return self.engine.tools.execute(self.run_, tool_, args)

    def test_24_the_windows_of_every_screen_are_listed(self):
        text = self.tool("windows")["text"]
        self.assertIn("screen 1 (not built in, to the left of the main one); screen 2 (built in, the main one)", text)
        self.assertIn("33  screen 1  Brave Browser  Bank", text)
        self.assertNotIn("Vault", text)                                        # a blocked app's window

    def test_25_the_window_that_is_named_comes_to_the_front(self):
        result = self.tool("open_app", name="Brave", window=33)
        self.assertFalse(result["is_error"], result["text"])
        self.assertEqual((self.backend.on_desk[0]["id"], self.backend.calls[-1][1]["name"]), (33, "Brave Browser"))
        self.assertIn("This window is on screen 1 (not built in, to the left of the main one).", result["text"])
        self.assertTrue(self.tool("open_app", name="Notes", window=44)["is_error"])   # nor by its window's number

    def test_26_a_window_moves_to_the_middle_of_the_other_screen(self):
        result = self.tool("move_window", screen=1)
        self.assertFalse(result["is_error"], result["text"])
        frame = self.backend.on_desk[0]["frame"]
        self.assertEqual(frame, [-1360.0, 59.0, 800, 600])
        self.assertEqual(tv.placed([0, 0, 2500, 900], MAIN["frame"]), [0.0, 52.5, 1496, 900])
        self.assertTrue(self.tool("move_window", screen=3)["is_error"])

    def test_27_after_a_screen_is_unplugged_nothing_is_clicked_by_old_places(self):
        self.tool("see")
        self.backend.displays = [dict(MAIN)]
        result = self.tool("click", on="B1", label="New Note")
        self.assertTrue(result["text"].startswith("The screens changed, so nothing was clicked. The screen as it is now is "
                                                  "below"), result["text"])
        self.assertEqual(self.backend.calls, [])

    def test_28_with_1_screen_nothing_about_screens_is_read(self):
        self.backend.displays = [dict(MAIN)]
        self.assertEqual(tv.offered_tools(1), tv.TOOLS)
        self.assertNotIn("screen 1", self.tool("see")["text"])
        cmd = tv.ClaudeCodeRunner(self.engine).command(self.run_, True, None)
        self.assertNotIn("--screens", " ".join(cmd))
        self.backend.displays = [dict(LEFT), dict(MAIN)]
        cmd = tv.ClaudeCodeRunner(self.engine).command(self.run_, True, None)
        self.assertIn('"--screens", "2"', " ".join(cmd))
        names = [t["name"] for t in tv.offered_tools(2)]
        self.assertEqual((names[-1], names.count("windows")), ("move_window", 1))


class NegativePlaces(unittest.TestCase):
    def test_23_a_window_left_of_or_above_the_main_screen_is_clicked_in_the_right_place(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        mac = Mac(folder)
        frame = [-1700, -150, 80, 40]
        mac._window, mac._frames = [-1800, -200, 1000, 800], {"far": frame}
        mac.screen = [window(BRAVE, mac._window, far=("AXButton", frame))]
        with mock.patch.object(tv, "on_top", mac.on_top), mock.patch.object(tv, "at_point", mac.at_point), \
                mock.patch.object(tv, "built_on_chromium", return_value=True):      # on a Mac without Brave too
            mac.act("click", {"on": "far"})
        click = next(a for a in mac.sent if a[0] == "click")
        self.assertIn("--at=-1660,-130", click)
        self.assertNotIn("--at", click)

    def test_a_screens_name_says_where_it_is(self):
        above = {"frame": [200, -1080, 1920, 1080], "main": False, "builtin": False}
        self.assertEqual(tv.screen_name([MAIN, above], 2), "screen 2 (not built in, above the main one)")
        self.assertEqual(tv.screen_of([LEFT, MAIN], [-100, 0, 300, 300]), 2)


@unittest.skipUnless(WEB, REFUSED or "set LURCH_WEBTEST to a folder that has jsdom")
class Page(unittest.TestCase):
    def test_1_2_and_16_where_long_talk_is_cut_and_how_long_words_are_held(self):
        shutil.copy(HERE / "web" / "talk_page.test.mjs", Path(WEB) / "talk_page.test.mjs")
        proc = subprocess.run(["node", "talk_page.test.mjs", str(HERE.parent / "web" / "bubble.html")], cwd=WEB,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("talk page: all checks passed", proc.stdout)


class AskingTooLate(Base):
    def test_words_that_arrive_before_a_question_reach_the_model_instead_of_waiting_behind_it(self):
        run = tv.Run("Open the", "mic", "Claude", self.settings)
        self.hub.run = run
        run.add_note("reminders app.")
        result = self.engine.tools.execute(run, "ask_user", {"question": "Open what?"})
        self.assertIn('"reminders app."', result["text"])
        self.assertEqual(self.cards("question"), [])
        self.assertEqual((run.joined, run.heard), (1, 1))


class OwnerMark(unittest.TestCase):
    def test_the_owners_later_words_carry_the_mark_the_prompt_names(self):
        self.assertIn(f"marked {tv.OWNER_MARK}.", tv.SYSTEM_PROMPT)
        self.assertIn(f"mark {tv.OWNER_MARK}.", tv.joined_note(["then open Reminders"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
