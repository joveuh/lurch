"""Tests for the bubble work: listening, a sentence that joins a run, "you can stop", the pointer line,
the shortcut setting and the bubble's page. Practice backend and stand-in servers only."""
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
import unittest
import urllib.parse
import wave
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import FAKE_CLAUDE, Base, call, say, tool_results  # noqa: E402
from webtest_folder import REFUSED, WEB  # noqa: E402


def all_text(body):
    return json.dumps(body["messages"])


class JoinTests(Base):
    def slow_run(self, command="open the notes app"):
        self.model.delay = 0.35
        self.engine.start(command, via="mic")
        self.wait_for(lambda: self.model.requests, what="the model's first request")

    def test_a_sentence_spoken_during_a_run_is_in_the_models_next_request(self):
        self.model.script = [call("see"), call("see"), say("Done.")]
        self.slow_run()
        said = "only the ones under 40 dollars"
        res = self.engine.start(said, via="mic")
        self.assertEqual(res["joined"], 1)
        self.assertEqual(self.hub.state()["run"]["heard"], 1)
        self.wait_done()
        self.assertNotIn(said, all_text(self.model.requests[0]))
        self.assertIn(said, all_text(self.model.requests[1]))                # joined before the next request
        self.assertIn("A correction: follow it at once", all_text(self.model.requests[1]))
        line = self.run_lines()[-1]
        self.assertEqual((line["joined"], line["missed"], line["outcome"], line["via"]), (1, 0, "done", "mic"))

    def test_several_sentences_all_join(self):
        self.model.script = [call("see"), call("see"), call("see"), say("Done.")]
        self.slow_run()
        self.engine.start("make it wave shaped", via="mic")
        self.engine.start("and arriving before Christmas", via="mic")
        self.wait_done()
        sent = all_text(self.model.requests[-1])
        self.assertIn("make it wave shaped", sent)
        self.assertIn("and arriving before Christmas", sent)
        self.assertEqual(self.run_lines()[-1]["joined"], 2)

    def test_a_sentence_that_comes_with_the_final_answer_does_not_end_the_run(self):
        self.model.script = [say("All finished."), say("Changed it as you said.")]
        self.slow_run()
        self.engine.start("wait, make it blue", via="mic")
        self.wait_done()
        self.assertEqual(len(self.model.requests), 2)
        self.assertIn("make it blue", all_text(self.model.requests[1]))
        self.assertEqual([c["text"] for c in self.cards("answer")], ["Changed it as you said."])
        self.assertEqual(self.run_lines()[-1]["joined"], 1)

    def test_a_typed_sentence_during_a_run_is_still_refused(self):
        self.model.script = [call("see"), say("Done.")]
        self.slow_run()
        with self.assertRaises(tv.Busy):
            self.engine.start("something else", via="typed")
        self.wait_done()

    def test_the_claude_runner_gets_the_sentence_with_the_next_tool_result(self):
        run = tv.Run("find a pillow", "mic", "Claude", self.settings)
        self.hub.run = run
        run.add_note("under 40 dollars")
        result = self.engine.tools.execute(run, "see", {})
        self.assertIn('The owner went on talking: "under 40 dollars"', result["text"])
        self.assertIn("Frontmost app", result["text"])
        self.assertEqual((run.joined, run.heard), (1, 1))
        self.assertNotIn("went on talking", self.engine.tools.execute(run, "see", {})["text"])   # said once

    def test_a_sentence_that_comes_too_late_for_a_task_is_the_next_command(self):
        # on 2026-12-22 the owner spoke while Claude was already writing its answer, and the sentence was lost
        self.settings.update({"quick_commands": True})
        self.model.script = [say("Found it.")]
        act, let_go = self.backend.act, threading.Event()
        self.backend.act = lambda *args, **kw: (let_go.wait(10), act(*args, **kw))[1]
        self.engine.start("open Notes", via="mic")                           # a plain command: no model reads what comes now
        self.assertIn("joined", self.engine.start("find my shopping list", via="mic"))
        let_go.set()
        self.wait_for(lambda: len(self.run_lines()) == 2, what="the second command to end")
        first, second = self.run_lines()
        self.assertEqual((first["command"], first["outcome"], first["joined"], first["missed"]), ("open Notes", "done", 0, 0))
        self.assertEqual((second["command"], second["via"], second["outcome"]), ("find my shopping list", "mic", "done"))

    def test_a_stop_drops_a_sentence_that_was_still_waiting(self):
        self.model.script = [call("see"), say("Done.")]
        self.slow_run()
        self.engine.start("make it blue", via="mic")
        self.engine.start("stop", via="mic")
        self.wait_done()
        time.sleep(0.3)
        self.assertEqual([line["outcome"] for line in self.run_lines()], ["stopped"])

    def test_a_sentence_never_delivered_is_counted_as_missed(self):
        self.model.script = [say("Done.")]
        self.engine.start("open notes", via="mic")
        self.wait_done()
        run = self.hub.run
        run.add_note("too late")
        self.engine._record(run, "done", "")
        self.assertEqual(self.run_lines()[-1]["missed"], 1)


