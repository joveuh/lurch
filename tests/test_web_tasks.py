"""Tests for whole tasks in web pages: the answer card, and the sample pages on the pretend screen.

On 2026-12-23 the owner's answer in the bubble ended in "Could you reload the ...", with no way to read the rest.
The page tests need jsdom: set LURCH_WEBTEST to a folder where `npm install jsdom` was run.

Run everything with:  python3 -m unittest discover -s tests
"""
import contextlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from pretend_screen import CHAT_WINDOW, PAGE_WINDOW, PretendClipboard, PretendMac  # noqa: E402
from test_bubble import REFUSED, WEB  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

HERE = Path(__file__).resolve().parent
NODE = bool(WEB and Path(WEB, "node_modules", "jsdom").exists() and shutil.which("node"))
NEEDS_JSDOM = REFUSED or "set LURCH_WEBTEST to a folder where `npm install jsdom` was run"


class AnswerCardTests(unittest.TestCase):
    def test_an_answer_is_never_cut(self):
        hub = tv.Hub(tv.Settings())
        card = hub.add_card("answer", "A long answer. " * 100)
        self.assertEqual(card.text, ("A long answer. " * 100).strip())
        self.assertIsNone(card.more)


class CopiedText(unittest.TestCase):
    """What copy_text takes from a look: a post is many elements, and a link cuts a sentence in 3."""
    ROWS = [("g1", "group", "", (0, 0, 400, 200)), ("t1", "text", "Hi Ivy,", (0, 0, 60, 18)),
            ("t2", "text", "I read your post about", (0, 40, 150, 18)), ("l1", "link", "slow tools", (152, 40, 70, 18)),
            ("t3", "text", "slow tools", (152, 40, 70, 18)), ("t4", "text", ", and it helped.", (222, 40, 90, 18)),
            ("t5", "text", "Thanks", (0, 59, 60, 18)), ("b1", "button", "Reply", (0, 100, 60, 30)),
            ("t6", "text", "Reply", (10, 105, 40, 18)), ("t7", "text", "Max", (0, 220, 40, 18)),
            ("f1", "text entry area", "Message", (0, 300, 400, 80))]

    def setUp(self):
        rows = [{"id": i, "role_description": role, "label": name, "value": "two\n\nlines" if i == "f1" else None,
                 "bounds": [list(place[:2]), list(place[2:])]} for i, role, name, place in self.ROWS]
        self.elements = tv.elements_from_json({"data": {"ui_elements": rows}})

    def test_1_element_a_block_and_a_stretch(self):
        for on, to, text in (("t1", None, "Hi Ivy,"), ("f1", None, "two\n\nlines"), ("b1", None, "Reply"),
                             ("g1", None, "Hi Ivy,\n\nI read your post about slow tools, and it helped.\nThanks"),
                             ("t2", "t4", "I read your post about slow tools, and it helped."),
                             ("t7", "t1", "Hi Ivy,\n\nI read your post about slow tools, and it helped.\nThanks\n\nMax")):
            self.assertEqual(tv.copied_text(self.elements, on, to), text, (on, to))

    def test_a_long_text_is_whole_and_keeps_its_line_breaks(self):
        long = "a line of a post\n" * 900
        found = tv.elements_from_json({"ui_elements": [{"id": "t1", "role": "text", "value": long}]})
        self.assertEqual(tv.copied_text(found, "t1"), long.strip())

    def test_the_list_shows_a_line_break_and_says_where_a_text_is_cut_off(self):
        found = tv.elements_from_json({"ui_elements": [
            {"id": "t1", "role": "text", "value": "One paragraph."},
            {"id": "t2", "role": "text", "value": "One paragraph.\n\nAnd one more."},
            {"id": "f1", "role": "text field", "label": "Note", "value": "word " * 14 + "\nend"},
            {"id": "f2", "role": "text field", "label": "Body", "value": "word " * 30 + "\nend"},
            {"id": "f3", "role": "secure text field", "label": "Password", "value": "a\nb" * 60}]})
        self.assertEqual(tv.screen_text("Brave", found).splitlines()[-5:],
                         ["t1  text  One paragraph.", r"t2  text  One paragraph.\n\nAnd one more.",
                          'f1  text field  Note = "' + "word " * 13 + r'word\nend"',
                          'f2  text field  Body = "' + ("word " * 16) + '" ...',
                          "f3  secure text field  Password = (hidden)"])

    def test_the_model_is_told_to_copy_a_long_text_and_to_type_a_short_one_as_it_stands(self):
        self.assertIn("Type it with type_text only when the screen list shows it whole", tv.SYSTEM_PROMPT)
        self.assertIn(r'For every other text (with \n, longer, in several elements, or cut off with "...")', tv.SYSTEM_PROMPT)
        self.assertIn("call copy_text on it, click the field and call hotkey with cmd,v", tv.SYSTEM_PROMPT)
        self.assertIn("Never type an address into the browser.", tv.SYSTEM_PROMPT)
        self.assertIn('One that says only "Copy" may belong to another text', tv.SYSTEM_PROMPT)


