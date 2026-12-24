"""Tests for closing an app's window, in front or behind others, without opening the app first.

On 2026-12-22 the owner said "can you close the settings window?" with System Settings open behind another
app, and got the card "Open System Settings?". Every tool but open_app worked on the app in front only, so the
model could not close that window without bringing the app forward, and System Settings asks for every step.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import os
import sys
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_lurch import Base, FrontPeekaboo, call, say, question  # noqa: E402


class Close(Base):
    def closed(self):
        """The apps whose window was closed, in order."""
        return [args["app"] for tool, args in self.backend.calls if tool == "close_window"]

    def run_with(self, *script, command="tidy up"):
        self.model.script = list(script)
        self.engine.start(command)
        self.wait_done()

    def confirm(self):
        return self.wait_for(lambda: (self.cards("confirm") or [None])[0], what="a confirm card")


# --------------------------------------------------------------------------- what needs a Go

class PolicyTests(Close):
    def decide(self, tool, front="Notes", **args):
        return tv.decide(tool, args, settings=self.settings, front_app=front, element_label=None)[0]

    def test_closing_a_window_needs_no_go_and_neither_does_the_system_settings_window(self):
        for front in ("Notes", "Terminal", None):               # it is judged by the app it names, never by the one in front
            self.assertEqual(self.decide("close_window", front=front, app="Safari"), "allow", front)
            self.assertEqual(self.decide("close_window", front=front, app="System Settings"), "allow", front)
        self.assertEqual(self.decide("close_window", app="System Preferences"), "allow")
        self.assertEqual(self.decide("hotkey", front="System Settings", keys="cmd,w"), "allow")      # the same step by keyboard

    def test_every_other_step_that_was_held_is_still_held(self):
        for name in tv.DEFAULT_ASK_APPS:
            if name not in ("System Settings", "System Preferences"):
                self.assertEqual(self.decide("close_window", app=name), "ask", name)      # it can end what runs there
                self.assertEqual(self.decide("hotkey", front=name, keys="cmd,w"), "ask", name)
        for tool, args in (("hotkey", {"keys": "cmd,q"}), ("hotkey", {"keys": "cmd,alt,w"}), ("press", {"key": "return"}),
                           ("click", {"on": "B1"}), ("type_text", {"text": "x"}), ("scroll", {"direction": "down"}),
                           ("menu_click", {"app": "System Settings", "path": "File > Close Window"})):
            self.assertEqual(self.decide(tool, front="System Settings", **args), "ask", tool)
        self.assertEqual(self.decide("open_app", name="System Settings"), "ask")
        self.assertEqual(self.decide("close_window", app="My System Settings"), "ask")    # only the very name is let through

    def test_with_auto_mode_off_every_close_asks(self):
        self.settings.update({"auto_mode": False})
        for app in ("Safari", "System Settings"):
            self.assertEqual(self.decide("close_window", app=app), "ask", app)
        self.assertEqual(self.decide("hotkey", front="System Settings", keys="cmd,w"), "ask")


# --------------------------------------------------------------------------- a model that closes a window

class ModelTests(Close):
    def test_system_settings_behind_another_app_is_closed_without_being_opened_or_asked_about(self):
        self.run_with(call("close_window", app="System Settings"), say("I closed it."),
                      command="can you close the settings window?")
        self.assertEqual([tool for tool, _ in self.backend.calls], ["close_window"])
        self.assertEqual(self.closed(), ["System Settings"])
        self.assertEqual(self.cards("confirm"), [])
        self.assertEqual(self.run_lines()[-1]["asks"], 0)
        self.assertEqual(self.backend.app, "Notes")                                   # the app in front is still in front
        line = self.log_lines()[-1]
        self.assertEqual((line["tool"], line["target"], line["outcome"]), ("close_window", "System Settings", "done"))
        self.assertTrue(self.last_tool_results()[0].startswith("Done"), self.last_tool_results()[0])

    def test_the_model_is_told_to_close_a_window_by_its_app_and_not_to_open_the_app(self):
        self.run_with(say("ok"))
        sent = self.model.requests[0]
        tool = next(t["function"] for t in sent["tools"] if t["function"]["name"] == "close_window")
        self.assertIn("don't open the app first", tool["description"])
        self.assertIn("close_window", sent["messages"][0]["content"])

    def test_a_terminal_window_waits_for_a_go_that_says_what_closing_it_can_do(self):
        self.backend.open["Terminal"] = 1
        self.model.script = [call("close_window", app="Terminal"), say("ok")]
        self.engine.start("tidy up")
        card = self.confirm()
        self.assertEqual(question(card), "Close the front Terminal window? That can end what is running in it.")
        self.assertEqual(self.backend.calls, [])
        self.hub.answer(card["id"], "cancel")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])
        self.assertIn("The owner said no", self.last_tool_results()[0])

        self.model.script = [call("close_window", app="Terminal"), say("ok")]
        self.engine.start("tidy up")
        self.hub.answer(self.confirm()["id"], "go")
        self.wait_done()
        self.assertEqual(self.closed(), ["Terminal"])
        self.assertEqual(self.backend.activated, [])                                  # a Go closes it where it is

    def test_with_auto_mode_off_the_card_asks_about_closing_and_not_about_opening(self):
        self.settings.update({"auto_mode": False})
        self.model.script = [call("close_window", app="System Settings"), say("ok")]
        self.engine.start("tidy up")
        card = self.confirm()
        self.assertEqual(question(card), "Close the front System Settings window?")
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.assertEqual(self.closed(), ["System Settings"])

    def test_the_card_for_a_terminal_says_what_is_at_stake_with_auto_mode_off_too(self):
        self.settings.update({"auto_mode": False})
        self.backend.open["Terminal"] = 1
        self.model.script = [call("close_window", app="Terminal"), say("ok")]
        self.engine.start("tidy up")
        card = self.confirm()
        self.assertEqual(question(card), "Close the front Terminal window? That can end what is running in it.")
        self.hub.answer(card["id"], "cancel")
        self.wait_done()

    def test_a_name_in_another_alphabet_is_found(self):
        self.backend.open["\u5907\u5fd8\u5f55"] = 1                                   # Notes, on a Mac in Chinese
        self.run_with(call("close_window", app="\u5907\u5fd8\u5f55"), say("ok"))
        self.assertEqual(self.closed(), ["\u5907\u5fd8\u5f55"])

    def test_a_go_closes_the_window_it_was_given_for_and_no_other(self):
        self.backend.open["Terminal"] = 2
        self.model.script = [call("close_window", app="Terminal"), say("ok")]
        self.engine.start("tidy up")
        card = self.confirm()
        meant = self.backend.windows("Terminal")[0]["id"]
        plain = self.backend.windows
        self.backend.windows = lambda app: plain(app)[::-1]                           # the owner brings the other one forward
        self.hub.answer(card["id"], "go")
        self.wait_done()
        self.assertEqual(self.backend.calls[0][1]["window"]["id"], meant)

    def test_a_part_of_a_name_counts_only_as_whole_words(self):
        self.backend.open.update({"Google Chrome": 1, "ChatGPT": 1})
        self.run_with(call("close_window", app="Chrome"), call("close_window", app="Chat"), say("ok"))
        self.assertEqual(self.closed(), ["Google Chrome"])                            # and the records hold its full name
        self.assertEqual(self.log_lines()[-1]["target"], "Google Chrome")
        self.assertTrue(self.last_tool_results()[1].startswith(
            "No open app is called Chat. These are open: "
            "Notes, Safari, System Settings, Claude, Brave Browser, Google Chrome, ChatGPT."))

    def test_a_name_that_fits_two_apps_is_not_guessed_at(self):
        self.backend.open.update({"Google Chrome": 1, "Google Drive": 1})
        self.run_with(call("close_window", app="Google"), say("ok"))
        self.assertEqual(self.closed(), [])
        self.assertIn("No open app is called Google. These are open:", self.last_tool_results()[0])

    def test_an_app_that_is_open_with_no_window_is_left_alone(self):
        self.backend.open["Safari"] = 0
        self.run_with(call("close_window", app="Safari"), say("ok"))
        self.assertEqual(self.closed(), [])
        self.assertTrue(self.last_tool_results()[0].startswith(
            "Safari has no window open, so there is nothing to close."))

    def test_the_model_hears_how_many_windows_are_left(self):
        self.backend.open["Safari"] = 3
        self.run_with(call("close_window", app="Safari"), call("close_window", app="Safari"),
                      call("close_window", app="Safari"), say("ok"))
        results = self.last_tool_results()
        self.assertIn("Safari still has 2 more windows on screen.", results[0])
        self.assertIn("Safari still has 1 more window on screen.", results[1])
        self.assertNotIn("still has", results[2])

    def test_a_password_manager_is_off_limits_by_any_name_and_its_windows_are_never_listed(self):
        self.backend.open.update({"Keychain Access": 1, "1Password 7": 1})
        listed, plain = [], self.backend.windows
        self.backend.windows = lambda app: listed.append(app) or plain(app)
        self.run_with(call("close_window", app="Keychain"), call("close_window", app="7"),
                      call("close_window", app="Nothing"), say("ok"))
        results = self.last_tool_results()
        self.assertIn("Keychain is off limits", results[0])
        self.assertIn("1Password 7 is off limits", results[1])
        self.assertTrue(results[2].startswith(
            "No open app is called Nothing. These are open: Notes, Safari, System Settings, Claude, Brave Browser."))
        self.assertEqual((listed, self.closed()), ([], []))

    def test_only_an_everyday_name_is_taken(self):
        self.run_with(call("close_window", app="com.apple.systempreferences"), call("close_window", app="PID:42"),
                      call("close_window"), say("ok"))
        self.assertEqual(self.last_tool_results(), ["close_window needs the app's everyday name, such as Safari."] * 3)
        self.assertEqual(self.backend.calls, [])

    def test_the_terminal_a_command_was_given_in_stays_off_limits(self):
        self.backend.app, self.backend.behind = "kitty", "Notes"
        self.model.script = [call("close_window", app="kitty"), say("ok")]
        self.engine.start("tidy up", via="terminal")
        self.wait_done()
        self.assertEqual(self.last_tool_results()[0], tv.HOME_TEXT)
        self.assertEqual(self.backend.calls, [])

    def test_a_saved_command_closes_the_window_again(self):
        self.run_with(call("close_window", app="Settings"), say("Closed."))
        self.engine.start("save that as clear the desk")
        self.wait_done()
        saved = json.loads((Path(self.tmp) / "saved.json").read_text())["clear the desk"]
        self.assertEqual(saved["steps"], [{"tool": "close_window", "args": {"app": "System Settings"}, "label": None}])
        self.backend.open["System Settings"] = 1
        self.engine.start("run clear the desk")
        self.wait_done()
        self.assertEqual(self.closed(), ["System Settings"] * 2)


# --------------------------------------------------------------------------- said plainly, with no model

class QuickTests(Close):
    def setUp(self):
        super().setUp()
        self.settings.update({"quick_commands": True})

    def test_what_counts_as_a_plain_close(self):
        system = {"steps": [("close_window", {"app": "System Settings"})]}
        own = {"own": "settings", **system}                                           # or this app's own settings window
        for said in ("can you close the settings window?", "Lurch, close the settings window.", "close settings",
                     "Could you please close my settings window for me?", "close the settings app", "close the preferences window"):
            self.assertEqual(tv.parse_quick(said), own, said)
        for said in ("close System Settings", "close the system settings window"):
            self.assertEqual(tv.parse_quick(said), system, said)
        self.assertEqual(tv.parse_quick("Close the Safari window."), {"steps": [("close_window", {"app": "safari"})]})
        self.assertEqual(tv.parse_quick("close my activity monitor window"),
                         {"steps": [("close_window", {"app": "activity monitor"})]})
        in_front = {"steps": [("hotkey", {"keys": "cmd,w"})]}
        for said in ("close window", "close this window", "close the window"):
            self.assertEqual(tv.parse_quick(said), {"own": "", **in_front}, said)
        self.assertEqual(tv.parse_quick("close the tab"), in_front)
        for said in ("close Safari", "close the Safari and Notes windows", "close the settings window and open Notes",
                     "close the window with my email in it", "close the page about the settings window",
                     "don't close the settings window"):
            self.assertIsNone(tv.parse_quick(said), said)

    def test_the_owners_sentence_closes_system_settings_at_once_with_no_card_and_no_model(self):
        self.engine.start("can you close the settings window?", via="mic")
        self.wait_done()
        self.assertEqual(self.closed(), ["System Settings"])
        self.assertEqual([tool for tool, _ in self.backend.calls], ["close_window"])
        self.assertEqual((self.cards(), self.model.requests), ([], []))
        self.assertEqual((self.run_lines()[-1]["runner"], self.run_lines()[-1]["outcome"]), ("quick", "done"))
        self.assertEqual(self.backend.app, "Notes")

    def with_its_own_window(self, title, command="close the settings window", front=tv.OWN_NAME):
        """Give a command while a window of this app with that title is open, in front of Notes or behind it."""
        self.settings.update({"step_aside": True})
        self.engine.app_key = "the desktop app started this server"
        self.backend.app, self.backend.open[tv.OWN_NAME] = front, 1
        self.backend.behind = "Notes" if front == tv.OWN_NAME else "Safari"
        plain = self.backend.windows
        self.backend.windows = lambda app: [{**w, "title": title if app == tv.OWN_NAME else w["title"]} for w in plain(app)]
        self.engine.start(command, via="mic")
        self.wait_done()
        self.assertEqual((self.cards(), self.model.requests), ([], []))
        return [(tool, args.get("app") or args.get("keys")) for tool, args in self.backend.calls]

    def test_the_settings_window_is_this_apps_own_when_that_is_in_front(self):
        self.assertEqual(self.with_its_own_window(tv.OWN_NAME + " Settings"), [("close_window", tv.OWN_NAME)])

    def test_or_when_system_settings_is_not_open(self):
        del self.backend.open["System Settings"]
        self.assertEqual(self.with_its_own_window(tv.OWN_NAME + " Settings", front="Notes"), [("close_window", tv.OWN_NAME)])

    def test_with_both_open_behind_another_app_it_is_system_settings(self):
        self.assertEqual(self.with_its_own_window(tv.OWN_NAME + " Settings", front="Notes"),
                         [("close_window", "System Settings")])

    def test_with_its_setup_window_in_front_it_is_system_settings(self):
        self.assertEqual(self.with_its_own_window("Set Up " + tv.OWN_NAME), [("close_window", "System Settings")])

    def test_this_window_is_this_apps_own_when_that_is_in_front(self):
        # its own window steps aside for a command, and cmd,w then closed a window of the app behind it
        self.assertEqual(self.with_its_own_window("About " + tv.OWN_NAME, "close this window"), [("close_window", tv.OWN_NAME)])

    def test_this_window_is_the_one_in_front_when_that_is_another_apps(self):
        self.assertEqual(self.with_its_own_window(tv.OWN_NAME + " Settings", "close this window", front="Notes"),
                         [("hotkey", "cmd,w")])
        self.assertEqual(self.backend.app, "Notes")

    def test_this_tab_is_never_this_apps_own(self):
        self.assertEqual(self.with_its_own_window(tv.OWN_NAME + " Settings", "close this tab"), [("hotkey", "cmd,w")])

    def test_a_name_that_is_not_the_whole_name_goes_to_the_model(self):
        self.backend.open["Brave Browser"] = 1
        self.model.script = [say("Which browser do you mean?")]
        self.engine.start("close the browser window")
        self.wait_done()
        self.assertEqual(self.closed(), [])
        self.assertEqual(self.cards()[0]["text"], "Which browser do you mean?")

    def test_when_it_is_not_open_the_model_gets_to_say_so(self):
        del self.backend.open["System Settings"]
        self.model.script = [say("System Settings isn't open.")]
        self.engine.start("close the settings window")
        self.wait_done()
        self.assertEqual(self.cards()[0]["text"], "System Settings isn't open.")
        self.assertEqual(self.closed(), [])


# --------------------------------------------------------------------------- Peekaboo

# Peekaboo 4.9.12 as it answered on the owner's Mac on 2026-12-22, with made-up titles. A close that works answers only
# after 4 seconds, because Peekaboo watches that the window stays away, and no look can start until it has answered.
WINDOWS_PEEKABOO = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys, time
    args = sys.argv[1:]
    folder = os.environ["FAKE_PEEKABOO_FOLDER"]
    with open(folder + "/calls.log", "a") as fh:
        fh.write(json.dumps(args) + "\\n")
    if "--help" in args:
        print("--json --no-remote")
        sys.exit(0)
    with open(folder + "/mac.json") as fh:
        mac = json.load(fh)
    def answer(data=None, **error):
        print(json.dumps({"success": not error, "data": data, **({"error": error} if error else {})}))
        sys.stdout.flush()
        sys.exit(1 if error else 0)
    if args[:2] == ["app", "list"]:
        answer({"apps": mac["apps"], "count": len(mac["apps"])})
    if args[:2] == ["window", "list"]:
        pid = args[args.index("--pid") + 1]
        if pid not in mac["windows"]:
            answer(code="APP_NOT_FOUND", message=f"Application 'PID:{pid}' not found")
        answer({"windows": mac["windows"][pid]})
    if args[:2] == ["window", "close"]:
        wanted = int(args[args.index("--window-id") + 1])
        if mac.get("stays"):
            answer(code="INTERACTION_FAILED", mutation_dispatched=True, retry_safe=False, message="The close window "
                   "request was accepted, but the exact window remained in its prior state")
        for pid, rows in list(mac["windows"].items()):
            if any(w["window_id"] == wanted for w in rows):
                rows[:] = [w for w in rows if w["window_id"] != wanted]
                if pid in mac.get("quits", []):
                    del mac["windows"][pid]
        with open(folder + "/mac.new", "w") as fh:
            json.dump(mac, fh)
        with open(folder + "/closing.pid", "w") as fh:
            fh.write(str(os.getpid()))
        os.replace(folder + "/mac.new", folder + "/mac.json")
        time.sleep(mac.get("takes", 4))
        answer({"action": "close", "success": True})
    if args[:2] in (["window", "minimize"], ["app", "hide"]):
        for pid, rows in mac["windows"].items():
            for w in rows:
                gone = w["window_id"] == int(args[3]) if args[0] == "window" else pid == args[args.index("--pid") + 1]
                if gone and not mac.get("stays"):
                    w["is_on_screen"] = False
        if mac.get("stays"):
            answer(code="INTERACTION_FAILED", mutation_dispatched=True, retry_safe=False, message="It stayed")
        with open(folder + "/mac.new", "w") as fh:
            json.dump(mac, fh)
        os.replace(folder + "/mac.new", folder + "/mac.json")
        time.sleep(mac.get("takes", 4))
        answer({"success": True})
''')


def row(number, index, shown=True, key=None, front=None, subrole="AXStandardWindow", title="A window"):
    out = {"window_id": number, "window_index": index, "window_title": title, "is_on_screen": shown, "layer": 0}
    out.update({k: v for k, v in (("is_key", key), ("is_frontmost", front), ("subrole", subrole)) if v is not None})
    return out


class WindowStandIn(Close):
    """The real backend against the stand-in above. It holds no tests, so others can build on it."""
    SETTINGS = 67767

    def setUp(self):
        super().setUp()
        self.folder = Path(self.tmp) / "fake"
        self.folder.mkdir()
        os.environ["FAKE_PEEKABOO_FOLDER"] = str(self.folder)
        self.addCleanup(lambda: os.environ.pop("FAKE_PEEKABOO_FOLDER", None))
        bin_ = Path(self.tmp) / "peekaboo"
        bin_.write_text(WINDOWS_PEEKABOO)
        bin_.chmod(0o755)
        self.settings.update({"peekaboo_bin": str(bin_), "auto_look": False})
        self.engine.backend = FrontPeekaboo(self.settings, Path(self.tmp) / "shots")
        self.engine.backend.front = "Notes"
        self.engine.tools = tv.ScreenTools(self.hub, self.engine.backend)
        self.mac(apps={"Notes": 11, "System Settings": self.SETTINGS},
                 windows={11: [row(1, 0, key=True)], self.SETTINGS: [row(7741, 7, key=True, front=False)]})

    def mac(self, apps, windows, **more):
        (self.folder / "mac.json").write_text(json.dumps({
            "apps": [{"name": name, "pid": pid} for name, pid in apps.items()],
            "windows": {str(pid): rows for pid, rows in windows.items()}, **more}))

    def argv(self):
        return [json.loads(line) for line in (self.folder / "calls.log").read_text().splitlines()]


class WindowPeekabooTests(WindowStandIn):
    def close(self, app):
        self.run_with(call("close_window", app=app), say("ok"))
        return self.last_tool_results()[0]

    def test_it_closes_that_one_window_by_its_number_and_opens_nothing(self):
        self.assertEqual(self.close("System Settings"), "Done. Call see to check the result.")
        calls = self.argv()
        self.assertEqual(calls[:2], [["app", "list", "--json", "--no-remote"],
                                     ["window", "list", "--pid", "67767", "--json", "--no-remote"]])
        # Lurch looks whether the window is gone while the close still runs, and either may write its line first.
        self.assertEqual([a for a in calls if a[1] != "list"],
                         [["window", "close", "--window-id", "7741", "--json", "--no-remote"]])
        self.assertEqual(self.cards("confirm"), [])

    def test_it_goes_on_as_soon_as_the_window_is_gone(self):
        self.mac(apps={"System Settings": self.SETTINGS}, windows={self.SETTINGS: [row(7741, 7, key=True)]}, takes=60)
        began = time.time()
        self.close("System Settings")
        self.assertLess(time.time() - began, 30)                                      # not the 60 seconds of that call
        with self.assertRaises(ProcessLookupError):                                   # and no look has to wait for that call
            os.kill(int((self.folder / "closing.pid").read_text()), 0)

    def test_a_window_that_was_not_on_the_screen_is_left_to_peekaboo_to_check(self):
        # it can't be seen to go, so a list without it proves nothing
        self.mac(apps={"Mail": 14}, windows={14: [row(9, 0, shown=False)]})
        began = time.time()
        self.assertEqual(self.close("Mail"), "Done. Call see to check the result.")
        self.assertGreater(time.time() - began, 4.0)

    def test_an_app_that_quits_with_its_last_window_counts_as_closed(self):
        self.mac(apps={"System Settings": self.SETTINGS}, windows={self.SETTINGS: [row(7741, 7, key=True)]},
                 quits=[str(self.SETTINGS)])
        self.assertEqual(self.close("System Settings"), "Done. Call see to check the result.")

    def test_a_window_that_stays_open_is_said_to_be_open(self):
        self.mac(apps={"TextEdit": 12}, windows={12: [row(5, 0, key=True)]}, stays=True)
        self.assertEqual(self.close("TextEdit"), "The front TextEdit window didn't close. It may be asking whether to "
                                                 "save, so look at it before you try again.")
        self.assertEqual(self.run_lines()[-1]["tool_errors"], 1)

    def test_a_plain_close_that_may_have_worked_is_not_sent_a_second_time_by_the_model(self):
        self.settings.update({"quick_commands": True})
        self.mac(apps={"TextEdit": 12}, windows={12: [row(5, 0, key=True), row(6, 1, key=False)]}, stays=True)
        self.engine.start("close the TextEdit window")
        self.wait_done()
        self.assertEqual(self.model.requests, [])
        self.assertEqual(self.cards("error")[0]["text"], "The front TextEdit window didn't close. It may be asking "
                                                         "whether to save, so look at it before you try again.")
        self.assertEqual([a[1] for a in self.argv()].count("close"), 1)

    def windows_of(self, *rows):
        self.mac(apps={"App": 9}, windows={9: list(rows)})
        return [w["id"] for w in self.engine.backend.windows(9)]

    def test_the_front_window_comes_first_and_leftovers_do_not_count(self):
        hidden = dict(shown=False, subrole=None)                                      # rows as this Mac listed them:
        self.assertEqual(self.windows_of(row(7862, 0, **hidden), row(7859, 2, key=True, front=False), row(7856, 5, **hidden),
                                         row(7853, 8, key=False, front=False)), [7859, 7853])                 # Brave Browser
        self.assertEqual(self.windows_of(row(4150, 11), row(945, 12), row(4764, 13), row(80, 15, **hidden)),
                         [4150, 945, 4764])                                           # Finder, which names no key window
        self.assertEqual(self.windows_of(row(2741, 9, **hidden)), [])                 # Chrome with every window closed
        self.assertEqual(self.windows_of(row(4362, 0, shown=False, subrole="AXDialog")), [])        # a panel that isn't shown
        self.assertEqual(self.windows_of(row(3, 1, key=False), row(4, 2, key=True)), [4, 3])        # the key window wins
        self.assertEqual(self.windows_of(row(3, 1, shown=False), row(4, 2)), [4, 3])                # a minimized one comes last
        self.assertEqual(self.windows_of(row(5, 3, subrole=None)), [5])               # on screen, with no word from accessibility
        bubble = {**row(6, 0, subrole=None), "layer": 3}                              # a panel floating above every window
        self.assertEqual(self.windows_of(bubble, row(7, 4, key=True)), [7])
        self.assertEqual(self.windows_of(bubble), [])

    def test_marks_nobody_sees_in_a_name_do_not_get_in_the_way(self):
        self.mac(apps={"\u200eWhatsApp": 21}, windows={21: [row(8, 0, key=True)]})    # that is how macOS spells it
        self.assertEqual(self.engine.backend.open_apps(), {"WhatsApp": 21})
        self.assertEqual(self.close("WhatsApp"), "Done. Call see to check the result.")

    def test_an_answer_it_cannot_read_is_an_error_and_closes_nothing(self):
        (self.folder / "mac.json").write_text(json.dumps({"apps": None, "windows": {}}))
        (Path(self.tmp) / "peekaboo").write_text("#!/bin/sh\necho 'hello'\n")
        self.assertEqual(self.close("Notes"), "Peekaboo's answer couldn't be read, so nothing was done.")


if __name__ == "__main__":
    import unittest
    unittest.main()