class StopTests(Base):
    def run_then(self, phrase):
        self.model.delay = 0.3
        self.model.script = [call("see"), call("see"), say("Done.")]
        self.engine.start("find a contour pillow", via="mic")
        self.wait_for(lambda: self.model.requests, what="the first request")
        self.hub.set_listening(True)
        res = self.engine.start(phrase, via="mic")
        self.wait_done()
        return res

    def test_words_with_a_stop_in_them_are_no_stop(self):
        for said in ("and that's where the bus stop is", "don't stop", "no don't stop", "stop by the store", "wait"):
            self.assertFalse(tv.is_stop_phrase(said), said)

    def test_you_can_stop_ends_the_run_as_stopped(self):
        for phrase in ("Stop.", "You can stop.", "Thanks, you can stop.", "Stop, stop, stop!", "No, stop.",
                       "Oh no, wait, stop it, stop it!"):
            with self.subTest(phrase=phrase):
                self.hub.run = None
                self.model.requests.clear()
                self.run_lines().clear()
                res = self.run_then(phrase)
                self.assertEqual(res, {"stopped": True})
                self.assertEqual(self.run_lines()[-1]["outcome"], "stopped")
                self.assertFalse(self.hub.state()["listening"])               # and the microphone closes
                self.assertEqual(self.hub.state()["run"]["state"], "stopped")

    def test_a_longer_sentence_with_stop_in_it_is_not_a_stop(self):
        self.model.delay = 0.3
        self.model.script = [call("see"), say("Done.")]
        self.engine.start("find a contour pillow", via="mic")
        self.wait_for(lambda: self.model.requests, what="the first request")
        res = self.engine.start("stop looking at the cervical ones", via="mic")
        self.assertEqual(res["joined"], 1)
        self.wait_done()
        self.assertEqual(self.run_lines()[-1]["outcome"], "done")

    def test_you_can_stop_with_nothing_running_closes_the_microphone(self):
        self.hub.set_listening(True)
        self.assertEqual(self.engine.start("thanks you can stop", via="mic"), {"stopped": False})
        self.assertFalse(self.hub.listening)
        self.assertEqual(self.run_lines(), [])


class ListeningTests(Base):
    def test_listening_is_in_the_state_and_set_over_http(self):
        self.assertFalse(self.hub.state()["listening"])
        status, body, _ = self.http("POST", "/voice/listening", {"on": True})
        self.assertEqual((status, json.loads(body)), (200, {"listening": True}))
        self.assertTrue(self.hub.state()["listening"])
        self.http("POST", "/voice/stop", {"listening": False})
        self.assertFalse(self.hub.state()["listening"])

    def test_listening_needs_the_token(self):
        status, _, _ = self.http("POST", "/voice/listening", {"on": True}, token=False)
        self.assertEqual(status, 403)
        self.assertFalse(self.hub.listening)

    def test_listening_closes_itself_after_quiet_minutes(self):
        self.settings.update({"mic_quiet_minutes": 1})
        self.hub.set_listening(True)
        self.assertTrue(self.hub.state()["listening"])
        self.hub.listen_since = time.time() - 61
        self.assertFalse(self.hub.state()["listening"])

    def test_listening_goes_on_while_the_owner_reads_for_10_minutes(self):
        path = Path(self.tmp) / "saved-before.json"            # a file from before holds the 3 minutes it used to be
        path.write_text(json.dumps({"listen_idle_minutes": 3, "voice_confirm": False}))
        saved = tv.Settings(path)
        self.assertEqual((saved["mic_quiet_minutes"], saved["voice_confirm"]), (15, False))
        self.hub.settings = saved
        self.hub.set_listening(True)
        self.hub.listen_since = time.time() - 10 * 60
        self.assertTrue(self.hub.state()["listening"])

    def test_listening_stays_open_while_a_run_is_under_way(self):
        self.settings.update({"mic_quiet_minutes": 1})
        self.model.delay = 0.4
        self.engine.start("open notes", via="mic")
        self.hub.set_listening(True)
        self.hub.listen_since = time.time() - 600
        self.assertTrue(self.hub.state()["listening"])
        self.wait_done()

    def test_the_bubble_page_is_served_like_the_app_page(self):
        status, body, headers = self.http("GET", "/bubble", token=False)
        self.assertEqual(status, 200)
        self.assertIn(self.engine.token, body)
        self.assertNotIn("__LURCH_TOKEN__", body)
        status, _, _ = self.http("GET", "/bubble", token=False, headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)


