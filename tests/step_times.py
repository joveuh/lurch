"""How long each kind of step takes on the pretend screen, with what a call to Peekaboo costs on a real Mac added.

    python3 tests/step_times.py --packages <folder with node_modules/jsdom> [--checkout <another copy>] [--passes 7]

No model and no real screen is involved. The costs come from the owner's Mac on 2026-12-24: a look (0.424 s) and the
question which app is in front (0.0055 s for each of its 2 parts), the list of the open apps (0.13 s) and of an app's
windows (0.25 s) were timed there. What Peekaboo needs for 1 key, click or
turn of the wheel was worked out from the log of real tasks, so it is an estimate. A page shows a change 0.08 s late, and
a new page has its title after 0.6 s, which on a real site can take far longer.
Practice pages can't show how fast a real app reacts, so only 2 versions compared with each other say something.
"""
import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

COSTS = {"see": 0.424, "press": 0.48, "click": 0.30, "move": 0.17, "scroll": 0.17, "type": 0.45, "app": 0.35, "window": 0.25}
LETTER, FRONT, SMALLER, LATE = 0.015, 0.0055, 0.036, 0.08
APPS, WINDOWS, OPEN, TITLED = 0.13, 0.25, 0.12, 0.6     # the list of open apps, of 1 app's windows, `open`, and a page's title

parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
parser.add_argument("--packages", required=True)
parser.add_argument("--checkout", default=str(Path(__file__).resolve().parent.parent))
parser.add_argument("--passes", type=int, default=7)
args = parser.parse_args()
root = Path(args.checkout).resolve()
sys.path[:0] = [str(root / "tests"), str(root)]
import scratch_home  # noqa: E402,F401  (a scratch home before the server is imported)
import lurch as tv  # noqa: E402
import pretend_screen  # noqa: E402

NEW = hasattr(tv, "OwnInput")
PAGE = "http://127.0.0.1:36621/shop.html?banner=off"
LONG = "http://127.0.0.1:36621/outreach.html"


class Mac(pretend_screen.PretendMac):
    settle, QUICK_WAIT, FRONT_POLL = tv.PeekabooBackend.settle, tv.Backend.QUICK_WAIT, tv.Backend.FRONT_POLL
    PAGE_LONGEST = tv.Backend.PAGE_LONGEST
    LAUNCH_WAIT = tv.PeekabooBackend.LAUNCH_WAIT
    acted, sign, due = 0.0, None, None

    def _open_address(self, browser, address):
        time.sleep(OPEN)
        self.to_front(pretend_screen.PAGE_WINDOW)
        self.due = time.time() + TITLED, address

    def catch_up(self):
        super().catch_up()
        if self.due and time.time() >= self.due[0]:
            address, self.due = self.due[1], None
            self.browser("open", url=address)

    def open_apps(self):
        time.sleep(APPS)
        return super().open_apps()

    def windows(self, app):
        time.sleep(WINDOWS)
        self.catch_up()
        return super().windows(app)

    def desk(self):
        self.catch_up()
        return super().desk()

    def _run(self, argv, timeout=40.0, tail=None, until=None):
        time.sleep(COSTS.get(argv[0], 0.1) + (LETTER * len(tail[-1]) if tail else 0))
        out = super()._run(argv, timeout, tail, until)
        if argv[0] == "see":
            time.sleep(0 if NEW else SMALLER)               # it now happens while the look is read
        else:
            self.acted = time.time()
        return out

    def front_app(self):
        time.sleep(FRONT * (1 if NEW else 2))
        return super().front_app()

    def glance(self):
        if time.time() - self.acted > LATE or self.sign is None:
            self.sign = super().glance()
        return self.sign


out = Path(tempfile.mkdtemp(prefix="lurch-step-times-"))
settings = tv.Settings()
wanted = {"source": "claude", "only_apps": [], "step_aside": False, "notify": False, "ask_before": "nothing",
          "steps_in_a_row": True}
settings.update({key: value for key, value in wanted.items() if key in tv.DEFAULTS})     # an older copy has other settings
mac = Mac(settings, out / "shots", args.packages)
mac.install()
if NEW and mac.own:
    class Own(pretend_screen.PretendInput):
        def write(self, text):
            time.sleep(0.03 + 0.008 * len(text))
            super().write(text)
            mac.acted = time.time()

        def _go(self, *argv):
            time.sleep(0.022)
            super()._go(*argv)
            mac.acted = time.time()
    mac.own = Own(mac)
engine = tv.Engine(settings=settings, backend=mac, port=36797)
times: dict[str, list] = {}


def do(run, name, _as=None, /, **given):
    began = time.perf_counter()
    result = engine.tools.execute(run, name, given)
    times.setdefault(_as or name, []).append(time.perf_counter() - began)
    if result["is_error"] or "stopped after" in result["text"]:
        raise SystemExit(f"{name} failed: {result['text'][:300]}")
    return result


def find(run, *words):
    return next(e["id"] for e in run.elements if any(w in e["label"].lower() for w in words)
                and "address" not in e["label"].lower() and tv._INPUT_ROLE_RE.search(e["role"]))


try:
    for _ in range(args.passes):
        mac.new_task()
        mac.browser("reset", url=PAGE, zoom=1, windowX=0, cover=None, extraTabs=[])
        run = tv.Run("search the shop", "mic", "test", settings)
        run.state = "running"
        engine.hub.run = run
        do(run, "see")
        box = find(run, "search")
        label = run.labels[box]
        do(run, "click", on=box, label=label)
        do(run, "type_text", "type_text, 8 letters", text="notebook")
        do(run, "press", "press, 1 key", key="delete")
        do(run, "press", "press, 1 key", key="delete")
        mac.new_task()
        mac.browser("reset", url=LONG, zoom=1, windowX=0, cover=None, extraTabs=[])
        run = tv.Run("scroll", "mic", "test", settings)
        run.state = "running"
        engine.hub.run = run
        do(run, "see")
        do(run, "scroll", direction="down")
        do(run, "scroll", direction="up")
        do(run, "open_address", address="http://127.0.0.1:36621/shop.html?banner=off&q=kettle", app="Brave Browser")
        do(run, "open_app", "open_app, in front already", name="Brave Browser")
        if NEW:
            mac.new_task()
            mac.browser("reset", url=PAGE, zoom=1, windowX=0, cover=None, extraTabs=[])
            run = tv.Run("search the shop", "mic", "test", settings)
            run.state = "running"
            engine.hub.run = run
            do(run, "see", "see")
            box = find(run, "search")
            do(run, "steps", "a row: click, type 8 letters, Return", steps=[
                {"tool": "click", "on": box, "label": run.labels[box]}, {"tool": "type_text", "text": "notebook"},
                {"tool": "press", "key": "return"}])
finally:
    mac.browser.close()
    mac.remove()
for name, took in times.items():
    print(json.dumps({"step": name, "middle": round(statistics.median(took), 2), "least": round(min(took), 2),
                      "most": round(max(took), 2), "times": len(took)}))
