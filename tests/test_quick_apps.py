"""Tests for minimizing and hiding apps, and for the plain commands that need an app's name worked out.

On 2026-12-22 the owner's "minimize clawed code window" took about 9 seconds: it went to the model, which opened
the Claude app only to press its yellow button.

Run everything with:  python3 -m unittest discover -s tests
"""
import os
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from test_close_window import Close, WindowStandIn, row  # noqa: E402
from test_lurch import call, say  # noqa: E402

RUNNING = ["Claude", "Code", "Google Chrome", "Brave Browser", "Notes", "Finder", "\u200eWhatsApp", "Microsoft Teams"]
INSTALLED = ["Google Chrome", "Visual Studio Code", "Safari", "Clock", "Photos", "Photo Booth", "zoom.us",
             "Microsoft Word", "Android Studio"]


class Names(Close):
    def found(self, said):
        return tv.find_app(said, RUNNING, INSTALLED)

    def test_the_whole_name_or_some_of_its_words(self):
        for said, app in (("chrome", "Google Chrome"), ("google chrome", "Google Chrome"), ("brave", "Brave Browser"),
                          ("zoom", "zoom.us"), ("word", "Microsoft Word"), ("teams", "Microsoft Teams"),
                          ("photos", "Photos"), ("whatsapp", "\u200eWhatsApp"), ("what's app", "\u200eWhatsApp"),
                          ("claude code", "Claude"), ("code", "Code"),
                          ("photo", "Photos"), ("photo booth", "Photo Booth")):      # the camera starts with that one
            self.assertEqual(self.found(said), app, said)

    def test_none_and_several_are_both_no_answer(self):
        for said in ("photoshop", "studio", ""):
            self.assertIsNone(self.found(said), said)

    def test_the_desktop_is_the_macs_own(self):
        for said, app in (("desktop", None), ("docker", "Docker Desktop"), ("docker desktop", "Docker Desktop")):
            self.assertEqual(tv.find_app(said, ["Docker Desktop"], ["Docker Desktop"]), app, said)

    def test_a_name_that_was_heard_wrong(self):
        for said, app in (("clawed", "Claude"), ("cloud", "Claude"), ("clawed code", "Claude"), ("crome", "Google Chrome"),
                          ("nodes", None), ("braive", "Brave Browser"), ("saffari", None), ("cold", None)):
            self.assertEqual(self.found(said), app, said)
        # by sound it takes only an app that is open
        self.assertIsNone(self.found("safarie"))
        self.assertEqual(tv.find_app("clawed", ["Claude", "Cloud"]), None)

    def test_what_the_words_become(self):
        def step(tool, app, find="open"):
            plan = {"steps": [(tool, {"name" if tool == "open_app" else "app": app})]}
            return {"find": find, **plan} if find else plan

        for said, plan in (
                ("minimize the Claude window", step("minimize_window", "claude")),
                ("Hey lurch, minimize clawed code window.", step("minimize_window", "clawed code")),
                ("minimise Notes", step("minimize_window", "notes")),
                ("hide Notes", step("hide_app", "notes")),
                ("hide the Google Chrome app", step("hide_app", "google chrome")),
                ("show me Brave", step("open_app", "brave")),
                ("show me the Claude window", step("open_app", "claude")),
                ("focus on Notes", step("open_app", "notes")),
                ("go back to Claude", step("open_app", "claude")),
                ("switch to Claude", step("open_app", "Claude", None)),
                ("open Chrome", step("open_app", "Chrome", None)),
                ("minimize settings", {"own": "settings", "steps": [("minimize_window", {"app": "System Settings"})]}),
                ("hide system settings", {"steps": [("hide_app", {"app": "System Settings"})]})):
            self.assertEqual(tv.parse_quick(said), plan, said)
        for said, keys in (("minimize this window", "cmd,m"), ("Minimize it.", "cmd,m"), ("hide this", "cmd,h"),
                           ("go to the top", "cmd,up")):
            self.assertEqual(tv.parse_quick(said), {"steps": [("hotkey", {"keys": keys})]}, said)
        self.assertEqual(tv.parse_quick("go back"), {"steps": [("hotkey", {"keys": "cmd,["})]})
        for said in ("hide that one", "minimize all my windows and open Notes", "show me the latest email",
                     "go to the next tab"):
            self.assertIsNone(tv.parse_quick(said), said)


