"""Tests for an app that is in front and shows no window, and for a menu path that fails halfway.

On 2026-12-24 at 01:30 the owner asked for walmart.ca in Chrome 3 times and never got a window. Another program was
running Chrome with no window, for a check of a web page. The owner had quit their own Chrome, so macOS took the hidden
one for it, brought that to the front and handed it every address. Lurch waited 10 seconds, said done, and then refused
the 2 steps that would have made a window. Here macOS, Peekaboo and the owner are stand-ins, and so is the clock.

Run everything with:  python3 -m unittest discover -s tests
"""
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402
import lurch as tv  # noqa: E402
import test_shared_keyboard as shared  # noqa: E402
from test_lurch import Base, call, say  # noqa: E402

CHROME, HIDDEN, BRAVE, TIMER, TEAM = 66, 67, 77, shared.TIMER, shared.CHAT
APPS = {CHROME: "Google Chrome", HIDDEN: "Google Chrome", BRAVE: "Brave Browser"}
WALMART = "https://walmart.ca"
AS_A_CHECK = "--headless --user-data-dir=/tmp/playwright_x --remote-debugging-pipe"
NO_WINDOW = "{} has no window that can be looked at right now. Open one of its windows, or work in another app."


class Clock:
    """Time that passes only while Lurch waits, and a hair with each look at the clock."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        self.now += 0.001
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Mac(shared.SharedMac):
    """`bare` is the process in front when it shows no window. `running` holds the apps that run, with a window or not,
    and `hidden` the ones among them that another program runs with none."""
    PAUSE, OWNER_WAIT, LAUNCH_WAIT = 0.12, 0.5, tv.PeekabooBackend.LAUNCH_WAIT

    def __init__(self, folder):
        super().__init__(folder)
        self.screen = [self.window(shared.OTHER, TEAM, "Team")]
        self.bare, self.running, self.hidden = None, {TEAM: "Chat"}, set()
        self.opens = True                       # whether an app that is asked to open makes itself a window
        self.commands = {}                      # what each shortcut of a menu item does: "cmd,n" -> a function
        self.tabs, self.pressed, self.opened, self.menus = [], [], [], []
        self.stuck_menu = None                  # the menu bar item whose menu is open

    # -- macOS
    def front_app(self):
        if self.bare is None:
            return super().front_app()
        self._process = (self.bare, f"/Applications/{shared.APPS[self.bare]}.app")
        return shared.APPS[self.bare]

    def front(self, number):
        super().front(number)
        self.bare = None

    def open_apps(self):
        rows = [{"name": name, "pid": pid} for pid, name in self.running.items()]
        with mock.patch.object(self, "_list", return_value=rows):
            return tv.PeekabooBackend.open_apps(self)

    def new_window(self, pid, *tabs):
        self.screen.append(self.window(900 + pid + len(self.screen), pid, tabs[0] if tabs else "New Tab"))
        self.front(self.screen[-1]["id"])

    def comes_up(self, pid, address=None):
        """An app of the owner's is asked to open, with or without an address."""
        self.running[pid] = shared.APPS[pid]
        if self.of(pid):
            self.front(self.of(pid)["id"])
        elif self.opens:
            self.new_window(pid)
        else:
            self.bare = pid                     # it is in front, and the address is lost
            return
        if address:
            self.tabs.append((pid, address))
            self.screen[0]["title"] = tv.site_of(address)

    def program(self, argv, **_):
        """The programs of macOS that Lurch starts."""
        answer = subprocess.CompletedProcess(argv, 0, "", "")
        if argv[0] == "ps" and "comm=" not in argv:
            rows = [f"{pid} /Applications/{name}.app/Contents/MacOS/{name}" + (f" {AS_A_CHECK}" if pid in self.hidden else "")
                    for pid, name in self.running.items()]
            rows += ["88 /tmp/ms-playwright/chrome-headless-shell --headless --no-sandbox",
                     f"89 /Applications/Google Chrome.app/Contents/Helpers/Helper.app/Contents/MacOS/Helper --type=renderer {AS_A_CHECK}",
                     "90 /usr/bin/grep -- --headless-notes"]
            answer.stdout = "\n".join(rows)
        elif argv[0] == "open":
            self.opened.append(argv[1:])
            name = argv[argv.index("-a") + 1]
            address = argv[-1] if argv[-1].startswith("http") else None
            mine = next(pid for pid, app in shared.APPS.items() if app == name and pid not in self.hidden)
            taken = [pid for pid in self.running if self.running[pid] == name]
            hidden = [pid for pid in taken if pid in self.hidden]
            if hidden and "-n" not in argv:     # macOS takes the copy that runs already for the app, window or not
                self.bare = hidden[0]
            else:
                self.comes_up(mine, address)
        return answer

    def press_shortcut(self, pid, keys):
        self.pressed.append((pid, keys))
        if keys not in self.commands:
            return False
        self.commands[keys]()
        return True

    def answers(self):
        real = scratch_home.REAL.get("unseen_processes", lambda: {})
        return {**super().answers(), "unseen_processes": real, "press_shortcut": self.press_shortcut,
                "leave_menu": lambda pid, path: self.leave_menu(pid, path),
                "built_on_chromium": lambda bundle: "Chrome" in (bundle or "") or "Brave" in (bundle or ""),
                "seconds_since": lambda events, states=(1,): 999.0,
                "front_frame": lambda pid: None if self.bare else self.of(pid) and self.of(pid)["frame"]}

    def leave_menu(self, pid, path):
        self.menus.append((pid, path))
        self.stuck_menu = None
        return True, "New Split View", "Tab", ["New Tab to the Right", "Add Tab to New Split View"]

    # -- Peekaboo
    def _run(self, argv, timeout=40.0, tail=None, until=None):
        if argv[:2] == ["app", "launch"]:
            self.asked.append(list(argv))
            pids = [pid for pid, name in self.running.items() if tv.same_app(name, argv[2])]
            if "--foreground" not in argv:      # it can't say which of 2 copies was meant, or finds no window to go by
                raise tv.ToolError("The screen tool failed: the app is not ready")
            if any(pid in self.hidden for pid in pids):
                self.bare = next(pid for pid in pids if pid in self.hidden)
                raise tv.Unconfirmed("The screen tool failed: Launch application was dispatched, but completion could not be confirmed.")
            self.comes_up(next(pid for pid, name in shared.APPS.items() if tv.same_app(name, argv[2]) and pid not in self.hidden))
            return "{}"
        if argv[0] == "see" and self.bare and "--window-id" not in argv:
            raise tv.ToolError(NO_WINDOW.format(shared.APPS[self.bare]))
        if argv[:2] == ["menu", "click"] and argv[-1] in ("Tab > New Split View", "--json") and "Tab > New Split View" in argv:
            self.stuck_menu = "Tab"
            raise tv.Unconfirmed("The screen tool failed: Menu traversal stopped after part of 'Tab > New Split View' was dispatched.")
        if argv[:2] == ["menu", "click"] and argv[3].startswith("PID:"):
            self.landed.append(("menu", int(argv[3][4:]), argv[5]))
            return "{}"
        if argv[:2] == ["menu", "click"] and self.bare:
            self.landed.append(("menu", self.bare, argv[-1]))
            return "{}"
        return super()._run(argv, timeout, tail, until)


