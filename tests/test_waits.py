"""Tests for the wait between a step and the look that follows it.

The owner asked on 2026-12-22 why Lurch takes so long. A fixed 0.6 seconds came after every step, 1.2 after
opening an app and 1.8 after opening a page.

Run everything with:  python3 -m unittest discover -s tests
"""
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_close_window import WindowStandIn, row  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402


def quickest(measure, limit, tries=6):
    """The first try under the limit, or the last one. A busy Mac can make a wait longer and never shorter, so 1 try under
    the limit proves it."""
    for _ in range(tries):
        took = measure()
        if took < limit:
            break
    return took


class Clock:
    """Stands in for Lurch's clock. It moves only when Lurch waits, so a busy Mac doesn't change what is measured."""

    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SlowMac(tv.DryRunBackend):
    """A pretend Mac with the real waits. It notes how long after the step each look came."""
    settle = 0.6

    def __init__(self):
        super().__init__()
        self.acted = 0.0
        self.looks = []
        self.changes = True                 # whether a step shows on the screen
        self.front_after = 0.0              # seconds until an opened app is in front
        self.moved = None                   # what a step moves: "things", as a scroll does, or "keyboard"
        self.titles = None                  # (seconds after the step, title) pairs for the browser's window
        self.opening = None

    def act(self, tool, args):
        before = self.app
        out = super().act(tool, args)
        if tool == "open_app" and self.front_after:
            self.opening, self.app = (self.app, before)
        if self.changes and tool == "press":
            self.typed[self.app] = self.typed.get(self.app, "") + "."
        self.acted = time.time()
        return out

    def front_app(self):
        if self.opening and time.time() - self.acted >= self.front_after:
            self.app, self.opening = self.opening, None
        return self.app

    def see(self, app=None):
        if self.acted:
            self.looks.append(time.time() - self.acted)
        seen = super().see()
        seen["keyboard"] = "e2" if self.moved == "keyboard" and self.acted else "e1"
        for element in seen["elements"]:
            element["frame"] = (0, -300 if self.moved == "things" and self.acted else 20, 80, 20)
        return seen

    def title_reader(self, app):
        def read():
            if self.titles is None:
                return None
            since = time.time() - self.acted if self.acted else -1
            return next((title for at, title in reversed(self.titles) if since >= at), "Old page")

        return read


