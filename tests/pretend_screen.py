"""A pretend screen with a Brave window on it, for testing whole tasks on the sample pages in tests/pages.

It is Lurch's own Peekaboo backend with stand-ins for Peekaboo and macOS, so the screen tools, the safety check, the
aiming of each mouse click and the reading of each look are the real ones. Nothing on the screen is touched.
The browser is tests/pretend_browser.mjs, which needs jsdom: give the folder that has node_modules/jsdom.

An owner can be at work in a second window, a chat, that takes the keyboard from the browser: see `owner_goes_to_chat`.
Each key press, click and turn of the wheel lands in the window that has the keyboard or lies under the pointer at
that moment, as on a real Mac. `landed` holds Lurch's own, and `theirs` the owner's.
"""
import json
import subprocess
import threading
import time
from pathlib import Path

import lurch as tv

HERE = Path(__file__).resolve().parent
BRAVE, OTHER, CHAT = 4242, 4343, 4444
BUNDLE = "/Applications/Brave Browser.app"
NAMES = {BRAVE: "Brave Browser", CHAT: "Team Chat"}
PAGE_WINDOW, CHAT_WINDOW = 1, 2
CHAT_FRAME = (240, 180, 900, 640)           # it covers the middle of the browser, with the boxes of the sample pages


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


class PretendClipboard:
    """The pretend browser's clipboard, as Lurch reads the one of macOS."""

    def __init__(self, browser):
        self.browser = browser

    def count(self):
        return self.browser("clipboard")["number"]

    def read(self):
        text = self.browser("clipboard")["text"]
        return [[("public.utf8-plain-text", text.encode())]] if text else []

    def write(self, held):
        self.browser("clipboard", text=held[0][0][1].decode() if held else "")
        return self.count()


class PretendInput:
    """Stands in for OwnInput: Lurch's own keys, clicks and wheel, which land on the pretend screen. It never makes a
    real event. `lost` is an input that macOS never counted."""

    def __init__(self, mac):
        self.mac, self.sent, self.lost, self.may = mac, [], False, True

    def _arrive(self, argv, tail=None):
        """These go to whatever window is in front, as real ones do: nothing brings another one there first."""
        self.sent.append(argv + (tail or []))
        if not self.lost:
            self.mac.arrive(argv, tail)

    def allowed(self):
        return self.may

    def _go(self, *argv):
        self._arrive(list(argv))

    def press(self, keys, count=1):
        self._go("press", keys, "--count", str(count))

    def write(self, text):
        self._arrive(["type", "--input-strategy", "synthOnly"], [text])

    def click(self, point):
        self._go("click", "--at", f"{point[0]},{point[1]}")

    def move(self, point):
        self._go("move", "--at", f"{point[0]},{point[1]}")

    def scroll(self, direction, turns, point=None):
        self._go("scroll", "--direction", direction, "--amount", str(turns))