class TitleTests(Base):
    def test_the_model_writes_the_title_and_the_first_step_never_waits_for_it(self):
        self.model.title_reply = "Find a contour pillow"
        self.model.delay = 0.3
        self.model.script = [call("see"), call("see"), say("Done.")]
        self.engine.start("Open Amazon.ca and search for a memory foam contour pillow", via="mic")
        self.wait_for(lambda: self.model.requests, what="the model's first request")
        self.assertEqual(self.model.title_requests, [])                      # no title request before a step is done
        self.assertEqual(self.hub.state()["run"]["title"], "")               # the pill reads "Working"
        self.wait_for(lambda: self.hub.state()["run"]["title"], what="the title")
        self.assertEqual(self.hub.state()["run"]["title"], "Find a contour pillow")
        self.assertEqual(len(self.model.title_requests), 1)
        sent = all_text(self.model.title_requests[0])
        self.assertIn("Open Amazon.ca and search for a memory foam contour pillow", sent)
        self.assertNotIn("tools", self.model.title_requests[0])
        self.wait_done()
        self.assertEqual(len(self.model.requests), 3)                        # the run's own calls are unchanged

    def test_no_usable_title_leaves_the_pill_on_working(self):
        self.model.title_reply = "Here is a title for that task"
        self.model.delay = 0.2
        self.model.script = [call("see"), say("Done.")]
        self.engine.start("open the notes app and write a list", via="mic")
        self.wait_for(lambda: self.model.title_requests, what="the title request")
        time.sleep(0.3)
        self.assertEqual(self.hub.state()["run"]["title"], "")               # never "Open the notes app and"
        self.wait_done()
        self.assertEqual(self.hub.state()["run"]["title"], "")

    def test_a_title_is_a_verb_first_line_of_at_most_5_words(self):
        self.assertEqual(tv.clean_title("Find a contour pillow"), "Find a contour pillow")
        self.assertEqual(tv.clean_title('  "Find a contour pillow."  '), "Find a contour pillow")
        self.assertEqual(tv.clean_title("Title: open the notes app"), "Open the notes app")
        self.assertEqual(tv.clean_title("<think>hm</think>Compare two pillows"), "Compare two pillows")
        for bad in ("", "Pillow", "A contour pillow search", "I will find pillows", "Find a memory foam contour pillow",
                    "Find pillows <b>now</b>"):
            self.assertEqual(tv.clean_title(bad), "", bad)

    def test_the_title_never_shows_typed_text_and_the_model_is_never_sent_it(self):
        self.model.title_reply = "Type hunter2 password"
        self.model.delay = 0.2
        self.model.script = [call("see"), say("Done.")]
        self.engine.start("type hunter2 and then press tab", via="mic")
        self.wait_for(lambda: self.model.title_requests, what="the title request")
        self.assertNotIn("hunter2", all_text(self.model.title_requests[0]))
        self.assertIn("type (26 characters)", all_text(self.model.title_requests[0]))
        self.wait_done()
        self.assertEqual(self.hub.state()["run"]["title"], "")               # a title that repeats it is dropped
        self.assertNotIn("hunter2", json.dumps(self.hub.state()))

    def test_a_plain_command_asks_for_no_title(self):
        self.model.title_reply = "Open the notes app"
        self.engine.start("open Notes", via="typed")
        self.wait_done()
        time.sleep(0.2)
        self.assertEqual(self.model.title_requests, [])