class Waits(Base):
    def looks_after(self, step, first_under, **mac):
        """The time of each look that followed this step, from the first try whose first look came early enough."""
        def measure():
            self.backend = self.engine.backend = SlowMac()
            self.engine.tools = tv.ScreenTools(self.hub, self.backend)
            for key, value in mac.items():
                setattr(self.backend, key, value)
            self.model.script = [call("see"), step, say("ok")]
            self.engine.start("tidy up")
            self.wait_done()
            return self.backend.looks[0]

        self.assertLess(quickest(measure, first_under), first_under, mac)
        return self.backend.looks

    def test_a_step_that_shows_is_looked_at_once_and_early(self):
        looks = self.looks_after(call("press", key="down"), 0.55)
        self.assertEqual(len(looks), 1)
        self.assertGreaterEqual(looks[0], 0.24)

    def test_a_step_that_shows_nothing_yet_gets_the_old_time_and_a_second_look(self):
        looks = self.looks_after(call("press", key="down"), 0.55, changes=False)
        self.assertEqual(len(looks), 2)
        self.assertGreaterEqual(looks[1], 0.59)

    def test_a_scroll_or_a_move_to_the_next_field_shows_too(self):
        for step, moved in ((call("scroll", direction="down"), "things"), (call("press", key="tab"), "keyboard")):
            looks = self.looks_after(step, 0.55, changes=False, moved=moved)
            self.assertEqual(len(looks), 1, moved)

    def test_a_window_closed_behind_others_is_not_waited_for_twice(self):
        looks = self.looks_after(call("close_window", app="Safari"), 60, changes=False)
        self.assertEqual(len(looks), 1)

    def test_an_app_is_looked_at_soon_after_it_is_in_front(self):
        looks = self.looks_after(call("open_app", name="Safari"), 1.1, front_after=0.4)
        self.assertEqual(len(looks), 1)
        self.assertGreaterEqual(looks[0], 0.64)

    def test_an_app_that_never_comes_to_the_front_is_waited_for_as_long_as_before(self):
        looks = self.looks_after(call("open_app", name="Safari"), 1.7, front_after=60)
        self.assertGreaterEqual(looks[0], 1.19)

    def test_a_page_is_looked_at_once_its_new_title_has_stayed(self):
        step = call("open_address", address="example.com", app="Safari")
        looks = self.looks_after(step, 1.0, titles=[(0.1, "Loading"), (0.3, "Example Domain")])
        self.assertEqual(len(looks), 1)
        self.assertGreaterEqual(looks[0], 0.54)

    def test_a_title_that_is_only_the_address_is_waited_out(self):
        step = call("open_address", address="example.com", app="Safari")
        looks = self.looks_after(step, 1.6, titles=[(0.1, "https://example.com"), (0.8, "Example Domain")])
        self.assertGreaterEqual(looks[0], 1.04)

    def test_the_same_page_opened_again_is_not_waited_for_longer(self):
        step = call("open_address", address="example.com", app="Safari")
        looks = self.looks_after(step, 1.2, titles=[(0.1, "example.com"), (0.4, "Old page")])
        self.assertGreaterEqual(looks[0], 0.64)

    def test_which_titles_are_not_the_pages_own(self):
        address = "https://www.amazon.ca/s?k=latte+maker"
        for title, waits in (("New Tab - Google Chrome", True), ("Untitled", True), ("Loading\u2026", True), ("", True),
                             ("amazon.ca", True), ("www.amazon.ca/s?k=latte+maker \u2014 Brave", True),
                             ("https://www.amazon.ca/s?k=latte+maker", True), ("Amazon.ca : latte maker", False),
                             ("Amazon.ca - Brave", True), ("Latte maker - Amazon.ca - Brave", False),
                             ("Sign in", False)):
            self.assertEqual(tv.untitled_yet(title, address), waits, title)

    def test_a_page_whose_title_never_changes_gets_3_seconds(self):
        looks = self.looks_after(call("open_address", address="example.com", app="Safari"), 3.6, titles=[])
        self.assertGreaterEqual(looks[0], 2.9)

    def test_without_titles_a_page_gets_the_old_time(self):
        looks = self.looks_after(call("open_address", address="example.com", app="Safari"), 2.3)
        self.assertGreaterEqual(looks[0], 1.79)

    def test_stop_ends_a_wait(self):
        self.backend = self.engine.backend = SlowMac()
        self.engine.tools = tv.ScreenTools(self.hub, self.backend)
        self.backend.titles = []
        self.model.script = [call("open_address", address="example.com", app="Safari"), say("ok")]
        self.engine.start("tidy up")
        self.wait_for(lambda: self.backend.acted, what="the step")
        began = time.time()
        self.engine.stop()
        self.wait_done()
        self.assertLess(time.time() - began, 1.5)
        self.assertEqual(self.backend.looks, [])

    def test_practice_mode_waits_for_nothing(self):
        self.assertEqual((tv.DryRunBackend.settle, tv.PeekabooBackend.settle), (0.0, 0.6))


OLD_PAGE = [("A1", "text field", "Address and search bar"), ("L1", "link", "Eggs"), ("L2", "link", "Bread"),
            ("B1", "button", "Filters")]
NEW_PAGE = [("A1", "text field", "Address and search bar"), ("B7", "button", "Add to cart - Eggs"),
            ("T7", "text", "Loading more as you scroll"), ("T8", "text", "12 results"), ("B8", "button", "Sort")]
LOADING = [("A1", "text field", "Address and search bar"), ("G1", "group", "loading search results")]
BANNER = [("D1", "dialog", "Cookie banner", [20, 20, 200, 100]), ("B9", "button", "Reject all", [30, 80, 60, 20])]


class Shop(SlowMac):
    """A browser whose page takes a while: after a step the old page stays `lands` seconds, then the new one says
    that it is loading for `loads` seconds, then it is all there."""
    PAGE_SETTLE = 2.5

    def __init__(self):
        super().__init__()
        self.app = "Safari"
        self.lands, self.loads, self.stepped = 0.0, 0.0, 0.0
        self.more = None                    # an element that a step adds at once, to a page that otherwise stays
        self.opens = None                   # the title of a second browser window that a step brings
        self.new = NEW_PAGE                 # what is listed once it has loaded
        self.banner = []                    # a dialog over every page after a step, until "Reject all" is clicked

    def desk(self):
        new = [{"id": 7, "pid": 1, "app": "Safari", "title": self.opens, "frame": [0, 0, 400, 300]}]
        return new if self.stepped and self.opens is not None else []

    def act(self, tool, args):
        out = tv.DryRunBackend.act(self, tool, args)
        if tool in ("click", "type_text", "press", "open_app"):
            self.stepped = self.acted = time.time()
        if args.get("on") == "B9":
            self.banner = []
        return out

    def see(self, app=None):
        if self.acted:
            self.looks.append(time.time() - self.acted)
        since = time.time() - self.stepped if self.stepped else -1
        rows = OLD_PAGE if since < self.lands else LOADING if since < self.lands + self.loads else self.new
        if self.more and self.stepped:
            rows = [*rows, self.more]
        if self.stepped:
            rows = [*rows, *self.banner]
        elements = [{"id": i, "role": r, "label": n, "value": "", **({"frame": f[0]} if f else {})} for i, r, n, *f in rows]
        return {"text": tv.screen_text("Safari", elements), "image": None, "elements": elements, "window": "Shop",
                "labels": {e["id"]: e["label"] for e in elements}, "focus": self.focus, "number": 3}


