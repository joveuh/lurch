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
