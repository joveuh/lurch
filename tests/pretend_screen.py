"""A pretend screen with a Brave window on it, for testing whole tasks on the sample pages in tests/pages.

It is Lurch's own Peekaboo backend with stand-ins for Peekaboo and macOS, so the screen tools, the safety check, the
aiming of each mouse click and the reading of each look are the real ones. Nothing on the screen is touched.
The browser is tests/pretend_browser.mjs, which needs jsdom: give the folder that has node_modules/jsdom.
"""
import json
import subprocess
import threading
from pathlib import Path

import lurch as tv

HERE = Path(__file__).resolve().parent
BRAVE, OTHER = 4242, 4343
BUNDLE = "/Applications/Brave Browser.app"


class Browser:
    """The pretend browser, 1 command and 1 answer at a time."""

    def __init__(self, packages):
        self.proc = subprocess.Popen(["node", str(HERE / "pretend_browser.mjs"), str(HERE / "pages"), str(packages)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.lock = threading.Lock()
        self.n = 0

    def __call__(self, cmd: str, **args):
        with self.lock:
            self.n += 1
            self.proc.stdin.write(json.dumps({"id": self.n, "cmd": cmd, **args}) + "\n")
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("the pretend browser is gone")
        answer = json.loads(line)
        if "error" in answer:
            raise RuntimeError(answer["error"])
        return answer["result"]

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()


class PretendMac(tv.PeekabooBackend):
    name = "pretend"
    pretend = True
    settle = 0.05
    QUICK_WAIT = 0.0
    FRONT_POLL = 0.01
    PAGE_LONGEST = 0.5
    LAUNCH_WAIT = 0.5

    def __init__(self, settings, workdir, packages):
        self.browser = Browser(packages)
        super().__init__(settings, workdir)
        self.sent: list[list[str]] = []
        self.notified: list[str] = []
        self.mouse = None

    def install(self):
        """Put the pretend screen's answers in place of the questions Lurch asks macOS. Call `remove` afterwards."""
        self._macos = (tv.on_top, tv.at_point, tv.front_frame, tv.ask_app_role, tv.built_on_chromium, tv.screens,
                       tv.screen_windows, tv.front_document)
        tv.front_document = lambda pid: None
        tv.screens = lambda: [{"frame": [0, 0, 1496, 967], "main": True, "builtin": True}]
        tv.screen_windows = lambda: []
        tv.on_top = lambda point: {"brave": BRAVE, "other": OTHER}.get(self.browser("onTop", x=point[0], y=point[1]))
        tv.at_point = lambda pid, point: [(role, tuple(frame)) for role, frame in
                                          self.browser("at", x=point[0], y=point[1])] + [("AXWindow", tuple(self.browser("frame")))]
        tv.front_frame = lambda pid: tuple(self.browser("frame"))
        tv.ask_app_role = lambda pid: True
        tv.built_on_chromium = lambda bundle: bundle == BUNDLE

    def remove(self):
        (tv.on_top, tv.at_point, tv.front_frame, tv.ask_app_role, tv.built_on_chromium, tv.screens,
         tv.screen_windows, tv.front_document) = self._macos

    # -- what macOS would be asked
    def front_app(self):
        self._process = (BRAVE, BUNDLE)
        return "Brave Browser"

    def pointer(self):
        return self.mouse

    def default_browser(self):
        return "Brave Browser"

    def installed_apps(self):
        return ["Brave Browser"]

    def open_apps(self):
        return {"Brave Browser": BRAVE, "Notes": OTHER}

    def notify(self, text):
        self.notified.append(text)

    def step_aside(self):
        pass

    def activate(self, name):
        pass

    def windows(self, app):
        return [{"id": 1, "app": app, "title": "", "shown": True}]

    def _open_address(self, browser, address):
        self.browser("open", url=address)

    # -- Peekaboo
    def _takes(self, command, flag):
        return True

    def _switched_off(self):
        return None

    def _run(self, argv, timeout=40.0, tail=None, until=None):
        self.sent.append(list(argv))
        command, rest = argv[0], argv[1:]
        options = {rest[i]: rest[i + 1] for i in range(len(rest) - 1) if rest[i].startswith("--")}
        data = {}
        if command == "see":
            look = self.browser("snapshot")
            x, y, wide, high = look["window"]
            data = {"ui_elements": look["elements"], "snapshot_id": "pretend", "application_name": "Brave Browser",
                    "window_title": look["title"], "coordinate_context": {"logical_bounds": [[x, y], [wide, high]]}}
            if look["focused"]:
                data["focused_element"] = look["focused"]
        elif command in ("click", "move"):
            if "--at" not in options:          # pressing through macOS, which a page in Brave refuses
                raise tv.ToolError("The screen tool failed: No pressable accessibility element was found")
            x, y = (float(n) for n in options["--at"].split(","))
            if command == "click":
                self.browser("click", x=x, y=y)
            self.mouse = None
        elif command == "window" and rest[0] == "move":
            self.browser("moveWindow", x=float(options["--x"]))
        elif command == "type":
            keys = options.get("--input-strategy") == "synthOnly"
            if self.browser("type", text=tail[-1], keys=keys) != "ok":
                raise tv.Unconfirmed("The screen tool failed: Type outcome is indeterminate: input may have been "
                                     "delivered; do not retry blindly.")
        elif command == "press":
            chord = rest[0].replace("forward_delete", "forwarddelete")
            self.browser("press", chord=chord, count=int(options.get("--count", 1)))
        elif command == "scroll":
            self.browser("scroll", direction=options["--direction"], amount=int(options.get("--amount", 5)))
        elif command == "window" and rest[0] == "list":
            data = {"windows": [{"window_id": 1, "window_title": self.browser("title"), "subrole": "AXStandardWindow",
                                 "is_on_screen": True}]}
        elif command == "app" and rest[0] == "list":
            data = {"apps": [{"name": name, "pid": pid} for name, pid in self.open_apps().items()]}
        elif command == "app" and rest[0] == "launch" and rest[1] != "Brave Browser":
            raise tv.ToolError(f"The screen tool failed: Application '{rest[1]}' not found")
        return json.dumps({"success": True, "data": data})