class ClaudeTitleTests(Base):
    def setUp(self):
        super().setUp()
        fake = Path(self.tmp) / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        self.seen = Path(self.tmp) / "claude-args.json"
        os.environ["FAKE_CLAUDE_LOG"] = str(self.seen)
        os.environ["FAKE_CLAUDE_TITLE"] = "Find a contour pillow"
        self.settings.update({"source": "claude", "claude_bin": str(fake)})

    def tearDown(self):
        os.environ.pop("FAKE_CLAUDE_TITLE", None)
        super().tearDown()

    def test_the_claude_runner_asks_a_second_short_call_with_no_tools(self):
        run = tv.Run("open Amazon and find a contour pillow", "mic", "Claude", self.settings)
        run.looks = 1                                                         # its first step is on the screen
        self.hub.run = run
        self.engine._write_title(run)
        self.assertEqual(run.model_title, "Find a contour pillow")
        seen = json.loads(Path(str(self.seen) + ".title").read_text())
        self.assertEqual(seen["prompt"], "open Amazon and find a contour pillow")
        self.assertEqual(seen["args"][seen["args"].index("--system-prompt") + 1], tv.TITLE_PROMPT)
        self.assertNotIn("--mcp-config", seen["args"])
        self.assertEqual(seen["args"][seen["args"].index("--tools") + 1], "")

    def test_an_unusable_claude_title_keeps_the_pill_on_working(self):
        os.environ["FAKE_CLAUDE_TITLE"] = "Sure!"
        run = tv.Run("open Amazon and find a contour pillow", "mic", "Claude", self.settings)
        run.looks = 1
        self.hub.run = run
        self.engine._write_title(run)
        self.assertEqual(run.model_title, "")


class PointerTests(Base):
    def setUp(self):
        super().setUp()
        self.backend.frames = {"B1": [10, 10, 100, 30], "B2": [10, 60, 100, 30], "T1": [0, 100, 400, 300],
                               "T2": [150, 10, 200, 30]}

    def test_the_look_names_the_element_under_the_pointer(self):
        self.backend.mouse = (20, 70)
        self.model.script = [call("see"), say("It is Send.")]
        self.engine.start("press this one")
        self.wait_done()
        seen = tool_results(self.model.requests[-1])[0]
        self.assertIn('Mouse pointer: over B2  button  Send', seen)
        self.assertEqual(seen.count("Mouse pointer"), 1)
        self.assertLess(seen.index("Frontmost app"), seen.index("Mouse pointer"))
        self.assertLess(seen.index("Mouse pointer"), seen.index("Elements"))

    def test_the_smallest_element_under_the_tip_wins(self):
        self.backend.frames["B1"] = [0, 110, 50, 20]            # a button lying on the big text area
        self.backend.mouse = (10, 115)
        self.assertIn("over B1  button  New Note", self.backend.see()["text"])

    def test_a_pointer_over_nothing_says_so(self):
        self.backend.mouse = (900, 900)
        self.assertIn("Mouse pointer: over no listed element.", self.backend.see()["text"])

    def test_no_pointer_no_line(self):
        self.backend.mouse = None
        self.assertNotIn("Mouse pointer", self.backend.see()["text"])

    def test_a_password_fields_typed_value_is_never_named(self):
        self.backend.app = "Safari"
        self.backend.frames = {"T3": [0, 0, 100, 20]}
        self.backend.mouse = (5, 5)
        self.assertIn("over T3  secure text field  Password", self.backend.see()["text"])

    def test_frames_are_read_from_a_look_in_either_shape(self):
        data = {"data": {"ui_elements": [
            {"id": "elem_1", "role": "button", "label": "Add", "frame": [[10, 20], [30, 40]]},
            {"id": "elem_2", "role": "button", "label": "Buy", "frame": [5, 6, 7, 8]},
            {"id": "elem_3", "role": "button", "label": "Odd", "frame": "nonsense"}]}}
        got = {e["id"]: e.get("frame") for e in tv.elements_from_json(data)}
        self.assertEqual(got, {"elem_1": [10.0, 20.0, 30.0, 40.0], "elem_2": [5.0, 6.0, 7.0, 8.0], "elem_3": None})


