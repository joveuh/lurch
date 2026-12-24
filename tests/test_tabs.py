"""Tests for going to a browser tab in 1 call.

On 2026-12-24 a change of tab in Brave took 9 and then 10 calls. Asked what lies at a tab, macOS answers with the whole
tab strip, so every click on a tab by its id was refused. A tab behind another one showed in no list, so the model
looked for it in the wrong app. And a window number that was gone cost a call of its own to learn the new ones.

The page tests need jsdom: set LURCH_WEBTEST to a folder where `npm install jsdom` was run.

Run everything with:  python3 -m unittest discover -s tests
"""
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from pretend_screen import CHAT_WINDOW, PAGE_WINDOW, PretendMac  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402

SHOP = "https://testshop.example/shop.html?banner=off"
PEOPLE = "https://people.example/outreach.html"
PROFILE = "https://people.example/profile.html"


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class ThreeTabs(unittest.TestCase):
    """The browser has 3 tabs: the shop, the list of people and a profile, which shows."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        settings = tv.Settings()
        self.mac = PretendMac(settings, Path(folder) / "shots", WEB)
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        self.engine = tv.Engine(settings=settings, backend=self.mac, port=0)
        self.run_ = tv.Run("go to the shop", "api", "Claude", settings)
        self.engine.hub.run = self.run_
        self.mac.browser("reset", url=SHOP)
        for address in (PEOPLE, PROFILE):
            self.mac.browser("open", url=address)

    def use(self, tool, **args):
        return self.engine.tools.execute(self.run_, tool, args)

    def said(self, tool, **args):
        return self.use(tool, **args)["text"]

    def shown(self):
        return self.mac.browser("state")["url"]

    def clicks(self):
        return [what for what in self.mac.landed if what[0] == "click"]

    def element(self, look, name):
        return re.search(rf'^(elem_\d+)  tab  {re.escape(name)} = "\w+"$', look, re.M)[1]


class AClickOnATab(ThreeTabs):
    def test_it_is_pressed_at_the_first_call_without_the_pointer(self):
        look = self.said("see")
        self.assertNotIn("Memory usage", look)             # the figure is no part of a tab's name
        answer = self.use("click", on=self.element(look, "Test Shop"), label="Test Shop")
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual((self.shown(), self.mac.pressed, self.clicks()), (SHOP, [0], []))

    def test_a_name_with_another_memory_figure_is_the_same_tab(self):
        look = self.said("see")                             # each look and each press finds another figure
        answer = self.use("click", on=self.element(look, "Outreach list"),
                          label="Outreach list - Memory usage - 360 MB")
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual((self.shown(), self.mac.pressed), (PEOPLE, [1]))

    def test_a_tab_that_answers_no_press_gets_1_real_click(self):
        self.mac.press_takes = False
        look = self.said("see")
        answer = self.use("click", on=self.element(look, "Test Shop"), label="Test Shop")
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual((self.shown(), len(self.clicks())), (SHOP, 1))

    def test_a_tab_that_moved_since_the_look_is_found_by_its_name(self):
        look = self.said("see")
        self.mac.browser("press", chord="cmd+1", count=1)
        self.mac.browser("press", chord="cmd+w", count=1)   # the shop's tab is closed, so the others moved left
        answer = self.use("click", on=self.element(look, "Outreach list"), label="Outreach list")
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual(self.shown(), PEOPLE)

    def test_a_tab_that_is_gone_since_the_look_is_not_clicked(self):
        look = self.said("see")
        shop = self.element(look, "Test Shop")
        self.mac.browser("press", chord="cmd+1", count=1)
        self.mac.browser("press", chord="cmd+w", count=1)
        answer = self.use("click", on=shop, label="Test Shop")
        self.assertIn("The tabs of that window have changed", answer["text"])
        self.assertEqual((self.mac.pressed, self.clicks()), ([], []))


class OpenApp(ThreeTabs):
    def test_windows_lists_the_tabs_behind_the_one_that_shows(self):
        answer = self.said("windows")
        self.assertIn('tabs: 1 "Test Shop"; 2 "Outreach list"; 3 (in front) "Jane Doe | Profile"', answer)
        self.assertIn("give its title or its position in `tab`", answer)

    def test_1_call_from_another_app_brings_a_tab_forward_by_its_title(self):
        self.mac.order = [CHAT_WINDOW, PAGE_WINDOW]
        answer = self.use("open_app", name="Brave Browser", tab="outreach")
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual((self.shown(), self.mac.order[0], self.mac.pressed, self.clicks()),
                         (PEOPLE, PAGE_WINDOW, [1], []))
        self.assertIn('2 (in front) "Outreach list"', answer["text"])
        self.assertIn("heading  Outreach list", answer["text"])       # the look is of that tab's page

    def test_by_position_with_the_window(self):
        answer = self.use("open_app", name="Brave Browser", window=PAGE_WINDOW, tab=1)
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual(self.shown(), SHOP)

    def test_a_tab_that_answers_no_press_is_clicked_once_its_window_is_in_front(self):
        self.mac.press_takes = False
        self.mac.order = [CHAT_WINDOW, PAGE_WINDOW]
        answer = self.use("open_app", name="Brave Browser", tab="Test Shop")
        self.assertFalse(answer["is_error"], answer["text"])
        self.assertEqual((self.shown(), [window for _, window, _ in self.clicks()]), (SHOP, [PAGE_WINDOW]))

    def test_words_that_fit_2_tabs_change_nothing_and_name_both(self):
        self.mac.browser("open", url=SHOP.replace("shop.html", "outreach.html"))
        self.mac.browser("open", url=SHOP.replace("shop.html", "profile.html"))
        answer = self.said("open_app", name="Brave Browser", tab="l")       # in "list" and in "Profile"
        self.assertIn('fit "l", so nothing was changed', answer)
        self.assertIn('window 1 position 2 "Outreach list"', answer)
        self.assertEqual(self.mac.pressed, [])

    def test_a_title_that_no_tab_has_gets_the_tabs(self):
        answer = self.said("open_app", name="Brave Browser", tab="Bank statement")
        self.assertIn('No tab is titled "Bank statement"', answer)
        self.assertIn('Brave Browser window 1: 1 "Test Shop"', answer)
        self.assertEqual((self.mac.pressed, self.shown()), ([], PROFILE))

    def test_a_window_that_is_gone_gets_the_windows_and_tabs_there_are(self):
        for more in ({}, {"tab": "Test Shop"}):
            answer = self.said("open_app", name="Brave Browser", window=999, **more)
            self.assertIn("There is no window 999", answer)
            self.assertIn("1  Brave Browser  Jane Doe | Profile - Brave", answer)
            self.assertIn('tabs: 1 "Test Shop"; 2 "Outreach list"', answer)

    def test_a_site_that_is_open_behind_another_tab_is_not_opened_again(self):
        self.run_ = tv.Run("open the people list", "api", "Claude", self.engine.settings)
        self.engine.hub.run = self.run_
        answer = self.said("open_address", address="https://outreach.list/")
        self.assertIn("looks open already, in a tab", answer)
        self.assertIn('tab "Outreach list"', answer)


class TheRecordOfTheConversation(ThreeTabs):
    def test_a_later_command_is_told_which_pages_the_one_before_saw(self):
        look = self.said("see")
        self.use("click", on=self.element(look, "Outreach list"), label="Outreach list")
        self.use("scroll", direction="down")                    # a step in the list of people, which changes nothing in the record
        self.use("open_app", name="Brave Browser", tab="Test Shop")
        memory = tv.Memory()
        memory.add(self.run_, "done", ("answer", "Done."), "elsewhere")
        record = memory.record("elsewhere", 5, memory.LIMIT)
        self.assertIn('Web pages you saw before that: "Jane Doe | Profile" in Brave Browser; "Outreach list" in Brave Browser.',
                      record)                                   # the shop shows at the end, and is named as that
        self.assertIn('In front at the end: Brave Browser, the window "Test Shop - Brave".', record)


class Names(unittest.TestCase):
    def test_what_a_browser_adds_to_a_tabs_name_is_left_out(self):
        for name in ("Tasks - Claude Duet - Memory usage - 360 MB", "(1) Tasks - Claude Duet",
                     "Tasks - Claude Duet - Audio playing", "Tasks - Claude Duet - High memory usage - 1.2 GB",
                     "(12) Tasks - Claude Duet - Audio muted - Memory usage - 98 MB"):
            self.assertEqual(tv.tab_title(name), "Tasks - Claude Duet", name)
        self.assertEqual(tv.tab_title("Audio playing - a guide"), "Audio playing - a guide")

    def test_the_tab_of_a_look_is_found_after_its_name_changed(self):
        tabs = [{"title": "Tasks - Claude Duet - Memory usage - 323 MB", "frame": (0, 0, 200, 40)},
                {"title": "Weekly thread", "frame": (200, 0, 200, 40)}]
        self.assertEqual(tv.tab_place(tabs, (0, 0, 200, 40), "Tasks - Claude Duet - Memory usage - 360 MB", 2), 0)
        self.assertEqual(tv.tab_place(tabs, (200, 0, 200, 40), "Loading", 2), 1)        # its title changed in place
        self.assertIsNone(tv.tab_place(tabs, (200, 0, 200, 40), "Loading", 3))           # and a tab is gone too

    def test_of_2_tabs_with_1_title_the_one_at_the_listed_place_is_meant(self):
        tabs = [{"title": "Tasks", "frame": (0, 0, 200, 40)}, {"title": "Tasks", "frame": (200, 0, 200, 40)}]
        self.assertEqual(tv.tab_place(tabs, (200, 0, 200, 40), "Tasks", 2), 1)

    def test_the_model_is_told_to_go_to_a_tab_with_open_app(self):
        self.assertIn("the tab's title in `tab`", tv.SYSTEM_PROMPT)
        self.assertNotIn("bring the browser's windows to the front one after the other", tv.SYSTEM_PROMPT)
        schema = next(t for t in tv.TOOLS if t["name"] == "open_app")["schema"]
        self.assertIn("tab", schema["properties"])
        self.assertNotIn("tab_at", schema["properties"])


if __name__ == "__main__":
    unittest.main()
