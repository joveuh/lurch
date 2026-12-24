"""The bubble says what Lurch is doing, is told where not to lie, and says where things stand after a stop. Stand-ins
only. tests/test_bubble_place.py has where the window goes, and tests/web/bubble_page.test.mjs what the page shows."""
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import AppBackend, Base, call, say, tool_results  # noqa: E402
from test_real_clicks import BUBBLE, Screen, window  # noqa: E402

NEW_NOTE = (100, 200, 80, 40)
WORK = (0, 30, 800, 600)


class Words(unittest.TestCase):
    def test_a_step_is_named_by_what_it_touches(self):
        for tool, args, label, doing, done in (
                ("click", {}, "Add to cart", "Clicking Add to cart", "clicked Add to cart"),
                ("click", {}, "", "Clicking", "clicked"),
                ("type_text", {"text": "milk", "press_return": True}, "Search",
                 "Typing in Search and pressing Return", "typed in Search and pressed Return"),
                ("press", {"key": "return"}, None, "Pressing Return", "pressed Return"),
                ("hotkey", {"keys": "cmd,shift,t"}, None, "Pressing Cmd+Shift+T", "pressed Cmd+Shift+T"),
                ("scroll", {}, None, "Scrolling down", "scrolled down"),
                ("open_app", {"name": "Notes"}, None, "Opening Notes", "opened Notes"),
                ("open_app", {"name": "Safari", "tab": "News"}, None, "Going to a tab in Safari", "went to a tab in Safari")):
            self.assertEqual(tv.describe(tool, args, "Google Chrome", label), doing)
            self.assertEqual(tv.done_words(doing), done)
        long = tv.describe("click", {}, None, "a name of a button that goes on and on and on, far past any bubble")
        self.assertLessEqual(len(long), len("Clicking ") + 40)

    def test_the_line_after_a_stop(self):
        did = ["opened walmart.ca", "typed in Search", "pressed Return", "clicked Add to cart"]
        self.assertEqual(tv.stopped_line(did, "", "", True),
                         "Stopped after 4 steps. The last one: clicked Add to cart. Say go on to pick it up.")
        self.assertEqual(tv.stopped_line([], "", "", True),
                         "Stopped before the first step was done. Say go on to pick it up.")
        self.assertEqual(tv.stopped_line(did[:1], "Clicking Add to cart", "", False),
                         "Stopped after 1 step. It was clicking Add to cart, which may have gone through.")
        self.assertEqual(tv.stopped_line(did[:1], "", "Typing in Search", False),
                         "Stopped after 1 step. The last one: opened walmart.ca. Typing in Search was still waiting for "
                         "your Go, so it wasn't done.")