class PretendMac(tv.PeekabooBackend):
    name = "pretend"
    pretend = True
    settle = 0.05
    QUICK_WAIT = 0.0
    FRONT_POLL = 0.01
    PAGE_LONGEST = 0.5
    LAUNCH_WAIT = 0.5
    INPUT_TAKES = 0.0                           # seconds Peekaboo needs for 1 input, half of them before it goes out
    PASTE_WAIT = 0.0
    TAB_AFTER = 0.0                             # seconds until an opened address has a tab of its own

    def __init__(self, settings, workdir, packages):
        self.browser = Browser(packages)
        super().__init__(settings, workdir)
        self.board = PretendClipboard(self.browser)
        self.own = PretendInput(self)           # as in the app; None leaves every input to Peekaboo, as `own_input` off does
        self.sent: list[list[str]] = []
        self.pressed: list[int] = []            # the tabs that were shown with an accessibility press, by place
        self.press_takes = True                 # false: a browser whose tabs don't answer a press
        self.notified: list[str] = []
        self.new_task()

    def new_task(self):
        """Only the browser is on the screen, and nobody has touched anything yet."""
        self.mouse = None
        self.coming: tuple | None = None        # (when, address): a new tab that the browser hasn't made yet
        self.order = [PAGE_WINDOW]              # the windows, the front one first
        self.landed: list[tuple] = []           # Lurch's inputs: the kind, the window it reached, and what it was
        self.theirs: list[tuple] = []           # the owner's key presses: the window and the letter
        self.last: dict[str, float] = {}        # when each kind of input last came, whoever it came from
        self.plan: list[tuple] = []             # (when, letter): what the owner types, soonest first

    # -- the owner
    def owner_goes_to_chat(self, sentences, letter=0.12, rest=6.0):
        """The owner clicks into the chat, over the browser, and types there, with a rest after each sentence."""
        self.order = [CHAT_WINDOW, PAGE_WINDOW]
        when = self.last["buttons"] = time.time()
        plan = []
        for sentence in sentences:
            for each in sentence:
                when += letter
                plan.append((when, each))
            when += rest
        self.plan = plan

    def catch_up(self):
        """What the owner has typed by now lands in the window that is in front, and a tab that is due comes up."""
        if self.coming and self.coming[0] <= time.time():
            address, self.coming = self.coming[1], None
            self.browser("open", url=address)
        while self.plan and self.plan[0][0] <= time.time():
            when, letter = self.plan.pop(0)
            self.last["keys"] = max(when, self.last.get("keys", 0.0))
            self.theirs.append((self.order[0], letter))
            if self.order[0] == PAGE_WINDOW:
                self.browser("press" if letter == "\n" else "type",
                             **({"chord": "return"} if letter == "\n" else {"text": letter, "keys": True}))

    def to_front(self, window):
        self.catch_up()
        self.order.sort(key=lambda w: w != window)

    def frame_of(self, window):
        return tuple(self.browser("frame")) if window == PAGE_WINDOW else CHAT_FRAME

    def under(self, point):
        """The window that a click at this point lands in."""
        return next((w for w in self.order if tv.in_view([*point, 2, 2], self.frame_of(w))), None)

    def desk(self):
        self.catch_up()
        return [{"id": w, "pid": CHAT if w == CHAT_WINDOW else BRAVE, "app": NAMES[CHAT if w == CHAT_WINDOW else BRAVE],
                 "title": "Team Chat" if w == CHAT_WINDOW else self.browser("title"), "frame": self.frame_of(w)}
                for w in self.order]

    def ago(self, events, states=(1,)):
        self.catch_up()
        kind = next(k for k, numbers in tv.Hands.EVENTS.items() if numbers == events)
        return time.time() - self.last.get(kind, 0.0)

    def strips(self, pid):
        """The browser's tab strip, as macOS lists it."""
        if pid != BRAVE:
            return []
        self.catch_up()
        return [{"window": PAGE_WINDOW, "frame": self.frame_of(PAGE_WINDOW), "tabs": self.browser("tabs")}]

    def press_tab(self, pid, number, place, title):
        tabs = self.browser("tabs") if pid == BRAVE and number == PAGE_WINDOW else []
        if not (self.press_takes and 0 <= place < len(tabs) and tv.same_tab(tabs[place]["title"], title)):
            return False
        self.pressed.append(place)
        self.browser("chooseTab", i=place)
        return True

    def field(self, pid):
        found = self.browser("field") if pid == BRAVE else None
        return found and {**found, "secret": False, "window": self.frame_of(PAGE_WINDOW), "takes": True}

    def on_top(self, point):
        if self.under(point) == CHAT_WINDOW:
            return CHAT
        return {"brave": BRAVE, "other": OTHER}.get(self.browser("onTop", x=point[0], y=point[1]))

    def install(self):
        """Put the pretend screen's answers in place of the questions Lurch asks macOS. Call `remove` afterwards."""
        answers = {
            "names_at": lambda pid, point: [{"id": f"at{n}", "value": "", **row} for n, row in
                                            enumerate(self.browser("names", x=point[0], y=point[1]))],
            "front_document": lambda pid: None,
            "screens": lambda: [{"frame": [0, 0, 1496, 967], "main": True, "builtin": True}],
            "screen_windows": self.desk,
            "window_tabs": self.strips, "press_tab": self.press_tab,
            "on_top": self.on_top,
            "at_point": lambda pid, point: [(role, tuple(frame)) for role, frame in
                                            self.browser("at", x=point[0], y=point[1])] + [("AXWindow", self.frame_of(PAGE_WINDOW))],
            "front_frame": lambda pid: self.frame_of(CHAT_WINDOW if pid == CHAT else PAGE_WINDOW),
            "ask_app_role": lambda pid: True,
            "built_on_chromium": lambda bundle: bundle == BUNDLE,
            "bundle_of": lambda pid: BUNDLE if pid == BRAVE else f"/Applications/{NAMES.get(pid)}.app",
            "seconds_since": self.ago, "secure_input": lambda: None, "keyboard_owner": lambda: None,
            "focused_field": self.field, "insert_text": lambda pid, frame, text: True,      # Chromium says yes and does nothing
            "press_at": lambda pid, points, frame, window, known: "no",
            "keyboard_sign": lambda pid: repr(self.field(pid)), "press_menu": lambda pid, path: False,
            "unseen_processes": lambda: {}, "press_shortcut": lambda pid, keys: False,
            "leave_menu": lambda pid, path: (True, None, "", []),
        }
        self._macos = {name: getattr(tv, name) for name in answers}
        for name, answer in answers.items():
            setattr(tv, name, answer)

    def remove(self):
        for name, asked in self._macos.items():
            setattr(tv, name, asked)

    # -- what macOS would be asked
    def front_app(self):
        self.catch_up()
        pid = CHAT if self.order[0] == CHAT_WINDOW else BRAVE
        self._process = (pid, BUNDLE if pid == BRAVE else f"/Applications/{NAMES[pid]}.app")
        return NAMES[pid]

    def pointer(self):
        return self.mouse

    def default_browser(self):
        return "Brave Browser"

    def installed_apps(self):
        return ["Brave Browser"]

    def open_apps(self):
        return {"Brave Browser": BRAVE, "Notes": OTHER, **({NAMES[CHAT]: CHAT} if CHAT_WINDOW in self.order else {})}

    def notify(self, text):
        self.notified.append(text)

    def step_aside(self):
        pass

    def activate(self, name):
        self.to_front(CHAT_WINDOW if name == NAMES[CHAT] else PAGE_WINDOW)

    def windows(self, app):
        if app == OTHER:
            return [{"id": 3, "app": app, "title": "", "shown": True}]
        return [{"id": w["id"], "app": app, "title": w["title"], "shown": True} for w in self.desk() if w["pid"] == app]

    def _start_behind(self, name):              # it would start a real app
        pass

    def _open_address(self, browser, address):
        self.to_front(PAGE_WINDOW)
        if self.TAB_AFTER:
            self.coming = (time.time() + self.TAB_AFTER, address)
        else:
            self.browser("open", url=address)

    # -- Peekaboo
    def _takes(self, command, flag):
        return True

    def _switched_off(self):
        return None

    def _run(self, argv, timeout=40.0, tail=None, until=None):
        self.sent.append(list(argv))
        return self.arrive(argv, tail)

    def arrive(self, argv, tail=None):
        """What a command to Peekaboo, or an input of Lurch's own, does on this screen."""
        self.catch_up()
        command, rest = argv[0], argv[1:]
        options = {rest[i]: rest[i + 1] for i in range(len(rest) - 1) if rest[i].startswith("--")}
        aim = int(options.get("--window-id", 0))
        data = {}
        if command in ("type", "press") and aim in self.order:
            self.to_front(aim)                  # `--foreground --window-id` brings it to the front first
        slow = self.INPUT_TAKES / 2 if command in ("type", "press", "click", "move", "scroll") or "focus" in rest else 0
        time.sleep(slow)
        self.catch_up()
        reached = self.order[0]
        if command == "see":
            data = self._chat() if (aim or reached) == CHAT_WINDOW else self._page()
        elif command in ("click", "move"):
            if "--at" not in options:          # pressing through macOS, which a page in Brave refuses
                raise tv.ToolError("The screen tool failed: No pressable accessibility element was found")
            x, y = self.mouse = tuple(float(n) for n in options["--at"].split(","))
            if command == "click":
                hit = self.under((x, y))
                self.landed.append(("click", hit, [x, y]))
                if hit:
                    self.to_front(hit)
                if hit == PAGE_WINDOW:
                    self.browser("click", x=x, y=y)
            self.last["buttons" if command == "click" else "moves"] = time.time()
        elif command == "window" and rest[0] == "move":
            self.browser("moveWindow", x=float(options["--x"]))
        elif command == "window" and rest[0] in ("focus", "restore"):
            if aim not in self.order:
                raise tv.ToolError("The screen tool failed: window not found")
            self.to_front(aim)
        elif command == "set-value":           # writing a field whole goes wrong in a page that watches its field
            raise tv.ToolError("The screen tool failed: the element's value can't be set")
        elif command == "type":
            self.landed += [("key", reached, letter) for letter in tail[-1]]
            keys, answer = options.get("--input-strategy") == "synthOnly", "ok"
            if reached == PAGE_WINDOW:
                answer = self.browser("type", text=tail[-1], keys=keys)
            self.last["keys"] = time.time()
            if answer != "ok":
                raise tv.Unconfirmed("The screen tool failed: Type outcome is indeterminate: input may have been "
                                     "delivered; do not retry blindly.")
        elif command == "press":
            chord, count = rest[0].replace("forward_delete", "forwarddelete"), int(options.get("--count", 1))
            self.landed += [("key", reached, chord)] * count
            if reached == PAGE_WINDOW:
                self.browser("press", chord=chord, count=count)
            self.last["keys"] = time.time()
        elif command == "scroll":
            hit = self.under(self.mouse) if self.mouse else reached
            self.landed.append(("wheel", hit, options["--direction"]))
            self.last["moves"] = time.time()
            if hit == PAGE_WINDOW:
                self.browser("scroll", direction=options["--direction"], amount=int(options.get("--amount", 5)))
        elif command == "menu":
            self.landed.append(("menu", reached, options.get("--path") or options.get("--item")))
        elif command == "window" and rest[0] == "list":
            data = {"windows": [{"window_id": w["id"], "window_title": w["title"], "subrole": "AXStandardWindow",
                                 "is_on_screen": True} for w in self.desk() if str(w["pid"]) == options.get("--pid")]}
        elif command == "app" and rest[0] == "list":
            data = {"apps": [{"name": name, "pid": pid} for name, pid in self.open_apps().items()]}
        elif command == "app" and rest[0] == "launch":
            found = next((pid for name, pid in self.open_apps().items() if tv.same_app(name, rest[1])), None)
            if found not in NAMES:
                raise tv.ToolError(f"The screen tool failed: Application '{rest[1]}' not found")
            self.to_front(CHAT_WINDOW if found == CHAT else PAGE_WINDOW)
        time.sleep(slow)
        self.catch_up()
        return json.dumps({"success": True, "data": data})

    def _page(self):
        look = self.browser("snapshot")
        x, y, wide, high = look["window"]
        data = {"ui_elements": look["elements"], "snapshot_id": "pretend", "application_name": "Brave Browser",
                "window_title": look["title"],
                "coordinate_context": {"window": {"window_id": PAGE_WINDOW}, "logical_bounds": [[x, y], [wide, high]]}}
        if look["focused"]:
            data["focused_element"] = look["focused"]
        return data

    def _chat(self):
        x, y, wide, high = CHAT_FRAME
        return {"ui_elements": [
                    {"id": "c1", "role": "AXTextArea", "roleDescription": "text entry area", "label": "Message the team",
                     "value": "".join(letter for window, letter in self.theirs if window == CHAT_WINDOW), "isActionable": True,
                     "frame": [[x + 20, y + high - 80], [wide - 140, 60]]},
                    {"id": "c2", "role": "AXButton", "roleDescription": "button", "label": "Send", "value": "",
                     "isActionable": True, "frame": [[x + wide - 100, y + high - 80], [80, 60]]}],
                "snapshot_id": "pretend", "application_name": NAMES[CHAT], "window_title": "Team Chat",
                "coordinate_context": {"window": {"window_id": CHAT_WINDOW}, "logical_bounds": [[x, y], [wide, high]]}}
