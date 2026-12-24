"""Tests for 1 tab for each site in a task, and for a look that shows the page that was just opened.

On 2026-12-24 a task that added 3 things to a cart searched for each of them with an address of its own, so the owner got
3 tabs, and said to stay in 1. The log keeps only the site of an address, so it read as the same page opened 3 times.

The page tests need jsdom: set LURCH_WEBTEST to a folder where `npm install jsdom` was run.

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

    def test_3_calls_for_1_site_reach_the_browser_as_1(self):
        self.open(KETTLE)
        again, same = self.open(GRINDER), self.open(KETTLE)
        self.assertEqual((self.reached, self.tabs()), ([KETTLE], 2))
        self.assertIn("testshop.example is open already, in the tab you opened for it in this task", again)
        self.assertIn("The address you sent wasn't loaded.", again)
        self.assertIn("That is the address it was opened with.", same)
        for told in (again, same):
            self.assertIn("call hotkey with cmd,r", told)
            self.assertIn("For the site's first page", told)
            self.assertIn('results for "kettle"', told)                  # a fresh look of that tab
            self.assertNotIn('results for "espresso"', told)

    def test_the_tab_that_was_opened_comes_back_when_another_one_shows(self):
        self.open(KETTLE)
        self.mac.browser("press", chord="cmd+1", count=1)               # the older tab is in front now
        self.assertEqual(self.shown(), OLDER)
        told = self.open(GRINDER)
        self.assertEqual((self.shown(), self.reached), (KETTLE, [KETTLE]))
        self.assertIn('results for "kettle"', told)

    def test_a_second_site_gets_a_tab_of_its_own(self):
        self.open(KETTLE)
        self.open(PEOPLE)
        self.open(GRINDER)
        self.assertEqual((self.reached, self.tabs()), ([KETTLE, PEOPLE], 3))
        self.assertEqual(self.shown(), KETTLE)                          # and the shop's own tab is the one shown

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

    test_3_calls_for_1_site_reach_the_browser_as_1 = test_the_tab_that_was_opened_comes_back_when_another_one_shows = None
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