class Commands(Close):
    def setUp(self):
        super().setUp()
        self.settings.update({"quick_commands": True})

    def did(self, said):
        """The steps a command ran with no model."""
        del self.backend.calls[:]
        asked = len(self.model.requests)
        self.engine.start(said)
        self.wait_done()
        self.assertEqual(len(self.model.requests), asked, said)
        return [(tool, args.get("app") or args.get("name")) for tool, args in self.backend.calls]

    def test_the_owners_commands_need_no_model(self):
        for said, step in (("minimize the Claude window", ("minimize_window", "Claude")),
                           ("Hey lurch, minimize clawed code window.", ("minimize_window", "Claude")),
                           ("hide Notes", ("hide_app", "Notes")),
                           ("hide clawed", ("hide_app", "Claude")),
                           ("show me Brave", ("open_app", "Brave Browser")),
                           ("switch to clawed", ("open_app", "Claude")),
                           ("open cloud", ("open_app", "Claude")),
                           ("open Chrome", ("open_app", "Google Chrome")),
                           ("open Safari", ("open_app", "Safari"))):
            self.assertEqual(self.did(said), [step], said)
        self.assertEqual(self.cards("confirm"), [])

    def test_an_app_that_is_not_open_or_a_close_heard_wrong_goes_to_the_model(self):
        for said in ("minimize the Photoshop window", "show me Chrome", "hide Chrome", "close the clawed window",
                     "go to Amazon"):
            del self.backend.calls[:]
            self.model.script = [say("No.")]
            asked = len(self.model.requests)
            self.engine.start(said)
            self.wait_done()
            self.assertEqual((len(self.model.requests), self.backend.calls), (asked + 1, []), said)

    def test_the_apps_where_every_step_asks_still_ask(self):
        self.backend.open["Terminal"] = 1
        for said in ("minimize Terminal", "hide terminal"):
            self.engine.start(said)
            card = self.confirm()
            self.assertEqual(self.backend.calls, [])
            self.hub.answer(card["id"], "cancel")
            self.wait_done()
        for tool in ("minimize_window", "hide_app"):
            for app in tv.DEFAULT_ASK_APPS:
                want = tv.decide("close_window", {"app": app}, settings=self.settings, front_app="Notes",
                                 element_label=None)[0]
                self.assertEqual(tv.decide(tool, {"app": app}, settings=self.settings, front_app="Notes",
                                           element_label=None)[0], want, (tool, app))
            self.settings.update({"auto_mode": False})
            self.assertEqual(tv.decide(tool, {"app": "Notes"}, settings=self.settings, front_app="Notes",
                                       element_label=None), ("ask", "auto mode is off"))
            self.settings.update({"auto_mode": True})

    def test_a_blocked_app_is_left_alone(self):
        self.settings.update({"blocked_apps": ["Claude"]})
        self.model.script = [say("That one is off limits.")]
        self.engine.start("hide clawed")
        self.wait_done()
        self.assertEqual(self.backend.calls, [])

    def test_a_model_has_the_same_2_tools(self):
        self.run_with(call("minimize_window", app="Claude"), call("hide_app", app="brave browser"), say("ok"))
        self.assertEqual([(tool, args["app"]) for tool, args in self.backend.calls],
                         [("minimize_window", "Claude"), ("hide_app", "Brave Browser")])
        self.assertEqual({t["name"] for t in tv.TOOLS} & {"minimize_window", "hide_app"},
                         {"minimize_window", "hide_app"})

    def test_write_a_message_says_what_to_do_and_not_what_to_type(self):
        for text in ("write a message to Sam", "Write a short, polite reply to Lena.", "write back that I agree",
                     "write to Sam", "write the email for me"):
            self.assertIsNone(tv.parse_quick(text), text)
            self.assertEqual((tv.typed_text(text), tv.shown_command(text)), ("", text))
        for text in ("write hello", "type a message to Sam", "write the quick brown fox"):
            self.assertEqual(tv.parse_quick(text)["steps"][0][0], "type_text", text)
            self.assertIn("characters)", tv.shown_command(text))


class Peekaboo(WindowStandIn):
    """The real backend against the stand-in of the tests for closing a window."""

    def setUp(self):
        super().setUp()
        self.settings.update({"quick_commands": True})
        self.mac(apps={"Notes": 11, "Claude": 12}, windows={11: [row(1, 0, key=True)],
                                                            12: [row(5, 0), row(6, 1, shown=False)]})

    def timed(self, said):
        began = time.time()
        self.engine.start(said)
        self.wait_done()
        self.assertLess(time.time() - began, 3.0)        # Peekaboo's own answer takes 4 seconds, and isn't waited for
        return [a[:-2] for a in self.argv() if a[:2] in (["window", "minimize"], ["app", "hide"])]

    def test_minimizing_takes_the_window_in_front_by_its_number(self):
        self.assertEqual(self.timed("minimize clawed"), [["window", "minimize", "--window-id", "5"]])
        self.assertEqual(self.cards(), [])

    def test_hiding_goes_by_the_apps_process(self):
        self.assertEqual(self.timed("hide Claude"), [["app", "hide", "--pid", "12"]])
        self.assertEqual(self.cards(), [])

    def test_a_window_that_stays_is_reported(self):
        self.mac(apps={"Claude": 12}, windows={12: [row(5, 0)]}, stays=True)
        self.engine.start("minimize Claude")
        self.wait_done()
        self.assertIn("didn't minimize", self.cards("error")[0]["text"])

    def test_installed_apps_are_names_in_the_app_folders(self):
        apps = Path(self.tmp) / "Applications"
        (apps / "Utilities" / "Console.app").mkdir(parents=True)
        (apps / "Google Chrome.app").mkdir()
        (apps / "notes.txt").write_text("")
        with mock.patch.object(tv.PeekabooBackend, "APP_FOLDERS",
                               (str(apps), str(apps / "Utilities"), str(apps / "none"))):
            self.assertEqual(sorted(self.engine.backend.installed_apps()), ["Console", "Google Chrome"])