class ShortcutTests(Base):
    def test_the_default_is_control_option_space(self):
        self.assertEqual(self.settings["shortcut"], "ctrl+option+space")
        self.assertEqual(self.hub.state()["shortcut"], "ctrl+option+space")

    def test_it_changes_only_in_the_settings_file(self):
        status, body, _ = self.http("POST", "/voice/settings", {"shortcut": "cmd+shift+k"})
        self.assertEqual(status, 400)
        self.assertIn("settings.json", body)
        self.assertEqual(self.settings["shortcut"], "ctrl+option+space")
        self.assertEqual(self.settings.update({"shortcut": "Command+Shift+K"}), [])
        self.assertEqual(self.settings["shortcut"], "cmd+shift+k")

    def test_a_shortcut_that_cannot_work_is_refused(self):
        for bad in ("space", "ctrl+", "ctrl+enter", "banana+space", "ctrl+f13", ""):
            with self.subTest(bad=bad):
                self.assertTrue(self.settings.update({"shortcut": bad}))
                self.assertEqual(self.settings["shortcut"], "ctrl+option+space")


class GateTests(Base):
    def test_a_send_still_waits_for_go_with_listening_on_and_the_spoken_words_still_answer(self):
        self.hub.set_listening(True)
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent it.")]
        self.engine.start("send the note", via="mic")
        card = self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a Go card")
        self.assertEqual([b["id"] for b in card["buttons"]], ["go", "cancel"])
        self.assertEqual(self.backend.calls, [])
        res = self.engine.start("go ahead", via="mic")              # an answer, not a sentence for the model
        self.assertEqual(res["reply"], "go")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertEqual(self.run_lines()[-1]["joined"], 0)

    def test_a_spoken_no_cancels_and_is_not_added_to_the_task(self):
        self.model.script = [call("see"), call("click", on="B3", label="Delete"), say("Left it.")]
        self.engine.start("delete the note", via="mic")
        self.wait_for(lambda: self.cards("confirm"), what="a Go card")
        self.assertEqual(self.engine.start("no", via="mic")["reply"], "cancel")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])


class MessageTests(Base):
    """The same message again takes the place of the one on screen, and a missing permission carries its short words."""

    def shown(self):
        return [(c["kind"], c["text"]) for c in self.hub.state()["cards"]]

    def test_the_same_message_again_replaces_the_one_still_showing(self):
        first = self.hub.add_card("error", "No model answered.")
        self.hub.add_card("answer", "Sent it.")
        again = self.hub.add_card("error", "No model answered.")
        self.assertEqual(self.shown(), [("answer", "Sent it."), ("error", "No model answered.")])
        cards = self.hub.state()["cards"]
        self.assertEqual(cards[-1]["id"], again.id)                           # the new one, with its new time
        self.assertFalse(first.open)

    def test_2_long_answers_that_differ_at_the_end_both_stay(self):
        start = "word " * 60
        self.hub.add_card("answer", start + "one")
        self.hub.add_card("answer", start + "two")
        self.assertEqual(len(self.shown()), 2)

    def test_a_question_that_waits_is_never_replaced(self):
        self.hub.add_card("question", "Which colour?")
        self.hub.add_card("question", "Which colour?")
        self.assertEqual(len(self.shown()), 2)

    def test_a_permission_message_carries_its_words_without_the_menu(self):
        with mock.patch.object(tv, "STARTED_BY_APP", True):
            both = tv.permission_sentence(["Screen Recording", "Accessibility"])
        self.hub.add_card("error", both)
        self.hub.add_card("error", "No model answered.")
        self.hub.add_card("error", tv.permission_sentence(["Accessibility"]))       # not started by the app
        self.assertEqual([c["setup"] for c in self.hub.state()["cards"]],
                         ["Screen Recording and Accessibility are off for Lurch, so it can't see or use your screen.",
                          None, None])


