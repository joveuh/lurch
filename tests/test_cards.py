"""Tests for when a card appears and what it says.

On 2026-12-24 a click into Reddit's text field "Post body text field" waited for a yes because the name starts with
"Post", and the task ended there. A card for a search came back 30 seconds after the owner had loosened 2 rows of the
Safety page, which the card had nothing to do with: it didn't say which row it came from.

Run everything with:  python3 -m unittest discover -s tests
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from safety_rows import LEVELS  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

BRAVE = "Brave Browser"
BODY = "Post body text field"
MESSAGE = 'Safety setting: "Send a message or an email".'
FORM = 'Safety setting: "Submit a form or apply".'
BOTH = 'Safety settings: "Submit a form or apply" and "Post or publish".'
POST = 'Safety setting: "Post or publish".'
# the titles of 2 pages in the browser's tabs, which are not things that can send or delete
SUBMIT = "Submit to r/toys : posts"
HELP = "Delete your account - Help"


def element(role, label, ident="E1", frame=None, value=""):
    return {"id": ident, "role": role, "label": label, "value": value, **({"frame": frame} if frame else {})}


PAGE = element("HTML content", "Toys", "W1", [0, 100, 1000, 700])
# a browser's tab strip over a web page, and a tab that the page has of its own
TABS = (element("tab", SUBMIT, "B1", [80, 40, 200, 34]), element("text", SUBMIT, "S1", [110, 48, 120, 18]),
        element("button", "Close", "C1", [250, 46, 20, 20]), element("tab", HELP, "B2", [280, 40, 200, 34]),
        element("tab", "Post", "P1", [20, 140, 80, 30]), PAGE)


class Shop(tv.DryRunBackend):
    """Walmart's search box as macOS listed it on 2026-12-24: a part of the page called "search" lies around it with
    the very same frame. What the keyboard is on is worked out from the look as it is for a real one."""
    BOX = [200, 120, 660, 52]
    LOOK = (element("search", "Site-Wide", "P1", BOX), element("combo box", "Search", "T1", BOX, "milk"),
            element("button", "Search", "B1", [830, 130, 33, 32]))

    def __init__(self):
        super().__init__()
        self.app = BRAVE
        self.elements = lambda: [dict(e) for e in self.LOOK]

    def see(self, app=None):
        seen = super().see(app)
        focused = {"role": "AXComboBox", "label": "Search", "frame": self.BOX}
        return {**seen, "focus": tv.PeekabooBackend._focus({"focused_element": focused}, seen["elements"]),
                "keyboard": focused}


class WhatAClickCanDoTests(unittest.TestCase):
    """The kind of an element counts in the judgment, and not only its name."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.settings = tv.Settings(Path(folder) / "settings.json")
        self.settings.update(LEVELS["sending"])

    def asks(self, role, label, front=BRAVE, own=True):
        return tv.decide("click", {"on": "E1", "label": label}, settings=self.settings, front_app=front,
                         element_label=label, element_role=role, own=own)[0] == "ask"

    def test_a_click_that_only_puts_the_keyboard_into_a_field_is_not_held(self):
        for role in ("text entry area", "text field", "combo box", "search text field", "secure text field"):
            for label in (BODY, "Send a reply", "Order notes", "Delete reason", "Confirm password", "Invite by email"):
                self.assertFalse(self.asks(role, label), (role, label))
                self.assertFalse(self.asks(role, label, own=False), (role, label))

    def test_a_heading_a_label_and_a_sentence_are_not_held(self):
        self.assertFalse(self.asks("heading", "Delete your account"))
        self.assertFalse(self.asks("label", "Order"))
        self.assertFalse(self.asks("text", "You can post again in 9 minutes"))
        self.assertFalse(self.asks("text", "Reply to this comment or send it to a friend"))

    def test_going_to_a_tab_by_its_title_is_not_held(self):
        for title in (SUBMIT, HELP, "Place your order"):
            verdict = tv.decide("open_app", {"name": BRAVE, "tab": title}, settings=self.settings, front_app=BRAVE,
                                element_label=None, own=True)
            self.assertNotEqual(verdict[0], "ask", title)

    def test_a_tab_is_the_browsers_only_when_it_is_clear_of_the_web_page(self):
        by_id = {e["id"]: e for e in TABS}
        for ident in ("B1", "S1", "B2"):
            self.assertTrue(tv.on_browser_tab(by_id[ident], list(TABS)), ident)
        for ident in ("C1", "P1", "W1"):                    # the Close button and the page's own tab can act
            self.assertFalse(tv.on_browser_tab(by_id[ident], list(TABS)), ident)
        self.assertFalse(tv.on_browser_tab(by_id["B1"], [by_id["B1"]]))     # no web page in the look

    def test_a_tabs_title_is_no_sign_that_return_can_pay_or_delete(self):
        title = element("tab", "Buy a ticket and delete the old one", "B3", [500, 40, 200, 34])
        self.assertEqual(tv.page_risks([title, PAGE]), frozenset())
        self.assertEqual(tv.page_risks([title, PAGE, element("button", "Buy now", "B4", [10, 200, 90, 30])]),
                         frozenset({"pay"}))
        self.assertEqual(tv.page_risks([title]), frozenset({"pay", "delete"}))     # no web page in the look

    def test_what_can_act_is_held_as_before(self):
        for role in ("button", "link", "menu item", "pop up button", "tab", "checkbox", "switch", "cell", "row",
                     "group", "image", ""):
            self.assertTrue(self.asks(role, "Post"), role)
        self.assertTrue(self.asks("button", "Post to every community that you have joined so far"))
        self.assertTrue(self.asks("link", "Delete this draft and the 4 replies under it"))
        # a page can build a button out of a line of text, and macOS doesn't say which lines those are
        for label in ("Post", "Send", "Place your order", "Yes, delete my account"):
            self.assertTrue(self.asks("text", label), label)

    def test_a_field_is_judged_by_a_button_that_lies_in_the_very_same_place(self):
        field = element("text field", BODY, "T1", [10, 10, 100, 30])
        post = element("button", "Post", "B1", [10, 10, 100, 30])
        self.assertEqual(tv.pressed_with([field, post], "T1", ["post"])["id"], "B1")
        self.assertEqual(tv.pressed_with([field], "T1", ["post"])["id"], "T1")

    def test_words_inside_a_button_are_judged_by_the_button(self):
        post = element("button", "Post", "B1", [10, 10, 100, 30])
        words = element("text", "Post", "S1", [20, 15, 40, 20])
        self.assertEqual(tv.pressed_with([post, words], "S1", ["post"])["id"], "S1")    # named alike: it asks either way
        onward = element("button", "Delete project", "B2", [0, 0, 300, 100])
        title = element("heading", "Delete project", "H1", [10, 10, 200, 30])
        self.assertEqual(tv.pressed_with([onward, title], "H1", ["delete"])["id"], "B2")

    def test_a_spot_over_a_field_with_a_stop_word_is_judged_by_what_is_on_top(self):
        field = element("text entry area", BODY, "T1", [0, 0, 400, 100])
        smiley = element("button", "Emoji", "B1", [360, 60, 30, 30])
        post = element("button", "Post", "B2", [320, 60, 30, 30])
        window, words = (0, 0, 1000, 800), ["post"]
        self.assertEqual(tv.element_at([field, smiley, post], (100, 50), window, words)[0]["id"], "T1")
        self.assertEqual(tv.element_at([field, smiley, post], (375, 75), window, words)[0]["id"], "B1")
        self.assertEqual(tv.element_at([field, smiley, post], (335, 75), window, words)[0]["id"], "B2")


