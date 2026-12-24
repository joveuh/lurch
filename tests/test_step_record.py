"""Tests for the record of what each run did: runs/<run>/steps.jsonl and the answer in runs.jsonl.

On 2026-12-23 a spoken task ended with an answer that nobody could explain, because nothing on disk said what the
model had been told. The record says it, and never what was typed.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import stat
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

LETTER = "Dear Max, I saw your work on harbour maps and would love to talk about it next week"


class StepRecordTests(Base):
    def go(self, *script, command="look at the notes"):
        self.model.script = list(script)
        self.engine.start(command)
        self.wait_done()
        return self.hub.run.id

    def file(self, run):
        return Path(self.tmp) / "runs" / run / "steps.jsonl"

    def lines(self, run):
        return [json.loads(line) for line in self.file(run).read_text(encoding="utf-8").splitlines()]

    def on_disk(self):
        """Every file a run may write to, as 1 text."""
        files = [*Path(self.tmp).glob("runs/*/*"), Path(self.tmp) / "runs.jsonl", Path(self.tmp) / "actions.log"]
        return "\n".join(f.read_text(encoding="utf-8") for f in files if f.is_file())

    def test_each_call_is_written_with_what_the_model_was_told(self):
        run = self.go(call("see"), call("open_app", name="Safari"), call("click", on="Z9", label="Go"), say("Safari is open."))
        told = self.last_tool_results()
        see, opened, missed, end = self.lines(run)
        self.assertEqual([see["tool"], opened["tool"], missed["tool"]], ["see", "open_app", "click"])
        self.assertEqual((opened["args"], missed["args"]), ({"name": "Safari"}, {"on": "Z9", "label": "Go"}))
        # the failed click shows the screen too, so the list that open_app showed is taken out of what the model keeps
        self.assertEqual(missed["result"], told[2])
        self.assertTrue(opened["result"].startswith(told[1].removesuffix(" (an older screen list was removed)")))
        self.assertIn("B1  button  New Note", see["result"])
        self.assertEqual([see["error"], opened["error"], missed["error"]], [False, False, True])
        self.assertTrue(all(isinstance(line["seconds"], float) for line in (see, opened, missed)))
        self.assertEqual((end["outcome"], end["answer"], end["error"]), ("done", "Safari is open.", ""))

    def test_the_answer_is_in_the_runs_line_and_cut_there(self):
        run = self.go(say("word " * 200))
        self.assertEqual(self.run_lines()[-1]["answer"], ("word " * 200)[:400])
        self.assertEqual(self.lines(run)[-1]["answer"], ("word " * 200).strip())

    def test_only_the_owner_can_read_the_files(self):
        (Path(self.tmp) / "runs.jsonl").write_text("")              # as an older version made it
        (Path(self.tmp) / "runs.jsonl").chmod(0o644)
        run = self.go(call("see"), say("ok"))
        for path in (self.file(run), Path(self.tmp) / "runs.jsonl"):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path)

    def test_the_newest_20_runs_are_kept(self):
        runs = [self.go(call("see"), say("ok")) for _ in range(23)]
        left = {f.name for f in (Path(self.tmp) / "runs").iterdir()}
        self.assertEqual(left, set(runs[-20:]))
        self.assertEqual(len(self.run_lines()), 23)

    def test_a_folder_that_holds_something_else_is_left_alone(self):
        first = self.go(say("ok"))
        (self.file(first).parent / "mine.txt").write_text("the owner's")
        for _ in range(20):
            self.go(say("ok"))
        self.assertEqual([f.name for f in self.file(first).parent.iterdir()], ["mine.txt"])

    def test_switched_off_it_keeps_nothing_and_removes_what_was_kept(self):
        self.go(call("see"), say("ok"))
        self.settings.update({"keep_steps": False})
        self.go(call("see"), say("Nothing new."))
        self.assertEqual(list(Path(self.tmp).glob("runs/*/steps.jsonl")), [])
        self.assertEqual(self.run_lines()[-1]["answer"], "")
        self.assertEqual(self.run_lines()[-1]["outcome"], "done")     # the line itself is still there

    def test_typed_text_is_never_written(self):
        run = self.go(call("see"), call("click", on="T1", label="Note body"), call("type_text", text=LETTER), call("see"),
                      say(f'I typed "{LETTER}".'), command="tell Max about the maps")
        typed, seen, end = self.lines(run)[2:]
        self.assertEqual(typed["args"], {"text": f"({len(LETTER)} characters)"})
        self.assertNotIn("harbour", self.on_disk())
        self.assertIn("Note body", seen["result"])                    # the rest of the look is there
        self.assertIn("characters)", seen["result"])
        self.assertIn("characters)", end["answer"])
        run = self.go(call("see"), say("ok"))                         # it still stands in the field at the next task
        self.assertNotIn("harbour", self.on_disk())

    def test_text_typed_in_pieces_is_not_written_either(self):
        self.go(call("see"), call("click", on="T1", label="Note body"), *(call("type_text", text=c) for c in ("73", "91", "55")),
                call("see"), say("Typed."))
        self.assertIn("(6 characters)", self.on_disk())
        self.assertNotIn("739155", self.on_disk())

    def test_text_typed_right_after_other_text_is_not_written_either(self):
        self.backend.typed["Notes"] = "Old words"
        self.go(call("see"), call("click", on="T1", label="Note body"), call("type_text", text="a peculiar word"),
                call("type_text", text="a peculiar word"), call("see"), say("Typed."))
        self.assertIn("Old words(15 characters)", self.on_disk())
        self.assertNotIn("peculiar", self.on_disk())

    def test_a_note_is_written_by_its_length(self):
        text = "the second one comes off the list"
        run = self.go(call("save_note", text=text), say("Noted."))
        note = self.lines(run)[0]
        self.assertEqual((note["tool"], note["args"]), ("save_note", {"text": f"({len(text)} characters)"}))

    def test_a_note_that_was_refused_as_a_password_is_in_no_record(self):
        self.go(call("save_note", text="my password is tulip-harbour-91"), say("I didn't save that."))
        self.assertNotIn("tulip-harbour-91", self.on_disk())

    def test_what_a_type_command_typed_is_left_out_of_the_answer(self):
        run = self.go(say("I couldn't type Marigold there."), command="type Marigold42 and Marigold")
        self.assertNotIn("marigold", self.on_disk().lower())
        self.assertEqual(self.lines(run)[-1]["answer"], "(31 characters)")

    def test_words_said_during_a_task_are_kept_without_what_they_type(self):
        def talk(body):
            self.hub.run.add_note("type Marigold42")
            self.hub.run.add_note("and skip the second one")
            return call("see")
        run = self.go(talk, say("ok"))
        self.assertIn("skip the second one", self.lines(run)[0]["result"])
        self.assertNotIn("Marigold42", self.on_disk())

    def test_of_an_address_only_the_site_is_kept(self):
        for address in ("https://www.example.com/search?q=knee+pain", "https://example.com?q=knee+pain"):
            run = self.go(call("open_address", address=address), say("ok"))
            self.assertIn("example.com", self.lines(run)[0]["args"]["address"])
        self.assertNotIn("knee", self.on_disk())

    def test_an_argument_no_tool_has_is_not_written(self):
        run = self.go(call("type_text", content=LETTER), say("ok"))
        self.assertEqual(self.lines(run)[0]["args"], {"content": f"({len(LETTER)} characters)"})
        self.assertNotIn("harbour", self.on_disk())

    def test_an_answer_that_may_hold_a_password_is_not_written(self):
        self.model.script = [call("ask_user", question="What is the password?"), call("ask_user", question="Which list?"),
                             say("ok")]
        self.engine.start("sign me in")
        for reply in ("hunter2", "The second one"):
            card = self.wait_for(lambda: [c for c in self.cards("question") if c["waiting"]], what="the question")[0]
            self.hub.answer(card["id"], reply)
        self.wait_done()
        first, second, _ = self.lines(self.hub.run.id)
        self.assertNotIn("hunter2", self.on_disk())
        self.assertIn("The second one", second["result"])
        self.assertIn("waited", second)

    def test_a_long_result_keeps_its_start_and_its_end(self):
        long = [{"id": f"L{n}", "role": "link", "label": f"Row number {n}", "value": ""} for n in range(150)]
        self.backend.elements = lambda: long

        def talk(body):
            self.hub.run.add_note("skip the second one")
            return call("see")
        result = self.lines(self.go(talk, say("ok")))[0]["result"]
        self.assertTrue(result.startswith("Frontmost app: Notes"))
        self.assertIn("skip the second one", result)
        self.assertIn("characters left out]", result)
        self.assertLess(len(result), 2100)

    def test_a_stopped_run_says_so(self):
        self.model.script = [call("see"), call("wait", seconds=30), say("ok")]
        self.engine.start("wait a bit")
        self.wait_for(lambda: self.hub.run.in_tool or self.hub.run.looks, what="the first look")
        self.engine.stop()
        run = self.hub.run.id
        self.assertEqual([line["outcome"] for line in self.lines(run) if "outcome" in line], ["stopped"])

    def test_a_step_a_local_model_got_wrong_is_written_too(self):
        bad = call("click")
        bad["tool_calls"][0]["function"]["arguments"] = "{on: B1"
        run = self.go(bad, say("ok"))
        self.assertIn("not valid JSON", self.lines(run)[0]["result"])

    def test_a_record_that_cannot_be_written_stops_nothing(self):
        (Path(self.tmp) / "runs").write_text("in the way")
        self.go(call("see"), say("All fine."))
        self.assertEqual(self.cards("answer")[-1]["text"], "All fine.")
        self.assertEqual(self.run_lines()[-1]["answer"], "All fine.")


if __name__ == "__main__":
    unittest.main()