class BuildTests(Base):
    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "needs swiftc on a Mac")
    def test_swiftc_builds_the_bubble_with_its_microphone_line_and_the_command_says_so(self):
        out = Path(self.tmp) / "bubble" / "lurch-overlay"
        proc = subprocess.run([sys.executable, str(Path(tv.__file__)), "bubble", "--build-only"],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(out.exists())
        self.assertIn(b"NSMicrophoneUsageDescription", out.read_bytes())
        stamp = out.stat().st_mtime_ns
        again = subprocess.run([sys.executable, str(Path(tv.__file__)), "bubble", "--build-only"],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(again.returncode, 0)
        self.assertEqual(out.stat().st_mtime_ns, stamp)                  # not built again when nothing changed

    def test_no_swiftc_says_what_to_install(self):
        with mock.patch("shutil.which", return_value=None):
            program, why = tv.build_overlay(Path(self.tmp) / "x" / "lurch-overlay")
        self.assertIsNone(program)
        self.assertIn("xcode-select --install", why)


WAV = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\0" * 40


class HearingTests(Base):
    """What the bubble's microphone hears: a sentence with a pause in it is 1 command, and nothing asks for typing."""

    def setUp(self):
        super().setUp()
        self.words = []
        self.engine.transcribe = lambda wav: self.words.pop(0)

    def hear(self, said, before=None):
        self.words.append(said)
        headers = {"X-Lurch-Before": urllib.parse.quote(before)} if before else {}
        status, body, _ = self.http("POST", "/voice/words", raw=WAV, headers=headers)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_a_sentence_that_stops_in_the_middle_is_told_from_a_whole_one(self):
        for text in ("All right. Open", "And", "Open the", "go to", "search for", "and then", "open", "please close", "log into",
                     "I want you to open", "um", "open Chrome um", "turn on", "what is the", "Lurch, open", "find", "open Chrome,",
                     "scroll to\u2026", "why don\u2019t you", "Why don't you Okay,", "can you", "could you search for?", "show me how to",
                     "All right, Dirks, why don't you open Google Chrome and open?"):
            self.assertTrue(tv.is_unfinished(text), text)
        for text in ("minimize the Claude window.", "open Chrome and log into LinkedIn.com", "sign in", "log in", "zoom in",
                     "turn it on", "go on", "leave it open", "what is this for", "Who is this from?", "scroll down", "press enter",
                     "undo that", "the blue one", "no", "yes", "stop", "play", "send", "save", "call her", "find my notes",
                     "\u00f6ffne den Browser", "abre la ventana", "why don't you open Notes?", "What can you do?", "Why?",
                     "can you tell me what this is for?", "tell me who this is from"):
            self.assertFalse(tv.is_unfinished(text), text)

    def test_words_alone_start_nothing(self):
        out = self.hear("open Safari")
        self.assertEqual((out["heard"], out["unfinished"], out["now"]), ("open Safari", False, False))
        self.assertGreaterEqual(out["seconds"], 0)
        self.assertIsNone(self.hub.run)

    def test_the_words_are_joined_to_the_ones_before(self):
        out = self.hear("and log into LinkedIn, caf\u00e9 \U0001f600", before="Open Chr\u00f6me")
        self.assertEqual(out["heard"], "Open Chr\u00f6me and log into LinkedIn, caf\u00e9 \U0001f600")
        self.assertTrue(self.hear("um", before="open")["unfinished"])
        self.assertEqual(self.hear("", before="open the")["heard"], "open the")            # a noise: what was held stays held

    def test_a_stop_goes_alone_and_at_once(self):
        out = self.hear("Stop.", before="go to the")
        self.assertEqual((out["heard"], out["now"]), ("Stop.", True))

    def test_a_lone_and_or_okay_is_no_command(self):
        for text in ("And", "Okay.", "Hey Lurch", "Hey Lurge.", "Thank you.", "um", "Why don\u2019t you Okay,", "Can you"):
            self.assertTrue(self.hear(text)["unfinished"], text)
            self.assertEqual(self.engine.start(text, via="mic"), {"ignored": True}, text)
        self.assertIsNone(self.hub.run)

    def test_the_words_take_a_wav_and_a_token(self):
        self.assertEqual(self.http("POST", "/voice/words", raw=b"no sound")[0], 400)
        self.assertEqual(self.http("POST", "/voice/words", raw=WAV, token=False)[0], 403)

    def test_a_spoken_answer_reaches_the_question_even_a_short_one(self):
        self.model.script = [call("ask_user", question="This one?"), say("Done.")]
        self.engine.start("pick one of them", via="mic")
        self.wait_for(lambda: self.hub.run.question)
        self.assertFalse(self.hear("okay")["unfinished"])                                # an answer now, not a stray word
        self.engine.start("okay", via="mic")
        self.wait_done()
        self.assertIn("okay", json.dumps(self.model.requests[-1]))

    def test_a_sentence_spoken_while_a_go_waits_joins_the_task_and_answers_nothing(self):
        self.model.script = [call("see"), call("click", on="B2", label="Send"), say("Sent it.")]
        self.engine.start("send the note", via="mic")
        self.wait_for(lambda: self.hub.waiting_confirm(self.hub.run))
        self.assertIn("joined", self.engine.start("change the title to Friday first", via="mic"))
        self.assertTrue(self.hub.waiting_confirm(self.hub.run))                         # still waiting for a Go
        time.sleep(0.45)                                    # a yes said before the card could be read isn't one
        self.assertTrue(self.hear("go")["now"])
        self.engine.start("go", via="mic")
        self.wait_done()
        self.assertEqual([c[0] for c in self.backend.calls], ["click"])
        self.assertIn("change the title to Friday first", json.dumps(self.model.requests[-1]))

    def test_the_time_speech_to_text_took_is_kept_with_the_command(self):
        for given, kept in ((0.41, 0.41), ("0.41", None), (True, None), (None, None)):
            self.http("POST", "/voice/command", {"text": "which app is in front", "via": "mic", "speech_seconds": given})
            self.wait_done()
            self.assertEqual(self.run_lines()[-1]["speech_seconds"], kept, given)

    def test_a_recording_gets_a_second_of_quiet_in_front(self):
        def recording(rate=16000, channels=1, width=2, sound=b"\x01\x02" * 800):
            out = io.BytesIO()
            with wave.open(out, "wb") as f:
                f.setnchannels(channels)
                f.setsampwidth(width)
                f.setframerate(rate)
                f.writeframes(sound)
            return out.getvalue()
        for rate, channels in ((16000, 1), (48000, 2)):
            with wave.open(io.BytesIO(tv.quiet_first(recording(rate, channels)))) as f:
                self.assertEqual((f.getframerate(), f.getnchannels(), f.getsampwidth()), (rate, channels, 2))
                sound = f.readframes(f.getnframes())
            self.assertEqual(sound, b"\0" * (rate * channels * 2) + b"\x01\x02" * 800)
        for left_alone in (recording(width=1), WAV, b"RIFF\0\0\0\0WAVE", b""):
            self.assertEqual(tv.quiet_first(left_alone), left_alone)

    def test_the_model_is_told_that_the_owner_speaks(self):
        ask = next(t for t in tv.TOOLS if t["name"] == "ask_user")
        self.assertIn("speaking", ask["description"])
        self.assertIn("sounds closest", tv.SYSTEM_PROMPT)
        self.assertNotIn("types it", tv.SYSTEM_PROMPT)


class StandInServer:
    """Answers /voice/health the way a running Lurch server does, with the fields a test gives it."""

    def __init__(self, health):
        outer = self
        self.health = health
        self.paths = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.paths.append(self.path)
                data = json.dumps(outer.health).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = tv.LocalServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class OlderServerTests(Base):
    """`app` and `bubble` use a server that is already running. One started from older code is named, not used."""

    def serve_as(self, health):
        server = StandInServer(health)
        self.addCleanup(server.close)
        self.assertNotEqual(server.port, tv.DEFAULT_PORT)                    # nothing here touches the real server's port
        return server

    def run_command(self, name, port):
        import argparse
        import contextlib
        import io
        out = io.StringIO()
        opened, launched = [], []
        args = argparse.Namespace(port=port, dry_run=False, no_open=False, auto_mode=None, build_only=False)
        program = Path(self.tmp) / "lurch-overlay"
        child = mock.Mock()
        child.poll.return_value = 0
        with contextlib.redirect_stdout(out), \
                mock.patch.object(tv, "build_overlay", return_value=(program, "")), \
                mock.patch.object(tv.subprocess, "run", side_effect=lambda argv, **kw: opened.append(argv)), \
                mock.patch.object(tv.subprocess, "Popen", side_effect=lambda argv, **kw: launched.append(argv) or child):
            code = getattr(tv, "cmd_" + name)(args)
        return code, out.getvalue(), opened, launched

    def test_a_server_that_reports_no_code_is_an_older_copy_and_is_named(self):
        server = self.serve_as({"ok": True, "version": "0.2.0", "backend": "dry-run"})     # what an older running copy answers
        for name in ("app", "bubble"):
            code, said, opened, launched = self.run_command(name, server.port)
            self.assertEqual(code, 1, name)
            self.assertIn("older code than the files on disk", said)
            self.assertIn("python3 lurch.py quit", said)
            self.assertIn("then run the same command again", said)
            self.assertIn(f"--port {server.port}", said)
            self.assertEqual((opened, launched), ([], []), name)             # no page, no bubble
        self.assertEqual(set(server.paths), {"/voice/health"})               # it was only asked who it is

    def test_a_server_started_from_other_code_than_the_file_on_disk_is_named(self):
        server = self.serve_as({"ok": True, "version": "0.2.0", "backend": "dry-run", "code": "0123456789abcdef"})
        for name in ("app", "bubble"):
            code, said, opened, launched = self.run_command(name, server.port)
            self.assertEqual(code, 1, name)
            self.assertIn("older code than the files on disk", said)
            self.assertEqual((opened, launched), ([], []), name)

    def test_a_server_started_from_the_current_file_is_used_as_before(self):
        server = self.serve_as({"ok": True, "version": tv.VERSION, "backend": "dry-run", "code": tv.code_version()})
        code, said, opened, launched = self.run_command("app", server.port)
        self.assertEqual(code, 0)
        self.assertIn("is already running", said)
        self.assertNotIn("older code", said)
        self.assertEqual(len(opened), 1)                                     # the page is opened
        code, said, opened, launched = self.run_command("bubble", server.port)
        self.assertEqual(code, 0)
        self.assertIn("The bubble is up", said)
        self.assertEqual(launched[0][0], str(Path(self.tmp) / "lurch-overlay"))
        self.assertEqual(launched[0][1], str(server.port))

    def test_the_real_server_reports_the_code_it_runs(self):
        status, body, _ = self.http("GET", "/voice/health", token=False)
        self.assertEqual(json.loads(body)["code"], tv.LOADED_CODE)
        self.assertEqual(tv.LOADED_CODE, tv.code_version())


HERE = Path(__file__).resolve().parent


@unittest.skipUnless(WEB and Path(WEB, "node_modules", "jsdom").exists() and shutil.which("node"),
                     REFUSED or "set LURCH_WEBTEST to a folder where `npm install jsdom` was run")
class BubblePageTests(Base):
    """The bubble's page in a stand-in browser, driven by the server's real status events."""

    def setUp(self):
        super().setUp()
        self.said = Path(self.tmp) / "said.txt"
        stt = Path(self.tmp) / "stt.sh"                      # stands in for Handy: prints what the test "said"
        stt.write_text(f'#!/bin/sh\ncat "{self.said}"\n')
        stt.chmod(stt.stat().st_mode | stat.S_IEXEC)
        self.settings.update({"transcribe_cmd": [str(stt), "{wav}"]})
        self.model.delay = 0.5
        self.model.title_reply = "Find a contour pillow"

        def responder(body):
            done = sum(1 for m in body["messages"] if m["role"] == "tool")
            if body["messages"][1]["content"] == "find a contour pillow":
                return [call("see"), call("click", on="B2", label="Send"), say("Sent it.")][min(done, 2)]
            if body["messages"][1]["content"] == "Delete the note.":
                return [call("see"), call("click", on="B3", label="Delete"), say("Deleted it.")][min(done, 2)]
            if body["messages"][1]["content"] == "ask me something":
                return [call("ask_user", question="Which colour?"), say("You said blue.")][min(done, 1)]
            if body["messages"][1]["content"] in ("control computer", "look at the screen"):
                return call("see")
            return say("Said something.")
        self.model.responder = responder
        see, off = self.backend.see, {"control computer": "Accessibility", "look at the screen": "Screen Recording"}

        def look(*args, **kwargs):                           # these 2 commands find a permission off
            name = off.get(self.hub.run.text)
            if name:
                raise tv.MissingPermission(tv.permission_sentence([name]), "practice")
            return see(*args, **kwargs)
        self.backend.see = look
        made_by_app = mock.patch.object(tv, "STARTED_BY_APP", True)
        made_by_app.start()
        self.addCleanup(made_by_app.stop)

    def test_the_bubble_shows_each_state_from_the_servers_real_events(self):
        shutil.copy(HERE / "web" / "bubble_page.test.mjs", Path(WEB) / "bubble_page.test.mjs")
        proc = subprocess.run(["node", "bubble_page.test.mjs", self.engine.base_url, str(self.said)], cwd=WEB,
                              capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("bubble page: all checks passed", proc.stdout)
        runs = [r for r in self.run_lines() if r["command"] == "find a contour pillow"]
        self.assertEqual((runs[0]["via"], runs[0]["joined"], runs[0]["outcome"]), ("mic", 1, "done"))
        self.assertIn("only the ones under 40 dollars", json.dumps(self.model.requests))
        self.assertEqual([c[0] for c in self.backend.calls], ["click"] * 2)   # Send after its Go, Delete after its word


if __name__ == "__main__":
    unittest.main(verbosity=2)