class NoWindow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tv-test-")
        self.addCleanup(folder.cleanup)
        names = mock.patch.dict(shared.APPS, APPS)
        names.start()
        self.addCleanup(names.stop)
        self.mac, self.clock = Mac(folder.name), Clock()
        self.stand_in(self.mac)
        self.mac.begin()

    def stand_in(self, mac):
        for name, stand_in in mac.answers().items():
            patch = mock.patch.object(tv, name, side_effect=stand_in, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        clock = types.SimpleNamespace(**{**vars(time), "time": self.clock.time, "sleep": self.clock.sleep})
        for patch in (mock.patch.object(tv, "time", clock), mock.patch.object(tv.subprocess, "run", side_effect=mac.program)):
            patch.start()
            self.addCleanup(patch.stop)

    def took(self, tool, **args):
        """What a step answers, or why it failed, and the seconds it took."""
        began = self.clock.now
        try:
            said = self.mac.act(tool, args)
        except tv.ToolError as exc:
            said = str(exc)
        return said, self.clock.now - began

    def another_program_runs_chrome(self):
        """As at 01:30: a check of a web page runs Chrome with no window, and the owner's own has been quit."""
        self.mac.hidden.add(HIDDEN)
        self.mac.running[HIDDEN] = "Google Chrome"


class ChromeOfAnotherProgram(NoWindow):
    def setUp(self):
        super().setUp()
        self.another_program_runs_chrome()

    def test_the_address_opens_in_a_window_of_the_owners_chrome(self):
        said, took = self.took("open_address", address=WALMART, app="Google Chrome")
        self.assertNotIn("no window", said)
        self.assertEqual((self.mac.tabs, self.mac.front_app(), self.mac.bare), ([(CHROME, WALMART)], "Google Chrome", None))
        self.assertEqual(self.mac.opened, [["-n", "-a", "Google Chrome", "--args", WALMART]])
        self.assertLess(took, 8)

    def test_the_app_opens_with_a_window_and_without_a_wait(self):
        said, took = self.took("open_app", name="Google Chrome")
        self.assertEqual((said, self.mac.screen[0]["pid"], self.mac.bare), ("Done.", CHROME, None))
        self.assertLess(took, 8)

    def test_the_owners_chrome_that_runs_beside_it_is_the_one_that_is_meant(self):
        self.mac.comes_up(CHROME)
        self.mac.front(shared.OTHER)
        self.assertEqual(self.mac.open_apps()["Google Chrome"], CHROME)
        said, _ = self.took("open_app", name="Google Chrome")
        self.assertEqual((said, self.mac.screen[0]["pid"], self.mac.opened), ("Done.", CHROME, []))
        self.took("open_address", address=WALMART, app="Google Chrome")
        self.assertEqual(self.mac.tabs, [(CHROME, WALMART)])
        self.took("menu_click", app="Google Chrome", path="File > New Window")          # by its number: the name fits both
        self.assertEqual(self.mac.landed, [("menu", CHROME, "File > New Window")])

    def test_a_browser_that_is_not_run_that_way_opens_as_before(self):
        self.took("open_address", address=WALMART, app="Brave Browser")
        self.assertEqual((self.mac.opened, self.mac.tabs), ([["-a", "Brave Browser", WALMART]], [(BRAVE, WALMART)]))

    def test_when_no_window_comes_the_answer_says_why_and_offers_the_other_browser(self):
        self.mac.new_window(BRAVE, "News")
        self.mac.running[BRAVE], self.mac.opens = "Brave Browser", False
        for tool, args in (("open_address", {"address": WALMART, "app": "Google Chrome"}), ("open_app", {"name": "Google Chrome"})):
            said, took = self.took(tool, **args)
            self.assertIn("Google Chrome is running, but it shows no window and didn't open one when asked.", said)
            self.assertIn("Another program runs a copy of it with no window", said)
            self.assertIn("offer to do it in Brave Browser, which has a window open.", said)
            self.assertLess(took, 8)
        self.assertEqual([app for app, _ in self.mac.tabs], [])


class WhichProcessesAreHidden(NoWindow):
    def test_only_a_program_run_without_a_window_is_left_out(self):
        self.another_program_runs_chrome()
        self.mac.running.update({CHROME: "Google Chrome", 88: "chrome-headless-shell"})
        self.assertEqual(tv.unseen_processes(), {HIDDEN: "/Applications/Google Chrome.app", 88: ""})
        self.assertEqual(self.mac.open_apps(), {"Chat": TEAM, "Google Chrome": CHROME})


class AnAppInFrontWithNoWindow(NoWindow):
    """The owner's own app runs, and all of its windows are closed."""

    def in_front(self, pid, opens=False):
        self.mac.running[pid], self.mac.bare, self.mac.opens = shared.APPS[pid], pid, opens
        self.mac.begin()

    def test_a_browser_gets_a_new_window_through_its_own_menu(self):
        for tool, args in (("open_app", {"name": "Google Chrome"}), ("open_address", {"address": WALMART, "app": "Google Chrome"})):
            with self.subTest(tool=tool):
                self.mac.screen, self.mac.tabs = [self.mac.window(shared.OTHER, TEAM, "Team")], []
                self.in_front(CHROME)
                self.mac.commands["cmd,n"] = lambda: self.mac.new_window(CHROME)
                said, took = self.took(tool, **args)
                self.assertNotIn("no window", said)
                self.assertEqual((self.mac.screen[0]["pid"], self.mac.pressed[-1]), (CHROME, (CHROME, "cmd,n")))
                self.assertEqual(self.mac.tabs, [(CHROME, WALMART)] if tool == "open_address" else [])
                self.assertEqual((self.mac.landed, took < 8), ([], True))       # no key went out

    def test_any_other_app_is_said_to_have_no_window_and_nothing_is_made_in_it(self):
        self.mac.commands["cmd,n"] = lambda: self.mac.new_window(TIMER)
        self.in_front(TIMER)
        said, took = self.took("open_app", name="Timer")
        self.assertIn("Timer is in front, but it shows no window.", said)
        self.assertEqual((self.mac.pressed, self.mac.landed), ([], []))
        self.assertLess(took, 8)

    def test_a_window_in_the_dock_is_named_and_no_second_one_is_made(self):
        self.mac.away = [self.mac.window(501, CHROME, "Groceries")]
        self.in_front(CHROME)
        said, _ = self.took("open_app", name="Google Chrome")
        self.assertIn("is in the Dock, hidden or on another desktop. Call open_app with Google Chrome and window 501", said)
        self.assertEqual(self.mac.pressed, [])
        said, _ = self.took("open_address", address=WALMART, app="Google Chrome")
        self.assertIn("The address has gone to it, so don't open that again.", said)

    def test_the_wait_ends_as_soon_as_the_app_is_in_front(self):
        """At 01:30 Peekaboo couldn't confirm the launch or name the app, and Chrome was in front the whole time."""
        self.in_front(CHROME, opens=True)
        with mock.patch.object(self.mac, "_action", side_effect=tv.Unconfirmed("The screen tool failed: not confirmed")):
            said, took = self.took("open_app", name="Google Chrome")
        self.assertIn("it shows no window", said)
        self.assertLess(took, 6)

    def test_stop_ends_it_and_no_window_is_asked_for(self):
        self.in_front(CHROME)
        self.mac.should_stop = lambda: True
        with self.assertRaises(tv.Stopped):
            self.mac.act("open_app", {"name": "Google Chrome"})
        self.assertEqual(self.mac.pressed, [])


class AMenuPathThatFailsHalfway(NoWindow):
    def setUp(self):
        super().setUp()
        self.mac.comes_up(CHROME)
        self.mac.begin()
        self.mac.see()

    def test_the_menu_is_closed_and_the_answer_lists_what_it_holds(self):
        with self.assertRaises(tv.ToolError) as failed:
            self.mac.act("menu_click", {"app": "Google Chrome", "path": "Tab > New Split View"})
        self.assertNotIsInstance(failed.exception, tv.Unconfirmed)              # nothing was chosen, and that is certain
        self.assertEqual(str(failed.exception), 'Google Chrome has no "New Split View" in its Tab menu, so nothing was chosen. '
                                                "That menu holds: New Tab to the Right; Add Tab to New Split View.")
        self.assertEqual((self.mac.stuck_menu, self.mac.menus), (None, [(CHROME, "Tab > New Split View")]))

    def test_a_menu_that_stays_open_gets_escape(self):
        with mock.patch.object(tv, "leave_menu", return_value=(False, None, "", [])), self.assertRaises(tv.Unconfirmed):
            self.mac.act("menu_click", {"app": "Google Chrome", "path": "Tab > New Split View"})
        self.assertEqual([(where, what) for _, where, what in self.mac.landed], [(self.mac.of(CHROME)["id"], "escape")])


class MenuBar(shared.Elements):
    """A menu bar of dicts, in place of macOS's accessibility."""

    def __init__(self, *menus, closes=True):
        self.closes, self.did = closes, []
        super().__init__({"AXMenuBar": {"kids": list(menus)}})

    @staticmethod
    def item(title, *kids, **more):
        return {"AXTitle": title, "AXEnabled": True, "role": "AXMenuItem", **more,
                "kids": [{"role": "AXMenu", "kids": list(kids)}] if kids else []}

    def children(self, element, most=20):
        return (element or {}).get("kids", [])[:most]

    def text(self, value, room=4096):
        return value or ""

    def number(self, value):
        return value

    def press(self, element, action="AXPress"):
        self.did.append((element.get("AXTitle", ""), action))
        if action == "AXCancel" and self.closes:
            element["AXSelected"] = False
        return 0


class TheMenusThemselves(unittest.TestCase):
    def bar(self, **how):
        item = MenuBar.item
        return MenuBar(item("Chrome", item("About")), item("File", item("New Incognito Window", AXMenuItemCmdChar="N", AXMenuItemCmdModifiers=1),
                       item("New Window", AXMenuItemCmdChar="N", AXMenuItemCmdModifiers=0),
                       item("Close Window", AXMenuItemCmdChar="W", AXMenuItemCmdModifiers=1, AXEnabled=False)),
                       item("Tab", item("New Tab to the Right"), item(""), item("Add Tab to New Split View"), AXSelected=True), **how)

    def ask(self, name, bar, *args):
        with mock.patch.object(tv, "Accessibility", bar):
            return scratch_home.REAL[name](1, *args)

    def test_a_shortcut_presses_the_item_with_exactly_those_keys(self):
        for keys, pressed in (("cmd,n", ["New Window"]), ("cmd,shift,n", ["New Incognito Window"]), ("cmd,shift,w", []),
                              ("cmd,j", []), ("ctrl,n", []), ("cmd,left", [])):
            bar = self.bar()
            self.assertEqual(self.ask("press_shortcut", bar, keys), bool(pressed), keys)
            self.assertEqual(bar.did, [(title, "AXPress") for title in pressed], keys)

    def test_the_item_that_isnt_there_is_named_with_the_ones_that_are(self):
        for path, missing, menu, holds in (
                ("Tab > New Split View", "New Split View", "Tab", ["New Tab to the Right", "Add Tab to New Split View"]),
                ("Tabs > New Split View", "Tabs", "", ["Chrome", "File", "Tab"]),
                ("file > new window", None, "File", ["New Incognito Window", "New Window", "Close Window"])):
            bar = self.bar()
            self.assertEqual(self.ask("leave_menu", bar, path), (True, missing, menu, holds), path)
            self.assertEqual(bar.did, [("Tab", "AXCancel")])                    # only the menu that was open

    def test_a_menu_that_doesnt_close_and_a_mac_that_doesnt_answer_are_said(self):
        self.assertFalse(self.ask("leave_menu", self.bar(closes=False), "Tab > X")[0])
        with mock.patch.object(tv, "Accessibility", side_effect=OSError):
            self.assertEqual(scratch_home.REAL["leave_menu"](1, "Tab > X"), (True, None, "", []))
            self.assertFalse(scratch_home.REAL["press_shortcut"](1, "cmd,n"))


class WholeCommands(NoWindow, Base):
    """The model's steps on an app with no window, through the screen tools and their safety checks."""

    def setUp(self):
        Base.setUp(self)
        names = mock.patch.dict(shared.APPS, APPS)
        names.start()
        self.addCleanup(names.stop)
        self.mac, self.clock = Mac(self.tmp), Clock()
        self.mac.settings = self.settings
        for name, stand_in in self.mac.answers().items():
            patch = mock.patch.object(tv, name, side_effect=stand_in, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        run = subprocess.run
        only = mock.patch.object(tv.subprocess, "run", side_effect=lambda argv, **how:
                                 self.mac.program(argv, **how) if argv[0] in ("open", "ps") else run(argv, **how))
        only.start()
        self.addCleanup(only.stop)
        self.mac.LAUNCH_WAIT = self.mac.WINDOW_WAIT = self.mac.BROWSER_WAIT = 0.3
        self.engine.backend = self.mac
        self.engine.tools = tv.ScreenTools(self.hub, self.mac)
        self.mac.running[TIMER], self.mac.bare, self.mac.opens = "Timer", TIMER, False

    def told(self, *script):
        self.model.script = [*script, say("ok")]
        self.engine.start("start a new timer")
        self.wait_done()
        return self.last_tool_results()

    def test_a_shortcut_and_a_menu_command_reach_the_app_in_front_that_shows_no_window(self):
        self.mac.commands["cmd,n"] = lambda: self.mac.new_window(TIMER)
        said = self.told(call("open_app", name="Timer"), call("hotkey", keys="cmd,n"))
        self.assertIn("Timer is in front, but it shows no window.", said[0])
        self.assertNotIn("I couldn't look at the screen", said[0])
        self.assertIn("The screen now:\nFrontmost app: Timer", said[1])
        self.assertEqual((self.mac.pressed, self.mac.landed), ([(TIMER, "cmd,n")], []))

    def test_a_menu_command_goes_to_that_app_too(self):
        self.told(call("menu_click", path="File > New Timer", app="Timer"))
        self.assertEqual([(kind, where) for kind, where, _ in self.mac.landed], [("menu", TIMER)])

    def test_a_shortcut_that_no_menu_has_sends_no_key(self):
        said = self.told(call("hotkey", keys="cmd,j"))
        self.assertIn("Timer shows no window, and no command in its menus has the shortcut cmd+j, so nothing was pressed.", said[0])
        self.assertEqual(self.mac.landed, [])

    def test_every_other_step_still_needs_a_window(self):
        said = self.told(call("press", key="delete"), call("type_text", text="milk"), call("scroll", direction="down"))
        for answer in said:
            self.assertIn("Timer has no window that can be looked at right now.", answer)
        self.assertEqual((self.mac.landed, self.mac.pressed), ([], []))

    def test_with_the_owners_window_in_front_nothing_goes_out(self):
        """The command began in Timer. Then the owner clicked into their chat."""
        self.mac.commands["cmd,n"] = lambda: self.mac.new_window(TIMER)
        self.mac.hands.acted_since = lambda *_: True
        see = self.mac.see

        def they_click_away(app=None):
            self.mac.front(shared.OTHER)
            return see(app)
        self.mac.see = they_click_away
        said = self.told(call("hotkey", keys="cmd,n"), call("menu_click", path="File > New Timer", app="Timer"))
        self.assertEqual((self.mac.landed, self.mac.pressed), ([], []))
        self.assertIn("The window in front is the owner's.", said[0])

    def test_what_needs_a_go_still_needs_one(self):
        asked = self.auto_answer("cancel")
        self.told(call("hotkey", keys="cmd,q"), call("menu_click", path="File > Delete Timer", app="Timer"))
        self.assertEqual((len(asked), self.mac.landed, self.mac.pressed), (2, [], []))

    def test_after_the_go_the_step_is_done(self):
        self.mac.commands["cmd,q"] = lambda: None
        asked = self.auto_answer("go")
        self.told(call("hotkey", keys="cmd,q"))
        self.assertEqual((len(asked), self.mac.pressed, self.mac.landed), (1, [(TIMER, "cmd,q")], []))

    def test_an_app_that_is_off_limits_stays_so(self):
        self.settings.update({"blocked_apps": ["Timer"]})
        said = self.told(call("hotkey", keys="cmd,n"))
        self.assertIn("Timer is off limits", said[0])
        self.assertEqual(self.mac.pressed, [])


if __name__ == "__main__":
    unittest.main()