class ReturnInASearchBoxTests(Base):
    def search(self, choice):
        self.backend = self.engine.backend = self.engine.tools.backend = Shop()
        self.settings.update({**LEVELS["sending"], "step_search": choice})
        asked = self.auto_answer("cancel")
        self.model.script = [call("see"), call("type_text", text="eggs", press_return=True), say("ok")]
        self.engine.start("add eggs to my cart")
        self.wait_done()
        return asked

    def test_it_is_judged_as_a_search_and_gets_no_card_when_searches_are_allowed(self):
        self.assertEqual(self.search("do"), [])
        self.assertEqual([(tool, args.get("replace")) for tool, args in self.backend.calls], [("type_text", True)])
        self.assertEqual(self.log_lines()[-1]["outcome"], "done on your command")

    def test_the_card_names_the_search_row_when_searches_ask(self):
        card, = self.search("ask")
        self.assertEqual(card["setting"], 'Safety setting: "Search a site or an app".')
        self.assertEqual(self.backend.calls, [])


class TheRowOnTheCardTests(Base):
    """Every card names the row of the Safety page that it comes from, and so do its notice and its log line."""

    def setUp(self):
        super().setUp()
        self.backend.app = BRAVE
        self.settings.update({**LEVELS["sending"], "notify": True})
        self.asked = self.auto_answer("cancel")

    def do(self, *steps, look, via="mic", app=BRAVE):
        """Run the steps and answer every card No. Returns the cards of this command."""
        self.backend.app = app
        self.backend.elements = lambda: [dict(e) for e in look]
        self.backend.calls.clear()
        self.backend.notified.clear()
        self.asked.clear()
        self.model.script = [call("see"), *steps, say("Done.")]
        self.engine.start("finish the draft", via=via)
        self.wait_done()
        return list(self.asked)

    def assert_names(self, card, row):
        self.assertTrue(card["text"].endswith("\n" + row), card["text"])
        self.assertEqual(card["setting"], row)
        self.assertTrue(self.backend.notified[-1].endswith("\n" + row), self.backend.notified)
        self.assertEqual(self.log_lines()[-1]["safety"], row)

    def test_a_click_into_a_field_named_post_goes_ahead_and_a_button_named_post_waits(self):
        look = (element("text entry area", BODY, "T1"), element("button", "Post", "B1"))
        self.assertEqual(self.do(call("click", on="T1", label=BODY), look=look), [])
        self.assertEqual([tool for tool, _ in self.backend.calls], ["click"])
        self.assertEqual(self.log_lines()[-1]["outcome"], "done")
        self.assertNotIn("safety", self.log_lines()[-1])
        card, = self.do(call("click", on="B1", label="Post"), look=look)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(card["text"], f'Click "Post" in {BRAVE}?\n{POST}')
        self.assert_names(card, POST)
        self.assertEqual(self.backend.notified, [f'Click "Post" in {BRAVE}?\n{POST}'])
        self.assertEqual(self.log_lines()[-1]["outcome"], "you said no")

    def test_a_click_on_a_browser_tab_is_never_held_for_the_words_in_its_title(self):
        for ident in ("B1", "S1", "B2"):
            self.assertEqual(self.do(call("click", on=ident), look=TABS), [], ident)
            self.assertEqual([tool for tool, _ in self.backend.calls], ["click"], ident)

    def test_a_tab_that_the_page_has_of_its_own_waits_as_a_button_does(self):
        card, = self.do(call("click", on="P1"), look=TABS)
        self.assert_names(card, POST)
        self.assertEqual(self.backend.calls, [])

    def test_a_tab_waits_when_nothing_says_that_it_is_the_browsers(self):
        card, = self.do(call("click", on="B1"), look=TABS[:1])             # no web page in the look
        self.assert_names(card, BOTH)
        card, = self.do(call("click", on="B1"), look=TABS, app="Notes")    # not a browser
        self.assert_names(card, BOTH)

    def test_a_click_into_a_field_named_invite_covers_no_send(self):
        look = (element("text field", "Invite by email", "T1"), element("button", "Send now", "B1"))
        card, = self.do(call("click", on="T1"), call("click", on="B1"), look=look)
        self.assert_names(card, MESSAGE)

    def test_every_row_that_holds_a_step_is_named(self):
        look = (element("text field", "Coupon", "T1"), element("button", "Place order", "B1"))
        card, = self.do(call("click", on="T1"), call("press", key="return"), look=look)
        self.assert_names(card, 'Safety settings: "Submit a form or apply" and "Pay, buy, order or subscribe".')
        self.settings.update({"step_form": "do"})          # a row set to "Do it" holds nothing, so it isn't named
        card, = self.do(call("click", on="T1"), call("press", key="return"), look=look)
        self.assert_names(card, 'Safety setting: "Pay, buy, order or subscribe".')

    def test_a_row_outside_the_table_says_that_it_always_asks(self):
        self.settings.update(LEVELS["nothing"])
        look = (element("button", "x", "B1"),)
        card, = self.do(call("press", key="return"), look=look, app="Xcode")
        self.assert_names(card, 'Safety setting: "Running a command" (always asks).')
        card, = self.do(call("open_app", name="System Settings"), look=look)
        self.assert_names(card, 'Safety setting: "Every step in some apps" (always asks).')

    def test_auto_mode_and_a_task_that_is_not_the_owners_are_named(self):
        look = (element("button", "Send", "B1"),)
        self.settings.update({"auto_mode": False})
        card, = self.do(call("click", on="B1"), look=look)
        self.assert_names(card, 'Safety settings: "Send a message or an email" and "Auto mode" (it is off).')
        self.settings.update({**LEVELS["nothing"], "auto_mode": True})
        card, = self.do(call("click", on="B1"), look=look, via="api")
        self.assert_names(card, 'Safety setting: "A task you didn\'t give" (always asks).')

    def test_the_card_about_a_long_task_names_its_row(self):
        self.settings.update({"max_actions": 1})
        look = (element("text field", "Note", "T1"),)
        card, = self.do(call("click", on="T1"), call("click", on="T1"), look=look)
        self.assert_names(card, 'Safety setting: "A long task" (always asks).')

    def test_a_long_text_leaves_the_row_in_the_notice_and_under_the_card(self):
        look = (element("text field", "Message", "T1"),)
        text = "What is the capital of Peru? " * 20
        card, = self.do(call("click", on="T1"), call("type_text", text=text, press_return=True), look=look, app="Messages")
        self.assertTrue(card["text"].endswith("\n" + MESSAGE))
        self.assertTrue(card["more"].endswith("\n" + MESSAGE))
        notice, = self.backend.notified
        self.assertLessEqual(len(notice), tv.NOTICE_LIMIT)
        self.assertTrue(notice.endswith("\n" + MESSAGE), notice)

    def test_the_row_is_not_read_aloud(self):
        said = []
        self.engine.speaker.say = said.append
        self.settings.update({"speak": "needs"})
        self.hub.on_card = self.engine._read_aloud
        self.do(call("click", on="B1"), look=(element("button", "Send", "B1"),))
        self.assertEqual(said, [f'Click "Send" in {BRAVE}? Say go, or cancel.'])

    def test_the_names_are_those_of_the_safety_page(self):
        page = (Path(__file__).resolve().parent.parent / "web" / "app.html").read_text(encoding="utf-8")
        page = page.replace("__APP_NAME__", tv.APP_NAME)
        for key, name in tv.OTHER_ROWS.items():
            tag = f'<label for="auto">{name}</label>' if key == "auto" else f'<div class="name"><span>{name}</span></div>'
            self.assertIn(tag, page)


if __name__ == "__main__":
    unittest.main()
