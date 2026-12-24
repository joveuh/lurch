"""Speech said to another assistant, such as "Alexa heater off.", reaches no task. Stand-ins only."""
import json
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, say  # noqa: E402


class Names(unittest.TestCase):
    def test_who_was_called(self):
        for heard, who in (("Alexa heater off.", "Alexa"), ("Hey Siri, set a timer", "Hey Siri"),
                           ("Hey, Siri.", "Hey Siri"), ("OK Google, stop", "OK Google"),
                           ("Okay, Google. Lights off.", "Okay Google"), ("hey google", "hey google"),
                           ("Alexa's order is late, open it", ""), ("Ask Alexa what she thinks", ""),
                           ("Hey Lurch, open Google", ""), ("Google contour pillows", ""), ("", "")):
            self.assertEqual(tv.other_assistant(heard), who, heard)


class Speech(Base):
    def test_a_piece_for_another_assistant_is_dropped_and_logged(self):
        for heard, before in (("Alexa heater off.", ""), ("Hey Siri, what time is it?", "open the notes app and")):
            out = self.engine.hearing(heard, before)
            self.assertEqual((out["heard"], out["now"]), ("", False))          # the held words stay as they were
        self.assertEqual(self.engine.start("OK Google, turn it up", via="mic"), {"ignored": True})
        self.assertFalse(self.hub.state()["running"])
        self.assertEqual(self.model.requests, [])
        self.assertEqual([(line["tool"], line["target"], line["outcome"]) for line in self.log_lines()],
                         [("heard", name, "dropped: said to another assistant")
                          for name in ("Alexa", "Hey Siri", "OK Google")])
        self.assertNotIn("heater", Path(self.tmp, "actions.log").read_text())      # only who was called

    def test_it_never_joins_a_running_task(self):
        held = threading.Event()
        self.addCleanup(held.set)

        def responder(body):
            held.wait(60)
            return say("Done.")
        self.model.responder = responder
        self.engine.start("open the notes app", via="mic")
        self.wait_for(lambda: self.model.requests, what="the model's first request")
        self.assertEqual(self.engine.start("Alexa heater off.", via="mic"), {"ignored": True})
        self.assertEqual(self.hub.state()["run"]["heard"], 0)
        held.set()
        self.wait_done()
        self.assertNotIn("heater", json.dumps(self.model.requests))

    def test_what_is_typed_is_the_owners_own(self):
        self.model.script = [say("It is a voice assistant.")]
        self.assertIn("run_id", self.engine.start("Alexa, what is it?", via="typed"))
        self.wait_done()


if __name__ == "__main__":
    unittest.main()