class PageLoads(Base):
    def after(self, *steps, **page):
        """The answer to the last of these steps on a shop that loads like this, and when each look came after it."""
        self.backend = self.engine.backend = Shop()
        self.engine.tools = tv.ScreenTools(self.hub, self.backend)
        for key, value in page.items():
            setattr(self.backend, key, value)
        self.model.script = [call("see"), *steps, say("ok")]
        self.engine.start("get eggs")
        self.wait_done()
        return self.last_tool_results()[-1], self.backend.looks

    def assert_loaded(self, said):
        self.assertIn("B7  button  Add to cart - Eggs", said)
        self.assertNotIn("loading search results", said)

    def test_a_page_that_is_there_at_once_is_not_waited_for(self):
        said, looks = self.after(call("click", on="L1", label="Eggs"))
        self.assert_loaded(said)                        # "Loading more as you scroll" is no sign of loading
        self.assertEqual(len(looks), 1)

    def test_a_link_is_looked_at_once_the_new_page_has_loaded(self):
        said, looks = self.after(call("click", on="L1", label="Eggs"), lands=0.5, loads=0.8)
        self.assert_loaded(said)
        self.assertGreaterEqual(looks[-1], 1.29)

    def test_return_in_the_address_bar_waits_for_the_page_although_the_old_one_still_shows(self):
        said, looks = self.after(call("hotkey", keys="cmd,l"),
                                 call("type_text", text="walmart.ca/eggs", press_return=True), lands=1.2)
        self.assert_loaded(said)
        self.assertGreaterEqual(looks[-1], 1.19)

    def test_return_as_a_key_of_its_own_counts_too(self):
        said, _ = self.after(call("hotkey", keys="cmd,l"), call("press", key="return"), lands=1.0, loads=0.5)
        self.assert_loaded(said)

    def test_a_return_that_loads_a_page_gives_no_reason_to_look_again(self):
        said, _ = self.after(call("hotkey", keys="cmd,l"), call("type_text", text="eggs", press_return=True), lands=0.3)
        self.assertIn("Return was pressed after the text.", said)
        self.assertNotIn("call see first", said)

    def test_return_in_a_search_box_counts_too(self):
        said, _ = self.after(call("press", key="return"), lands=1.0, focus="search")
        self.assert_loaded(said)

    def test_the_suggestions_under_an_address_bar_are_no_page_in_another_window(self):
        """They are a window of the browser with no title, and the wait must go on."""
        said, _ = self.after(call("click", on="L1", label="Eggs"), lands=0.8, opens="")
        self.assert_loaded(said)

    def test_a_page_that_is_still_loading_after_the_longest_wait_says_so(self):
        said, looks = self.after(call("click", on="L1", label="Eggs"), loads=60)
        self.assertIn("The page was still loading 2.5 seconds later", said)
        self.assertGreaterEqual(looks[-1], 2.4)
        self.assertLess(looks[-1], 5)

    def test_a_dialog_over_a_loading_page_is_shown_at_once_and_the_click_that_closes_it_waits_for_the_page(self):
        eggs, reject = call("click", on="L1", label="Eggs"), call("click", on="B9", label="Reject all")
        said, looks = self.after(eggs, loads=60, banner=BANNER)
        self.assertIn("The page is still loading behind a dialog.", said)
        self.assertLess(looks[-1], 1.5)
        said, looks = self.after(eggs, reject, loads=0.8, banner=BANNER)
        self.assert_loaded(said)
        self.assertGreaterEqual(looks[-1], 0.79)

    def test_a_dialog_with_no_button_in_it_does_not_end_the_wait(self):
        said, _ = self.after(call("click", on="L1", label="Eggs"), loads=0.8, banner=BANNER[:1])
        self.assert_loaded(said)

    def test_a_link_that_changes_a_little_is_looked_at_again_once_it_has_stopped(self):
        said, looks = self.after(call("click", on="L1", label="Eggs"), lands=60, more=("B9", "button", "Close"))
        self.assertNotIn("before this step", said)
        self.assertGreaterEqual(looks[-1], 1.0)
        self.assertLess(looks[-1], 2.4)

    def test_a_small_change_counts_at_once_when_a_sign_of_loading_has_gone(self):
        said, looks = self.after(call("click", on="L1", label="Eggs"), loads=0.6, new=OLD_PAGE,
                                 more=("B9", "button", "Close"))
        self.assertIn("B9  button  Close", said)
        self.assertLess(looks[-1], 1.4)                 # 0.6 s of loading, and none of the 1 s of standing still

    def test_a_link_that_changes_nothing_says_so(self):
        said, looks = self.after(call("click", on="L1", label="Eggs"), lands=60)
        self.assertIn("The page looks as it did before this step 2.5 seconds later.", said)

    def to_a_tab(self, **page):
        """The same for a tab that is open already, reached with a click on it and with open_app."""
        def pick(tools, run, args):
            args["tab_at"] = [1, 0, args["tab"]]
        with mock.patch.object(tv, "on_browser_tab", lambda element, _: bool(element) and element["id"] == "B1"), \
                mock.patch.object(tv.ScreenTools, "_pick_tab", pick):
            for step in (call("click", on="B1", label="Filters"), call("open_app", name="Safari", tab="Eggs")):
                with self.subTest(step=step):
                    yield self.after(step, **page)

    def test_a_tab_that_the_browser_loads_again_is_waited_for(self):
        for said, looks in self.to_a_tab(loads=0.8):
            self.assert_loaded(said)
            self.assertGreaterEqual(looks[-1], 0.79)

    def test_a_tab_that_shows_already_is_not_waited_for(self):
        for said, looks in self.to_a_tab(lands=60):
            self.assertNotIn("before this step", said)
            self.assertLess(looks[-1], 2.0)

    def test_a_button_or_a_return_outside_a_search_box_is_not_a_page_load(self):
        self.auto_answer("go")                  # a Return can send something, so it waits for a yes
        for steps in ([call("click", on="B1", label="Filters")], [call("press", key="return")]):
            said, looks = self.after(*steps, lands=60)
            self.assertLess(looks[-1], 2.0, steps)
            self.assertNotIn("before this step", said)

    def test_what_says_that_a_page_is_loading(self):
        def says(role, name, **more):
            return tv.says_loading([{"id": "e1", "role": role, "label": name, "value": "", **more}], [0, 0, 100, 100])
        self.assertTrue(says("group", "loading search results"))
        self.assertTrue(says("busy indicator", ""))
        self.assertTrue(says("text", "Loading\u2026"))
        self.assertFalse(says("text", "Loading more as you scroll"))
        self.assertFalse(says("button", "Loading dock hours"))
        self.assertFalse(says("group", "Downloading"))
        self.assertFalse(says("group", "loading", frame=[0, 500, 10, 10]))      # below what the window shows
        self.assertFalse(says("group", "loading", flat=True))

    def test_which_titles_say_that_the_page_has_not_come(self):
        for title, waits in (("walmart.ca/en/search?q=eggs - Google Chrome", True), ("Untitled - Brave", True),
                             ("https://example.com - Brave", True), ("Loading\u2026", True),
                             ("eggs - eggs | Walmart Canada - Google Chrome", False), ("New Tab - Google Chrome", False),
                             ("notes.txt", False), ("", False)):
            self.assertEqual(tv.title_is_loading(title), waits, title)