class ScrollEndTests(Base):
    """At the end of a list of people, Claude said the page "won't scroll" and that about 3 more were out of reach."""

    def scroll(self, moves: bool) -> str:
        self.backend.settle = 0.01
        self.backend.app = "Safari"
        self.backend.frames = {"L1": [10, 100, 80, 20]}
        act = self.backend.act

        def turn(tool, args):
            if moves:
                self.backend.frames["L1"] = [10, 40, 80, 20]
            return act(tool, args)
        self.backend.act = turn
        self.model.script = [call("see"), call("scroll", direction="down"), say("ok")]
        self.engine.start("find the last person", via="handy")
        self.wait_done()
        return self.last_tool_results()[-1]

    def test_a_scroll_that_moves_nothing_says_it_is_the_end(self):
        self.assertIn("Nothing moved, so this is probably the end that way.", self.scroll(moves=False))

    def test_a_scroll_that_moves_the_page_says_nothing_of_it(self):
        self.assertNotIn("Nothing moved", self.scroll(moves=True))


class SuggestionPromptTests(unittest.TestCase):
    def test_claude_is_told_how_to_drop_a_suggestion_in_a_search_box(self):
        self.assertIn("press delete once: that drops the suggestion", tv.SYSTEM_PROMPT)


class TypingWithMoreToDoTests(unittest.TestCase):
    def test_typing_into_a_named_box_and_clicking_goes_to_the_model(self):
        for text in ("type espresso in the Test Shop search box and click the Search button",
                     "type lurch into the search bar", "type hello and click Send button"):
            self.assertIsNone(tv.parse_quick(text), text)

    def test_text_that_only_talks_about_clicking_is_still_typed(self):
        for text in ("type we can click later", "type bread and butter", "type the box is in the hall"):
            self.assertEqual(tv.parse_quick(text)["steps"][0][0], "type_text", text)


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class PretendScreenTests(unittest.TestCase):
    """The pretend screen that tests/whole_tasks.py runs on, driven by Lurch's own screen tools."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        settings = tv.Settings()
        self.mac = PretendMac(settings, Path(folder) / "shots", WEB)
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        self.engine = tv.Engine(settings=settings, backend=self.mac, port=0)
        self.run_ = tv.Run("try it", "typed", "Claude", settings)
        self.engine.hub.run = self.run_

    def open(self, page):
        self.mac.browser("reset", url="http://127.0.0.1:36621/" + page)
        self.use("see")

    def use(self, tool, **args):
        return self.engine.tools.execute(self.run_, tool, args)["text"]

    def click(self, name):
        found = next(key for key, label in self.run_.labels.items() if label == name)
        return self.use("click", on=found, label=name)

    def got(self, kind):
        return [e for e in self.mac.browser("events") if e["type"] == kind]

    def test_a_page_that_lists_its_results_late_is_looked_at_once_they_are_there(self):
        """testshop.example shows that it is loading for 2 seconds, after an address and after a search."""
        self.open("shop.html?banner=off")
        said = self.use("open_address", address="testshop.example/shop.html?q=kettle&banner=off")
        self.assertIn("Stainless Electric Kettle", said)
        self.assertNotIn("loading search results", said)
        self.click("Search Test Shop")
        said = self.use("type_text", text="coffee grinder", press_return=True)
        self.assertIn("Burr Coffee Grinder", said)
        self.assertNotIn("loading search results", said)

    def test_a_refused_click_shows_the_screen_and_the_next_call_can_act_on_it(self):
        self.mac.browser("reset", url="http://127.0.0.1:36621/shop.html?banner=off", cover=[0, 250, 700, 60])
        self.use("see")
        covered = next(key for key, label in self.run_.labels.items() if label == "Stainless Electric Kettle")
        said = self.use("click", on=covered, label="Stainless Electric Kettle")
        self.assertIn("so nothing was clicked", said)
        self.assertIn("The screen now:", said)
        self.assertTrue(self.run_.fresh)
        self.assertIn("Done.", self.click("Search Test Shop"))        # no see between them

    def test_a_search_arrives_whole_although_the_box_fills_in_a_suggestion(self):
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        self.use("type_text", text="espresso maker", press_return=True)
        self.assertEqual([e["value"] for e in self.got("search")], ["espresso maker"])

    def test_a_second_search_takes_the_place_of_the_first_in_the_box(self):
        """On 2026-12-24 the second word was typed behind the first, and the shop searched for both together."""
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        self.use("type_text", text="espresso maker", press_return=True)
        self.use("see")
        self.click("Search Test Shop")
        said = self.use("type_text", text="kettle", press_return=True)
        self.assertEqual([e["value"] for e in self.got("search")], ["espresso maker", "kettle"])
        self.assertIn('The field held "espresso maker", and your text took its place.', said)

    LONG = ("The pretend owner's 243 letters: a kettle, a grinder and a frother are in the cart, the last one with 2 of its kind. "
            "Nothing was ordered, and nothing was paid. The page still shows a banner about cookies, which is closed "
            "with Reject all.").ljust(243, ".")

    def test_a_long_text_is_in_the_box_within_1_second_with_no_letter_key(self):
        """On 2026-12-24 Lurch typed 243 letters into Google's search box, 1 by 1, in 29.34 seconds."""
        self.open("shop.html?banner=off")
        self.mac.browser("clipboard", text="the owner's")
        self.click("Search Test Shop")
        self.mac.landed.clear()
        began = time.time()
        said = self.use("type_text", text=self.LONG)
        took = time.time() - began
        self.assertEqual((len(self.LONG), self.mac.browser("field")["text"]), (243, self.LONG))
        self.assertEqual([what for kind, _, what in self.mac.landed if kind == "key"], ["cmd+v"])
        self.assertEqual(self.clipboard(), "the owner's")
        self.assertLess(took, 1)
        self.assertNotIn("letter by letter", said)

    def test_the_log_says_when_a_text_was_typed_letter_by_letter(self):
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        with self.cant_be_kept():
            said = self.use("type_text", text="espresso maker", press_return=True)
        self.assertEqual([e["value"] for e in self.got("search")], ["espresso maker"])
        self.assertIn("It was typed letter by letter, because the owner's clipboard can't be kept safe right now.", said)
        self.assertEqual(self.run_.trail[-1][1], "14 characters + Return in Brave Browser, letter by letter: the owner's clipboard "
                                                 "can't be kept safe right now")

    def test_a_search_box_in_a_search_part_of_the_same_size_is_known_as_the_one_with_the_keyboard(self):
        """On 2026-12-24 "eggs" landed behind "milk" in Walmart's box: the part of the page around it is called "search"
        too and has the same frame, so 2 elements fitted the place of the keyboard, and none was taken."""
        look = self.mac._page

        def around():
            data = look()
            box = next(e for e in data["ui_elements"] if e["label"] == "Search Test Shop")
            data["ui_elements"].insert(0, {**box, "id": "part", "role": "AXGroup", "roleDescription": "search", "value": "",
                                           "label": "Test Shop Site-Wide", "isActionable": False})
            data["focused_element"] = {k: v for k, v in data["focused_element"].items() if k in ("role", "frame", "label")} \
                if data.get("focused_element") else None
            return data
        self.mac._page = around
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        self.use("type_text", text="oats")
        self.run_ = tv.Run("now the eggs", "typed", "Claude", self.engine.settings)      # a new task: no click of its own
        self.engine.hub.run = self.run_
        self.assertIn("Search Test Shop.", next(line for line in self.use("see").splitlines() if line.startswith("Keyboard: in")))
        self.assertEqual(self.run_.focus, "search")             # as a form, Return in it had waited for the owner's yes, twice
        said = self.use("type_text", text="eggs", press_return=True)
        self.assertEqual([e["value"] for e in self.got("search")], ["eggs"])
        self.assertIn('The field held "oats", and your text took its place.', said)

    def test_text_written_into_that_box_as_peekaboo_does_it_would_stop_at_the_first_letter(self):
        self.open("shop.html?banner=off")
        self.click("Search Test Shop")
        self.assertEqual(self.mac.browser("type", text="espresso maker", keys=False), "indeterminate")

    def test_a_click_under_the_cookie_banner_is_refused_until_the_banner_is_gone(self):
        self.open("shop.html?q=espresso")
        self.assertIn("nothing was clicked", self.click("Aroma Compact Espresso Maker"))
        self.use("see")                                   # a refused step leaves no list to click from
        self.click("Reject all")
        self.click("Aroma Compact Espresso Maker")
        self.assertIn("open-p1", [e["id"] for e in self.got("click")])

    def test_a_profile_opens_in_a_new_tab_and_takes_the_copied_message(self):
        self.open("outreach.html")
        self.click("Copy the message")                     # the last of them: Zed, who has not been contacted
        self.click("Open profile")
        name = next(label for label in self.run_.labels.values() if label.startswith("Message to "))
        self.click(name)
        self.use("hotkey", keys="cmd,v")
        self.assertIn("would love to connect", [e["value"] for e in self.got("input")][-1])
        self.assertEqual(len(self.mac.browser("state")["tabs"]), 2)

    def carry_the_message(self):
        """The rest of that task: the profile, its message box and the paste. Returns what the model was told and what
        the box got."""
        self.click("Open profile")
        self.click(next(label for label in self.run_.labels.values() if label.startswith("Message to ")))
        said = self.use("hotkey", keys="cmd,v")
        return said, [e["value"] for e in self.mac.browser("events") if e["type"] in ("input", "draft") and e["value"]][-1:]

    def clipboard(self):
        return self.mac.browser("state")["clipboard"]

    def cant_be_kept(self):
        """The owner's clipboard is one that macOS would ask about before it lets Lurch read it."""
        return unittest.mock.patch.object(self.mac.board, "read", return_value=None)

    def copy_text(self, name, **more):
        found = next(key for key, label in self.run_.labels.items() if label.startswith(name))
        return self.use("copy_text", on=found, label=self.run_.labels[found], **more)

    def test_a_text_on_the_page_goes_into_a_field_with_copy_text_and_1_paste(self):
        """On 2026-12-24 the model read a text and typed it out again, where the page had no Copy button for it."""
        self.open("shop.html?q=espresso&banner=off")
        self.mac.browser("clipboard", text="the owner's")
        number = self.mac.board.count()
        said = self.copy_text("Aroma Compact")
        self.assertTrue(said.startswith('"Aroma Compact Espresso Maker" is copied, 28 characters in all.'), said)
        self.assertEqual((self.mac.board.count(), self.mac.landed), (number, []))       # nothing was touched for it
        self.click("Search Test Shop")                                  # the ids of the look still hold
        self.use("hotkey", keys="cmd,a")
        self.use("hotkey", keys="cmd,v")
        self.assertEqual(self.mac.browser("field")["text"], "Aroma Compact Espresso Maker")
        self.assertEqual(self.clipboard(), "the owner's")
        self.assertNotIn("type_text", [tool for tool, _, _ in self.run_.trail])

    def test_the_answer_of_copy_text_starts_with_the_first_words_it_took(self):
        self.open("shop.html?q=espresso&banner=off")
        found = next(e for e in self.run_.elements if e["label"].startswith("Aroma Compact"))
        found["whole"] = "First words of a post. " + "More of it. " * 20 + "The end."
        said = self.use("copy_text", on=found["id"], label=found["label"])
        self.assertTrue(said.startswith('"First words of a post. More of it.'), said)
        self.assertIn('The end." is copied, 271 characters in all.', said)

    def test_copy_text_refuses_an_old_list_and_a_password(self):
        self.open("shop.html?q=espresso&banner=off")
        self.assertIn("isn't an element on the latest screen list", self.use("copy_text", on="elem_999", label="x"))
        found = next(key for key, label in self.run_.labels.items() if label == "Search Test Shop")
        self.assertIn('is "Search Test Shop", not "Cart"', self.use("copy_text", on=found, label="Cart"))
        self.run_.roles[found] = "secure text field"
        self.assertIn("nothing is copied from there", self.use("copy_text", on=found))
        self.run_.fresh = False
        self.assertIn("Call see", self.use("copy_text", on=found))
        self.assertIsNone(self.mac._clip)

    def test_a_copy_that_the_owner_asked_for_lands_on_their_clipboard(self):
        self.run_.text = "copy the name of the first espresso maker"
        self.open("shop.html?q=espresso&banner=off")
        self.assertIn("It is on the owner's clipboard, as they asked.", self.copy_text("Aroma Compact"))
        self.assertEqual(self.clipboard(), "Aroma Compact Espresso Maker")

    def test_the_owners_clipboard_is_the_same_after_the_copied_message(self):
        self.open("outreach.html")
        self.mac.browser("clipboard", text="the owner's")
        said = self.click("Copy the message")
        self.assertIn("The copy is yours for this task", said)
        # on 2026-12-24 the only "Copy" button in sight copied a post's title, and the model took it for the post
        length = sum(len(data.decode()) for item in self.mac._clip for kind, data in item if kind == self.mac.PLAIN)
        self.assertIn(f"{length} characters were copied.", said)
        self.assertIn("call copy_text on the text itself", said)
        self.assertEqual(self.clipboard(), "the owner's")
        _, got = self.carry_the_message()
        self.assertIn("would love to connect", got[0])
        self.assertEqual(self.clipboard(), "the owner's")

    def test_a_clipboard_that_cant_be_kept_holds_the_button_up_1_time_and_the_message_still_arrives(self):
        """The message stands nowhere on the page, so its button is the only way to it."""
        self.open("outreach.html")
        self.mac.browser("clipboard", text="the owner's")
        with self.cant_be_kept():
            self.assertIn("send the same step again", self.click("Copy the message"))
            self.assertEqual((self.clipboard(), self.got("click")), ("the owner's", []))
            self.assertIn("replaced what the owner had", self.click("Copy the message"))    # from the same list
        said, got = self.carry_the_message()
        self.assertIn("would love to connect", got[0])
        self.assertNotIn("what the owner had", said)

    def test_what_the_owner_copied_since_is_never_pasted_for_the_message(self):
        self.open("outreach.html")
        with self.cant_be_kept():
            for _ in range(2):
                self.click("Copy the message")
        self.mac.browser("clipboard", text="something private")
        said, got = self.carry_the_message()
        self.assertIn("nothing was pasted. Copy it again", said)
        self.assertEqual(got, [])

    def test_a_button_that_does_more_than_its_name_says_is_clicked(self):
        """A name with "copy" in it proves nothing: here the button opens a page and copies nothing."""
        for kept in (True, False):
            with self.subTest(kept=kept), contextlib.nullcontext() if kept else self.cant_be_kept():
                self.open("outreach.html")
                self.run_.copies.clear()
                spot = next(key for key, label in self.run_.labels.items() if label == "Open profile")
                self.run_.labels[spot] = "Copy and open"
                with unittest.mock.patch.object(self.engine.tools, "_pressed", return_value=("Copy and open", "link")):
                    for _ in range(1 if kept else 2):
                        said = self.use("click", on=spot, label="Copy and open")
                self.assertIn("Nothing was put on the clipboard.", said)
                self.assertEqual(len(self.mac.browser("state")["tabs"]), 2)

    def test_a_window_half_off_the_screen_is_moved_onto_it_before_the_click(self):
        self.mac.browser("reset", url="http://127.0.0.1:36621/outreach.html", windowX=600)
        self.use("see")
        self.assertIn("Done.", self.click("Open profile"))
        self.assertEqual(self.mac.browser("frame")[0], 0)
        self.assertEqual(len(self.mac.browser("state")["tabs"]), 2)

    def test_no_question_about_the_owners_input_or_clipboard_goes_to_the_real_mac(self):
        """whole_tasks.py runs without scratch_home. After the typing work of 2026-12-23, a copy on a sample page would have
        read the owner's own clipboard, and their typing would have held up a rehearsal."""
        self.assertEqual(set(scratch_home.REAL) - {"Clipboard"} - set(self.mac._macos), set())
        self.assertIsInstance(self.mac.board, PretendClipboard)

    def test_with_the_owner_at_work_in_a_chat_the_page_gets_the_message_and_the_chat_gets_nothing(self):
        self.mac.PAUSE = 0.3
        self.open("outreach.html")
        self.click("Copy the message")
        self.click("Open profile")
        name = next(label for label in self.run_.labels.values() if label.startswith("Message to "))
        time.sleep(0.2)                                    # until the owner's click can be told from Lurch's
        self.mac.owner_goes_to_chat(["see you\n"] * 3, letter=0.02, rest=3.0)
        self.assertIn("Team Chat is in front of it now", self.use("see"))
        self.click(name)
        self.use("hotkey", keys="cmd,v")
        self.assertIn("would love to connect", [e["value"] for e in self.got("draft")][-1])
        self.assertEqual({window for _, window, _ in self.mac.landed}, {PAGE_WINDOW})
        self.assertEqual((self.mac.order[0], {window for window, _ in self.mac.theirs}), (CHAT_WINDOW, {CHAT_WINDOW}))
        self.assertEqual(self.clipboard(), "")                # what the owner had: nothing

    def test_a_window_behind_the_owners_is_never_said_to_be_in_front(self):
        self.mac.PAUSE = 0.3
        self.open("outreach.html")
        self.mac.owner_goes_to_chat(["see you"], letter=0.02)
        told = self.use("open_app", name="Brave Browser", window=PAGE_WINDOW)
        self.assertIn("Brave Browser is open, behind the owner's window, because they are at work there.", told)
        self.assertIn('You work in: window 1 "Outreach list - Brave".', told)
        self.assertNotIn("In front now", told)

    def test_a_page_says_when_a_message_that_was_begun_is_gone(self):
        self.open("profile.html?p=q7")
        self.click("Message to Max")
        self.use("type_text", text="Hi")
        self.use("hotkey", keys="cmd,w")
        self.assertEqual([(e["person"], e["value"]) for e in self.got("draft")][-2:], [("q7", "Hi"), ("q7", "")])

    def test_a_drop_down_menu_lists_its_choices(self):
        self.open("shop.html?q=espresso&banner=off")
        self.click("Sort by")
        self.assertIn("menu item  Avg. Customer Review", self.use("see"))
        self.click("Avg. Customer Review")
        self.assertEqual([e["sort"] for e in self.got("state")][-1], "rating")


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class LongAnswerPageTests(Base):
    def test_the_bubble_shows_a_600_character_answer_whole(self):
        answer = ("The sample answer goes on. " * 30)[:586] + "the last word."
        self.assertEqual(len(answer), 600)
        self.model.script = [say(answer)]
        shutil.copy(HERE / "web" / "long_answer_page.test.mjs", Path(WEB) / "long_answer_page.test.mjs")
        proc = subprocess.run(["node", "long_answer_page.test.mjs", self.engine.base_url], cwd=WEB,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr)[-3000:])
        self.assertIn("long answer page: all checks passed", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