class Stops(Base):
    def setUp(self):
        super().setUp()
        self.settings.update({"memory_minutes": 10})
        self.held = threading.Event()
        self.addCleanup(self.held.set)
        self.status = []                                     # what the bubble was told while each step ran
        self.acting = threading.Event()
        self.block = False
        act = self.backend.act

        def acted(tool, args):
            self.status.append(self.hub.state()["status"])
            self.acting.set()
            if self.block:
                self.held.wait(60)
            return act(tool, args)
        self.backend.act = acted

    def task(self, *steps):
        """A task that looks, does these steps and then waits for its model until the test lets it go."""
        script = [call("see"), *steps]

        def responder(body):
            done = len(tool_results(body))
            if body["messages"][1]["content"].startswith("The record") or body["messages"][1]["content"] == "go on":
                return say("Carried on.")
            if done < len(script):
                return script[done]
            self.status_between = self.hub.state()["status"]
            self.thinking.set()
            self.held.wait(60)
            return say("Done.")
        self.thinking = threading.Event()
        self.model.responder = responder
        self.engine.start("make a new note", via="typed")

    def line(self):
        return [card["text"] for card in self.cards("stopped")]

    def test_the_step_that_runs_is_named_and_gone_after_it(self):
        self.task(call("click", on="B1", label="New Note"))
        self.assertTrue(self.thinking.wait(60))
        self.assertEqual(self.status, ["Clicking New Note"])
        self.assertEqual(self.status_between, "Thinking")

    def test_a_stop_says_how_far_it_got_and_the_next_command_knows(self):
        self.task(call("click", on="B1", label="New Note"))
        self.assertTrue(self.thinking.wait(60))
        self.engine.stop()
        line = "Stopped after 1 step. The last one: clicked New Note. Say go on to pick it up."
        self.assertEqual(self.line(), [line])
        self.assertEqual(self.run_lines()[-1]["answer"], line)
        self.assertEqual(self.run_lines()[-1]["outcome"], "stopped")
        self.held.set()
        asked = len(self.model.requests)
        self.engine.start("go on", via="typed")
        self.wait_done()
        told = self.model.requests[asked]["messages"][1]["content"]
        self.assertIn(f'The owner stopped you before this was finished. Lurch showed them: "{line}"', told)
        self.assertEqual(self.line(), [])                    # the new command takes it off the bubble

    def test_a_stop_while_the_parts_are_checked_keeps_the_answer(self):
        reached = threading.Event()

        def responder(body):
            if not tool_results(body):
                return call("click", on="B1", label="New Note")
            if "Lurch adds this before your answer" not in str(body["messages"][-1]["content"]):
                return say("2 of 2 notes are made.")
            self.status_between = self.hub.state()["status"]
            reached.set()
            self.held.wait(60)
            return say("Done.")
        self.model.responder = responder
        self.engine.start("make these 2 notes", via="typed")
        self.assertTrue(reached.wait(60))
        self.assertEqual(self.status_between, "Checking every part")
        self.engine.stop()
        self.assertEqual(self.line(), ["Stopped after 1 step, while every part was being checked. The last one: clicked New "
                                       'Note. The answer until then: "2 of 2 notes are made." Say go on to pick it up.'])

    def test_a_stop_leaves_the_line_about_a_note(self):
        self.task(call("save_note", text="milk and eggs"))
        self.assertTrue(self.thinking.wait(60))
        self.assertEqual([c["text"] for c in self.cards("noted")], ["Noted: milk and eggs"])
        self.engine.stop()
        self.assertEqual([c["text"] for c in self.cards("noted")], ["Noted: milk and eggs"])
        self.assertEqual(self.line(), ["Stopped after 1 step. The last one: saved a note. Say go on to pick it up."])

    def test_a_stop_during_a_step_says_that_it_may_have_gone_through(self):
        self.block = True
        self.task(call("click", on="B1", label="New Note"))
        self.assertTrue(self.acting.wait(60))
        self.engine.stop()
        self.assertEqual(self.line(), ["Stopped before the first step was done. It was clicking New Note, which may have "
                                       "gone through. Say go on to pick it up."])

    def test_a_stop_at_a_card_names_the_step_that_waited(self):
        self.task(call("click", on="B1", label="New Note"), call("click", on="B2", label="Send"))
        self.wait_for(lambda: self.cards("confirm"), what="the card")
        self.engine.stop()
        self.assertEqual(self.line(), ["Stopped after 1 step. The last one: clicked New Note. Clicking Send was still "
                                       "waiting for your Go, so it wasn't done. Say go on to pick it up."])
        self.assertEqual(self.cards("confirm"), [])

    def test_a_spoken_stop_says_it_too(self):
        self.task()
        self.assertTrue(self.thinking.wait(60))
        self.engine.start("stop", via="mic")
        self.assertEqual(self.line(), ["Stopped before the first step was done. Say go on to pick it up."])


class Placed(AppBackend):
    """A dry-run screen that knows where its window and its elements are."""

    def window_frame(self):
        return WORK

    def spot_of(self, element, point=None):
        return {"B1": NEW_NOTE}.get(element)


class Places(Base):
    def test_the_bubble_hears_where_a_step_acts_and_which_window_it_is_in(self):
        backend = Placed()
        engine = tv.Engine(settings=self.settings, backend=backend, port=0, app_key="k")
        self.addCleanup(engine.stop)
        hub = engine.hub
        self.assertEqual(hub.state()["place"], {"task": "", "avoid": None, "window": None})
        during, act = [], backend.act

        def acted(tool, args):
            during.append(hub.state()["place"])
            return act(tool, args)
        backend.act = acted
        self.model.script = [call("see"), call("click", on="B1", label="New Note"), say("Made it.")]
        run = engine.start("make a new note", via="typed")["run_id"]
        self.wait_for(lambda: not hub.state()["running"], what="the run to end")
        self.assertEqual(during, [{"task": run, "avoid": list(NEW_NOTE), "window": list(WORK)}])
        self.assertEqual(hub.state()["place"], {"task": "", "avoid": None, "window": list(WORK)})
        self.model.script = [say("Nothing to do.")]
        engine.start("say something", via="typed")
        self.assertIsNone(hub.state()["place"]["window"])       # the next task starts from the owner's place
        self.wait_for(lambda: not hub.state()["running"], what="the run to end")


class RealClicks(Screen):
    def test_the_bubble_is_told_the_spot_before_the_pointer_goes_there(self):
        self.mac.screen.insert(0, window(BUBBLE, [90, 190, 300, 200]))
        told = []
        with mock.patch.object(self.mac, "keep_off", side_effect=lambda frame: told.append((frame, list(self.mac.sent)))):
            self.mac.act("click", {"on": "b1"})
        self.assertEqual(told, [((100, 200, 80, 40), [])])
        self.assertEqual(len(self.mac.sent), 1)                  # its own bubble lay over it, and the click went out

    def test_where_an_element_and_a_point_are(self):
        self.assertEqual(self.mac.spot_of("b1"), (100, 200, 80, 40))
        self.assertEqual(self.mac.spot_of("edge"), (900, 400, 100, 40))       # only the part that shows
        self.assertEqual(self.mac.spot_of(None, (50, 60)), (40, 50, 20, 20))
        self.assertIsNone(self.mac.spot_of("nothing"))
        self.assertEqual(self.mac.window_frame(), (0, 30, 1000, 800))


if __name__ == "__main__":
    unittest.main()
