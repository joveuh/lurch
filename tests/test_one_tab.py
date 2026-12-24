"""Tests for 1 tab for each site in a task, and for a look that shows the page that was just opened.

On 2026-12-24 a task that added 3 things to a cart searched for each of them with an address of its own, so the owner got
3 tabs, and said to stay in 1. The log keeps only the site of an address, so it read as the same page opened 3 times.

The page tests need jsdom: set LURCH_WEBTEST to a folder where `npm install jsdom` was run.

Run everything with:  python3 -m unittest discover -s tests
"""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from pretend_screen import PretendMac  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402

SHOP = "https://testshop.example/shop.html"
OLDER = SHOP + "?q=espresso&banner=off"             # the owner's own search, in a tab that was open before
KETTLE, GRINDER, FROTHER = (f"{SHOP}?q={word}&banner=off" for word in ("kettle", "grinder", "frother"))
PEOPLE = "https://people.example/outreach.html"


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class OneTab(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        settings = tv.Settings()
        self.mac = PretendMac(settings, Path(folder) / "shots", WEB)
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        self.engine = tv.Engine(settings=settings, backend=self.mac, port=0)
        self.run_ = tv.Run("get me a kettle, a grinder and a frother from testshop.example", "api", "Claude", settings)
        self.engine.hub.run = self.run_
        self.mac.browser("reset", url=OLDER)
        self.reached = []
        opening = self.mac._open_address

        def count(browser, address):
            self.reached.append(address)
            return opening(browser, address)
        self.mac._open_address = count

    def use(self, tool, **args):
        return self.engine.tools.execute(self.run_, tool, args)["text"]

    def open(self, address):
        return self.use("open_address", address=address)

    def tabs(self):
        return len(self.mac.browser("state")["tabs"])

    def shown(self):
        return self.mac.browser("state")["url"]

    def keys(self):
        return [what for kind, _, what in self.mac.landed if kind == "key"]

    def test_3_calls_for_1_site_make_1_tab_and_each_page_loads(self):
        """On 2026-12-24 the second address was refused, and the model typed it into the address bar letter by letter."""
        self.mac.browser("clipboard", text="the owner's")
        self.open(KETTLE)
        again = self.open(GRINDER)
        self.assertEqual((self.shown(), self.reached, self.tabs()), (GRINDER, [KETTLE], 2))
        self.assertIn("It was loaded in the tab that was open", again)
        self.assertIn('results for "grinder"', again)                   # a fresh look of the page it asked for
        self.assertEqual(self.keys(), ["cmd+l", "cmd+a", "cmd+v", "return"])        # and not 1 letter
        self.assertEqual(self.mac.browser("state")["clipboard"], "the owner's")
        self.assertTrue(self.run_.trail[-1][1].endswith("in the tab it has"), self.run_.trail)
        self.open(KETTLE)
        self.assertEqual((self.shown(), self.tabs()), (KETTLE, 2))

    def test_a_second_page_is_looked_at_once_it_has_taken_the_old_ones_place(self):
        """The address bar shows the new address while the old page is still up."""
        self.open(KETTLE)
        look, old, until = self.mac._page, self.mac._page(), []

        def late():
            data = look()
            if self.shown() != GRINDER:
                return data
            until.append(until[0] if until else time.time() + 0.8)
            if time.time() >= until[0]:
                return data
            bar = next(e for e in data["ui_elements"] if e["label"] == "Address and search bar")
            return {**old, "ui_elements": [bar if e["label"] == bar["label"] else e for e in old["ui_elements"]]}
        self.mac._page = late
        again = self.open(GRINDER)
        self.assertIn('results for "grinder"', again)
        self.assertNotIn('results for "kettle"', again)

    def test_the_page_that_shows_already_isnt_loaded_again(self):
        self.open(KETTLE)
        same = self.open(KETTLE)
        self.assertIn("That page is open already, in the tab you opened for it in this task, so nothing was loaded.", same)
        self.assertIn("call hotkey with cmd,r", same)
        self.assertEqual((self.keys(), self.tabs()), ([], 2))

    def test_the_tab_in_front_takes_an_address_of_its_own_site_only(self):
        """The owner's own tab, or one of an earlier task: the model says `same_tab`."""
        self.use("see")
        self.use("open_address", address=KETTLE, same_tab=True)
        self.assertEqual((self.shown(), self.reached, self.tabs()), (KETTLE, [], 1))
        self.use("open_address", address=PEOPLE, same_tab=True)         # another site never takes the place of this one
        self.assertEqual((self.shown(), self.reached, self.tabs()), (PEOPLE, [PEOPLE], 2))

    def test_an_address_bar_that_doesnt_take_the_keyboard_gets_nothing(self):
        self.open(KETTLE)
        area = {"role": "AXTextArea", "secret": False, "frame": (0, 0, 9, 9), "window": self.mac.frame_of(1), "text": "a draft",
                "at": (7, 0), "takes": True}
        with mock.patch.object(tv, "focused_field", return_value=area):
            self.assertIn("The address bar didn't take the keyboard, so nothing was loaded.", self.open(GRINDER))
        self.assertEqual((self.keys(), self.tabs()), (["cmd+l"], 2))

    def test_the_tab_that_was_opened_comes_back_when_another_one_shows(self):
        self.open(KETTLE)
        self.mac.browser("press", chord="cmd+1", count=1)               # the older tab is in front now
        self.assertEqual(self.shown(), OLDER)
        told = self.open(GRINDER)
        self.assertEqual((self.shown(), self.reached), (GRINDER, [KETTLE]))
        self.assertIn('results for "grinder"', told)
        self.mac.browser("press", chord="cmd+1", count=1)
        self.assertEqual(self.shown(), OLDER)                           # and the owner's own tab is as it was

    def test_a_second_site_gets_a_tab_of_its_own(self):
        self.open(KETTLE)
        self.open(PEOPLE)
        self.open(GRINDER)
        self.assertEqual((self.reached, self.tabs()), ([KETTLE, PEOPLE], 3))
        self.assertEqual(self.shown(), GRINDER)                         # in the shop's own tab

    def test_a_new_tab_that_the_owner_asks_for_opens(self):
        self.open(KETTLE)
        self.open(GRINDER)
        self.run_.add_note("open the frothers in a new tab")
        self.open(FROTHER)
        self.open(GRINDER)                                              # 1 ask, 1 tab
        self.assertEqual((self.reached, self.tabs()), ([KETTLE, FROTHER], 3))

    def test_a_tab_that_was_closed_opens_again(self):
        self.open(KETTLE)
        self.open(GRINDER)
        self.use("hotkey", keys="cmd,w")
        self.open(GRINDER)
        self.assertEqual((self.reached, self.tabs()), ([KETTLE, GRINDER], 2))

    def test_a_tab_that_the_owner_closed_opens_again(self):
        self.open(KETTLE)
        self.open(GRINDER)
        self.mac.browser("press", chord="cmd+w", count=1)
        self.open(GRINDER)
        self.assertEqual((self.reached, self.tabs()), ([KETTLE, GRINDER], 2))


class TheLookThatComesBack(OneTab):
    def test_it_waits_for_a_tab_that_comes_up_late_and_names_it_at_the_top(self):
        self.mac.TAB_AFTER = 0.8                    # past the time a title gets, which both tabs have in common
        told = self.open(KETTLE)
        top = told[:told.index("Elements (")]
        self.assertIn('In front: "Test Shop" at testshop.example.', top)
        self.assertIn('results for "kettle"', told)
        self.assertNotIn('results for "espresso"', told)

    def test_it_says_when_the_page_has_not_come_up(self):
        self.mac.TAB_AFTER = 30
        told = self.open(KETTLE)
        top = told[:told.index("Elements (")]
        self.assertIn("The page at testshop.example hasn't come up yet.", top)
        self.assertIn("Don't call open_address again", top)

    test_3_calls_for_1_site_make_1_tab_and_each_page_loads = test_the_page_that_shows_already_isnt_loaded_again = None
    test_the_tab_in_front_takes_an_address_of_its_own_site_only = None
    test_an_address_bar_that_doesnt_take_the_keyboard_gets_nothing = None
    test_the_tab_that_was_opened_comes_back_when_another_one_shows = None
    test_a_second_site_gets_a_tab_of_its_own = test_a_new_tab_that_the_owner_asks_for_opens = None
    test_a_tab_that_was_closed_opens_again = test_a_tab_that_the_owner_closed_opens_again = None


class Words(unittest.TestCase):
    def test_what_asks_for_another_tab(self):
        for text in ("open it in a new tab", "Open another window for that", "open the page again",
                     "reopen the shop", "open it one more time, open it a second time"):
            asks, many = tv.tab_asks([text])
            self.assertTrue(asks and not many, text)
        for text in ("open each of them in its own tab", "put the two in separate tabs", "open them in 3 tabs"):
            self.assertTrue(tv.tab_asks([text])[1], text)
        for text in ("stay in 1 tab", "don't open a new tab", "do it without opening another window",
                     "open the shop and search again", "no new tabs", "open the shop", "add it again"):
            self.assertEqual(tv.tab_asks([text]), (0, False), text)

    def test_the_address_bar_leaves_parts_out(self):
        self.assertTrue(tv.same_page("https://shop.example/a?q=1%202", "https://www.shop.example/a/?q=1+2"))
        self.assertFalse(tv.same_page("https://shop.example/a?q=1", "https://shop.example/a?q=2"))
        self.assertTrue(tv.same_domain("https://accounts.shop.example", "https://mail.shop.example"))
        self.assertFalse(tv.same_domain("https://shop.example", "https://people.example"))


if __name__ == "__main__":
    unittest.main()