class RealBackend(WindowStandIn):
    def test_the_title_read_is_the_front_windows(self):
        self.mac(apps={"Safari": 21}, windows={21: [row(2, 1, shown=False, title="Behind"), row(1, 0, title="In front")]})
        read = self.engine.backend.title_reader("safari")
        self.assertEqual(read(), "In front")
        self.assertEqual(self.engine.backend.title_reader("Brave Browser")(), "")      # it isn't open

    def test_stepping_aside_goes_on_soon_after_another_app_is_in_front(self):
        backend = self.engine.backend
        backend.settle = 0.6

        def step_aside(*fronts):
            """Seconds it takes when these apps are in front, one after the other. The last one stays."""
            answers, clock = list(fronts), Clock()
            with mock.patch.object(backend, "front_app", lambda: answers.pop(0) if len(answers) > 1 else answers[0]), \
                    mock.patch.object(tv, "time", clock):
                backend.step_aside()
            return clock.now

        with mock.patch.object(backend, "_run"), mock.patch.object(backend, "_wake_page"), \
                mock.patch.object(backend, "_takes", return_value=True):
            self.assertLess(step_aside("Lurch", "Lurch", None, "Notes"), 0.55)
            self.assertGreaterEqual(step_aside("Lurch"), 0.59)           # it never leaves, so the old time passes

    def test_going_back_to_an_app_goes_on_soon_after_it_is_in_front(self):
        backend = self.engine.backend
        backend.settle = 0.6

        def activate(name):
            with mock.patch.object(tv, "time", Clock()) as clock:
                backend.activate(name)
            return clock.now

        with mock.patch.object(backend, "_run"), mock.patch.object(backend, "_wake_page"), \
                mock.patch.object(backend, "_takes", return_value=True):
            self.assertLess(activate("Notes"), 0.55)        # it is in front at once
            self.assertGreaterEqual(activate("Safari"), 0.59)      # it never is, so the old time passes
