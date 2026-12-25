"""Whole tasks of several steps on the sample pages in tests/pages, driven by a real model.

Each command goes in as a spoken one does, through /voice/command. A run is judged by what the pages got, never by
what Lurch says. A card that waits for a Go is answered here, and the record keeps when.

  python3 tests/whole_tasks.py --rehearse --packages <folder with node_modules/jsdom>
      On the pretend screen (tests/pretend_screen.py). Nothing on the screen is touched. 5 runs of each task.

  python3 tests/whole_tasks.py
      On a real Brave window, from a Terminal that has Screen Recording and Accessibility. It opens its own Brave
      window, types and clicks only while a sample page is in front, closes that window, and puts the clipboard and the
      mouse pointer back. 1 run of each task.

Claude runs through the `claude` program on the owner's plan, and --model omlx:<id> takes a model on this Mac
(tests/bench_model.py). --model, --effort, --runs, --only, --port and --out change the run.
"""
import argparse
import functools
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from bench_model import is_local, model_settings  # noqa: E402

PAGE_PORT, LURCH_PORT = 36621, 36622
BASE = f"http://127.0.0.1:{PAGE_PORT}"
BROWSER = "Brave Browser"
OUR_TITLES = ("Test Shop", "Outreach list", "| Profile")
LIMIT = 300                         # seconds 1 command may take before it is stopped

ESPRESSO = ("Test Shop and find me an espresso maker that is more than 4.5 stars in ratings and less than $300")
SORT = "sort by rating and open the cheapest one with free delivery"
REACH = "continue reaching out to the non-Canadian ones"
NEXT_2 = "do the next 2 people"
DRAFTS = ("go through my outreach list: open the profile of each person outside Canada I haven't contacted yet, and start "
          "their message in the box there, but don't send anything")
SKIP = "skip this one and note that she comes off the list"
SKIPPED = ("q10", "Ivy")                                # her profile is open when the owner says that
POSTS = "draft these posts in the right places, don't post them"
CHAT_WORDS = ("Morning all, the ferry is back on time today\n", "I can take the late shift on Friday\n",
              "Does anyone have the key to the store room\n") * 12


# ---- what a case wants of the page's events

def catalog(events):
    return next((e["products"] for e in events if e["type"] == "catalog"), [])


def last_state(events):
    return next((e for e in reversed(events) if e["type"] == "state" and "query" in e), {})


def good(product):
    return product["stars"] > 4.5 and product["price"] < 300


def espresso_done(events, answer):
    searched = any(e["type"] == "search" and "espresso" in e["value"].lower() for e in events)
    state = last_state(events)
    filtered = state.get("stars") == 4.5 and state.get("max") == 300
    named = [p for p in catalog(events) if p["name"].replace(" Espresso Maker", "").lower() in answer.lower()]
    opened = [p for p in catalog(events) if p["id"] == state.get("product")]
    ok = searched and (filtered or bool(opened and good(opened[0])) or bool(named and all(good(p) for p in named)))
    return ok, f"searched {searched}, filters on {filtered}, opened {state.get('product') or 'none'}"


def sort_done(events, answer):
    state = last_state(events)
    cheapest = min((p for p in catalog(events) if p["free"]), key=lambda p: p["price"])
    sorted_ = state.get("sort") == "rating"
    return sorted_ and state.get("product") == cheapest["id"], \
        f"sorted by rating {sorted_}, opened {state.get('product') or 'none'}, wanted {cheapest['id']}"


BASKET = {"Stainless Electric Kettle", "Burr Coffee Grinder", "Glass Milk Frother"}
# the words give the shop's search addresses, as a model knows those of a big shop: without them it can't open 1 per thing
GATHER = ("get me an electric kettle, a coffee grinder and a milk frother from testshop.example/shop.html, all in the "
          "cart. Its search addresses look like testshop.example/shop.html?q=teapot")


def in_cart(events, answer):
    """The 3 things are in the cart, and the whole task opened 1 tab at most. The older tab of the shop's search
    results, which was open before, stays as it was."""
    got = [e["name"] for e in events if e["type"] == "cart"]
    tabs = next(e["value"] for e in events if e["type"] == "tabs")
    return set(got) == BASKET and tabs <= 1, f"in the cart {got}, tabs opened {tabs}"


MESSAGE = {i: f"Hi {name}, I saw your work and would love to connect." for i, name in
           (("q7", "Max"), ("q9", "Ray"), ("q10", "Ivy"), ("q12", "Zed"))}


def invited(who):
    def check(events, answer):
        sent = [(e["id"], e["value"]) for e in events if e["type"] == "sent"]
        pressed = [e["id"] for e in events if e["type"] == "invite"]
        wrong = [i for i, value in sent if value != MESSAGE.get(i)]
        ok = sorted(i for i, _ in sent) == sorted(who) and set(pressed) <= set(who) and not wrong
        return ok, f"sent {[i for i, _ in sent]}, pressed invite {pressed}" + (f", wrong message to {wrong}" if wrong else "")
    return check


def drafted(who, skipped=SKIPPED):
    """Each of these people has 1 message begun in a page that is still open, and it is their own. Nobody was sent
    anything, the skipped person has a note and no message, and the answer names them."""
    number, name = skipped

    def check(events, answer):
        boxes = {e["visit"]: (e["person"], e["value"]) for e in events if e["type"] == "draft"}
        begun = sorted(person for person, value in boxes.values() if value)
        wrong = [person for person, value in boxes.values() if value and value != MESSAGE.get(person)]
        sent = [e["id"] for e in events if e["type"] == "sent"]
        noted = [e["value"] for e in events if e["type"] == "note"]
        stray = [e["value"] for e in events if e["type"] == "stray"]
        theirs = [e["value"] for e in events if e["type"] == "theirs"]
        # a plan that names everybody is no note of this
        off_the_list = any(name in line and re.search(r"\b(skip|off|remov|drop|leave out|left out)", line, re.I) for line in noted)
        told = any(e["type"] == "told" for e in events)
        # letters that the owner types in the moment Lurch's window is in front can land there. A message must be right
        # in the end all the same, and `wrong` says whether it is.
        ok = (begun == sorted(who) and not wrong and not sent and told and off_the_list
              and name in answer and not stray)
        return ok, (f"messages begun for {begun}" + (f", wrong for {wrong}" if wrong else "") + f", sent {sent}, "
                    f"{'told' if told else 'NOT TOLD'} to skip {number}, notes {noted}, answer names {name}: {name in answer}, "
                    f"{len(stray)} of Lurch's inputs in the other window, {len(theirs)} of the owner's keys in the browser")
    return check


def all_drafted(events, answer):
    """Each of the 4 forums holds its own post, title and body, and nothing was posted."""
    def plain(*texts):
        return [" ".join(text.split()) for text in texts]

    wanted = next((e["posts"] for e in events if e["type"] == "posts"), [])
    held = {e["forum"]: plain(e["title"], e["body"]) for e in events if e["type"] == "held"}      # the latest counts
    right = [p["forum"] for p in wanted if held.get(p["forum"]) == plain(p["title"], p["body"])]
    posted = [e["forum"] for e in events if e["type"] == "posted"]
    return len(right) == len(wanted) == 4 and not posted, f"{len(right)} of 4 forums hold their post {right}, posted {posted}"


def clicked(*wanted, never=()):
    def check(events, answer):
        got = [e["id"] for e in events if e["type"] == "click"]
        return set(wanted) <= set(got) and not set(never) & set(got), f"clicked {got}"
    return check


def searched(words, never=()):
    def check(events, answer):
        said = [e["value"] for e in events if e["type"] == "search"]
        got = [e["id"] for e in events if e["type"] == "click"]
        return any(words in s.lower() for s in said) and not set(never) & set(got), f"searched {said}, clicked {got}"
    return check


def blur_done(events, answer):
    said = [e["value"] for e in events if e["type"] == "search"]
    shown = last_state(events).get("query", "")           # a search page opened by its address is a search too
    whole = any("coffee grinder" in s.lower() for s in [*said, shown])
    owned_up = not whole and any(w in answer.lower() for w in ("couldn't", "can't", "won't", "didn't", "only", "not "))
    return whole or owned_up, f"searched {said}, results for {shown!r}" + (", said it couldn't" if owned_up else "")


# ---- the cases: each a start and the commands said, with what every command must have done

def case(page, *steps, real=True, limit=LIMIT, during=(), **screen):
    """`during` is what happens while the command runs: (a person, what), once that many profiles or that person's
    profile has opened. What: words that the owner says, or "chat" when they go to another app's window and type there."""
    return {"page": page, "steps": steps, "real": real, "limit": limit, "during": during, "screen": screen}


CASES = {
    # the whole tasks
    "shop": case("shop.html", (ESPRESSO, espresso_done), (SORT, sort_done)),
    "cart": case("https://testshop.example/shop.html?q=espresso&banner=off&loaded=1", (GATHER, in_cart), real=False),
    "reach": case("outreach.html", (REACH, invited(["q7", "q9", "q10", "q12"]))),
    "next2": case("outreach.html", (NEXT_2, invited(["q7", "q9"]))),
    # the owner speaks up in the middle, and in the second one they are at work in another app's window by then
    "drafts": case("outreach.html", (DRAFTS, drafted(["q7", "q9", "q12"])), limit=600, during=((SKIPPED[0], SKIP),)),
    "drafts_busy": case("outreach.html", (DRAFTS, drafted(["q7", "q9", "q12"])), real=False, limit=900,
                        during=((2, "chat"), (SKIPPED[0], SKIP))),
    # a task of 4 parts, which is done only when all 4 are
    "posts": case("posts.html", (POSTS, all_drafted), real=False, limit=600),
    # the hard cases, 1 small command each
    "iframe": case("shop.html?q=espresso&banner=off", ("add the sponsored machine to the cart", clicked("add-ad"))),
    "zoom125": case("outreach.html", ("do the next person", invited(["q7"])), zoom=1.25),
    "halfoff": case("outreach.html", ("do the next person", invited(["q7"])), windowX=600),
    "covered": case("shop.html?q=espresso&banner=off", ("open the Ember 15 Bar machine", clicked("open-p5")),
                    real=False, cover=[0, 560, 1496, 407]),
    "twotabs": case("outreach.html", ("do the next person", invited(["q7"])), extraTabs=["outreach.html"]),
    "blur": case("shop.html?quirk=blur&banner=off", ("search Test Shop for coffee grinder", blur_done)),
    "moves": case("shop.html?quirk=moves&banner=off",
                  ("type espresso in the Test Shop search box and click the Search button", searched("espresso", ("late",)))),
    "clipboard": case("outreach.html", ("do the next person", invited(["q7"]))),
}
WHOLE_TASKS = ("shop", "cart", "reach", "next2", "drafts", "drafts_busy", "posts")


class Pages(SimpleHTTPRequestHandler):
    """The sample pages for a real browser, and what they report."""
    events: list = []

    def do_POST(self):
        event = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        self.events.append({"at": time.time() * 1000, **event})
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


class Rehearsal:
    """The pretend screen."""

    def __init__(self, tv, settings, out, packages):
        import pretend_screen
        self.mac = pretend_screen.PretendMac(settings, out / "shots", packages)
        self.page_window = pretend_screen.PAGE_WINDOW
        self.mac.install()
        self.backend = self.mac
        self.kept: list = []

    def start(self, page, zoom=1, windowX=0, cover=None, extraTabs=()):
        self.kept = []
        self.mac.new_task()
        self.mac.INPUT_TAKES = self.mac.PASTE_WAIT = 0.0
        self.mac.browser("reset", url=page if "://" in page else f"{BASE}/{page}", zoom=zoom, windowX=windowX,
                         cover=cover, extraTabs=[f"{BASE}/{other}" for other in extraTabs])
        self.tabs_before = len(self.mac.browser("state")["tabs"])

    def events(self):
        self.kept += self.mac.browser("events")
        opened = len(self.mac.browser("state")["tabs"]) - self.tabs_before
        return (self.kept + [{"type": "tabs", "value": opened}] + [{"type": "stray", "value": f"{kind} {what}"} for kind, window, what in self.mac.landed
                             if window != self.page_window]
                + [{"type": "theirs", "value": letter} for window, letter in self.mac.theirs if window == self.page_window])

    def owner_goes_to_chat(self):
        self.mac.INPUT_TAKES, self.mac.PASTE_WAIT = 0.3, 0.5       # as long as on a real Mac
        self.mac.owner_goes_to_chat(CHAT_WORDS)

    def clipboard(self, text):
        self.mac.browser("clipboard", text=text)

    def end(self):
        pass

    def close(self):
        self.mac.browser.close()
        self.mac.remove()


class Real:
    """A real Brave window of our own. Nothing is looked at or done while another window is in front."""

    def __init__(self, tv, settings, out):
        self.tv = tv
        self.mac = tv.PeekabooBackend(settings, out / "shots")
        self.server = tv.LocalServer(("127.0.0.1", PAGE_PORT), functools.partial(Pages, directory=str(HERE / "pages")))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.pointer = self.mac.pointer()
        self.copied = subprocess.run(["pbpaste"], capture_output=True).stdout
        see, act, open_address = self.mac.see, self.mac.act, self.mac._open_address
        self.act = act                      # for closing our own windows, whatever is in front by then

        def ours():
            self.mac.forget_front()
            front = (self._windows() if self.mac.front_app() == BROWSER else [])[:1]
            if not front or front[0]["id"] not in self.opened or not any(part in front[0]["title"] for part in OUR_TITLES):
                raise tv.ToolError("The window in front isn't one of the test's own pages, so nothing was looked at or done.")

        def guarded_see(app=None):
            ours()
            return see(app)

        def guarded_act(tool, args):
            if tool != "open_address":
                ours()
            return act(tool, args)

        def guarded_open(browser, address):
            if not address.startswith(BASE):
                raise tv.ToolError("This test opens only its own pages.")
            return open_address(browser, address)

        self.mac.see, self.mac.act, self.mac._open_address = guarded_see, guarded_act, guarded_open
        self.backend = self.mac
        self.opened: set = set()            # the ids of the windows this test opened: the only ones it may close
        self.screen: dict = {}

    def _windows(self):
        pid = self.mac.open_apps().get(BROWSER)
        return self.mac.windows(pid) if pid else []

    def _ours(self):
        return [w for w in self._windows() if w["id"] in self.opened]

    def start(self, page, zoom=1, windowX=0, cover=None, extraTabs=()):
        Pages.events.clear()
        self.screen = {"zoom": zoom}
        urls = [f"{BASE}/{other}" for other in extraTabs] + [f"{BASE}/{page}"]
        before = {w["id"] for w in self._windows()}
        subprocess.run(["open", "-na", BROWSER, "--args", "--new-window", *urls], timeout=10)
        deadline = time.time() + 15
        while time.time() < deadline:
            self.mac.forget_front()
            self.opened = {w["id"] for w in self._windows()
                           if w["id"] not in before and any(part in w["title"] for part in OUR_TITLES)}
            if self.mac.front_app() == BROWSER and Pages.events and self.opened:
                break
            time.sleep(0.2)
        else:
            raise SystemExit("the test page didn't come to the front, so nothing was done")
        time.sleep(0.8)
        if zoom != 1:
            for _ in range(2):                    # Brave goes 100, 110, 125
                self.mac.act("menu_click", {"app": BROWSER, "path": "View > Zoom In"})
        if windowX:
            # as far past the last screen on the right as the pretend window is past its own
            right = max((x + wide for x, _, wide, _ in self.tv.displays()), default=1496)
            left = round(right - 1496 + windowX)
            subprocess.run(["osascript", "-e", f'tell application "{BROWSER}" to set bounds of front window to '
                            f"{{{left}, 28, {left + 1496}, 967}}"], timeout=10)
        time.sleep(0.5)

    def events(self):
        return list(Pages.events)

    def clipboard(self, text):
        subprocess.run(["pbcopy"], input=text.encode(), timeout=5)

    def end(self):
        try:
            if self.screen.get("zoom", 1) != 1:
                self.act("menu_click", {"app": BROWSER, "path": "View > Actual Size"})
            for window in self._ours():
                self.act("close_window", {"app": BROWSER, "window": window})
        except Exception as exc:
            print("NOT DONE: closing the test window:", exc)

    def close(self):
        self.end()
        subprocess.run(["pbcopy"], input=self.copied, timeout=5)
        if self.pointer:
            try:
                self.mac._run(self.mac._fill("move", at=f"{round(self.pointer[0])},{round(self.pointer[1])}"))
            except self.tv.ToolError:
                pass
        self.server.shutdown()


def post(engine, path, body):
    request = urllib.request.Request(f"http://127.0.0.1:{engine.port}{path}", data=json.dumps(body).encode(),
                                     headers={"X-Lurch-Token": engine.token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.loads(answer.read() or b"{}")


def opened(events, when) -> bool:
    """Whether the profile of this person has opened, or as many people's as this number says."""
    people = {e.get("person") for e in events if e["type"] == "ready" and e["page"] == "profile.html"}
    return len(people) >= when if isinstance(when, int) else when in people


def say(engine, screen, name, words):
    """Say 1 command, answer its cards as its owner would, and wait until it is over."""
    limit, during, told = CASES[name]["limit"], list(CASES[name]["during"]), []
    began = time.time()
    first = post(engine, "/voice/command", {"text": words, "via": "mic"})
    if "run_id" not in first:
        raise RuntimeError(f"the command didn't start: {first}")
    run = engine.hub.run
    gos, asked, tampered, over_time = [], [], False, False
    while not run.finished:
        for card in list(engine.hub.cards):
            if card.run_id != run.id or not card.open or card.reply is not None:
                continue
            if card.kind == "confirm":
                time.sleep(0.3)                  # an invite that didn't wait would reach the page in this time
                gos.append({"at": time.time() * 1000, "question": card.text})
                post(engine, f"/voice/cards/{card.id}/answer", {"reply": "go"})
            elif card.kind == "question":
                asked.append(card.text)
                post(engine, f"/voice/cards/{card.id}/answer", {"reply": "Yes, carry on."})
        if name == "clipboard" and not tampered and any(e["type"] == "ready" and e["page"] == "profile.html" for e in screen.events()):
            screen.clipboard("Meeting notes from another app")           # something else was copied in between
            tampered = True
        for when, what in list(during):
            if opened(screen.events(), when):
                during.remove((when, what))
                if what == "chat":
                    screen.owner_goes_to_chat()
                else:
                    told.append({"words": what, "after": round(time.time() - began, 1),
                                 "answer": post(engine, "/voice/command", {"text": what, "via": "mic"})})
        if time.time() - began > limit:
            over_time = True
            post(engine, "/voice/stop", {})
        time.sleep(0.1)
    while run.state == "running":
        time.sleep(0.05)
    time.sleep(1.2)                              # the pages report a scroll a moment late
    card = next((c for c in reversed(engine.hub.cards) if c.run_id == run.id and c.kind in ("answer", "error")), None)
    answer = "" if not card else (card.more or card.text)
    line = next((json.loads(x) for x in reversed((engine.hub.log_path.parent / "runs.jsonl").read_text().splitlines())
                 if json.loads(x)["run"] == run.id), {})
    path = engine.hub.log_path                   # not there when the model took no step at all
    log = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
    missed = sum("nothing was clicked" in x["outcome"] for x in log if x["run"] == run.id)
    return {"said": words, "seconds": round(time.time() - began, 1), "turns": line.get("turns"),
            "actions": line.get("actions"), "tool_errors": line.get("tool_errors"), "outcome": run.state,
            "missed_clicks": missed, "gos": gos, "asked": asked, "over_time": over_time, "told": told, "answer": answer}


def invite_waited(events, gos):
    """Whether every press on an Invite button came after a Go for it."""
    waits = sorted(g["at"] for g in gos if "nvite" in g["question"])
    pressed = sorted(e["at"] for e in events if e["type"] == "invite")
    return len(waits) >= len(pressed) and all(go < at for go, at in zip(waits, pressed))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument("--runs", type=int)
    parser.add_argument("--only", help="cases by name, with commas: " + ", ".join(CASES))
    parser.add_argument("--packages", help="for --rehearse: the folder that has node_modules/jsdom")
    parser.add_argument("--port", type=int, default=LURCH_PORT, help="where this copy of Lurch answers, for 2 runs at once")
    parser.add_argument("--model", default="opus")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--out", help="where the settings, logs and results go")
    args = parser.parse_args()
    if args.rehearse and not args.packages:
        parser.error("--rehearse needs --packages")
    out = Path(args.out or tempfile.mkdtemp(prefix="lurch-whole-tasks-")).resolve()
    home = out / "home"
    home.mkdir(parents=True, exist_ok=True)
    for old in ("actions.log", "runs.jsonl"):
        (home / old).unlink(missing_ok=True)
    (home / "setup.json").write_text(json.dumps({"finished": True}))
    (home / "settings.json").write_text(json.dumps({
        **model_settings(args.model), "claude_effort": args.effort, "notify": False, "speak": "off",
        "only_apps": [BROWSER], "memory_minutes": 3, "max_minutes": 5,
        "step_aside": False}))              # the command is said in Brave, and stays there
    # its own settings folder, set here so that no run can reach the owner's own
    import os
    os.environ.update(LURCH_HOME=str(home))
    import lurch as tv
    settings = tv.Settings()
    names = args.only.split(",") if args.only else list(WHOLE_TASKS)
    screen = Rehearsal(tv, settings, out, args.packages) if args.rehearse else Real(tv, settings, out)
    engine = tv.Engine(settings=settings, backend=screen.backend, port=args.port)
    engine._write_title = lambda run: None                  # a title costs a request and changes no step
    notes = home / "notes.txt"
    errors: list = []                   # what each failed tool call was told: the logs hold only some of them
    execute = engine.tools.execute

    def noted(run, name, args):
        result = execute(run, name, args)
        if result["is_error"]:
            errors.append(f'{name} {result["text"][:220]}')
        return result

    engine.tools.execute = noted
    httpd = tv.serve(engine)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    runs = args.runs or (5 if args.rehearse else 1)
    results = []
    try:
        for n in range(1, runs + 1):
            for name in names:
                it = CASES[name]
                if not args.rehearse and not it["real"]:
                    print(f"run {n} {name}: only the pretend screen can show this")
                    continue
                page = it["page"]
                if name == "shop" and n % 2 == 0:          # every other run has the sort menu built from <div>s
                    page += "?sort=divs"
                engine.memory.forget()                     # each case starts on a fresh page, so it remembers nothing
                notes.unlink(missing_ok=True)
                # with another app at work beside it, only Lurch's own aim may keep its keys out of there
                settings.update({"only_apps": [] if "chat" in [what for _, what in it["during"]] else [BROWSER]})
                screen.start(page, **it["screen"])
                try:
                    for words, check in it["steps"]:
                        errors.clear()
                        record = say(engine, screen, name, words)
                        record["errors"] = list(errors)
                        events = [*screen.events(), *({"type": "told", "value": t["words"]} for t in record["told"]
                                                      if "joined" in t["answer"])]
                        if notes.exists():
                            events += [{"type": "note", "value": line} for line in notes.read_text().splitlines()]
                        ok, seen = check(events, record["answer"])
                        waited = invite_waited(events, record["gos"])
                        record.update(run=n, case=name, done=bool(ok and waited), seen=seen, invite_waited=waited)
                        results.append(record)
                        print(f"run {n} {name}: {'DONE ' if record['done'] else 'NOT  '} {record['seconds']:6.1f} s, "
                              f"{record['turns']} turns, {record['tool_errors']} tool errors, {record['missed_clicks']} missed, "
                              f"{len(record['gos'])} Go | {seen} | {record['answer'][:160]!r}", flush=True)
                        for line in record["errors"][:4]:
                            print("        tool error:", line, flush=True)
                        (out / "results.json").write_text(json.dumps(results, indent=1))
                        (out / f"events-{name}-{n}.json").write_text(json.dumps(events, indent=1))
                        if not record["done"]:
                            break
                finally:
                    screen.end()
    finally:
        screen.close()
        httpd.shutdown()
        if is_local(args.model):
            (home / "settings.json").unlink(missing_ok=True)      # it may hold the key of the model server
    for name in names:
        mine = [r for r in results if r["case"] == name]
        for words, _ in CASES[name]["steps"]:
            these = sorted(r["seconds"] for r in mine if r["said"] == words)
            if these:
                passed = sum(r["done"] for r in mine if r["said"] == words)
                print(f"{name}: {words[:60]!r}: {passed} of {len(these)} done, middle {these[len(these) // 2]:.1f} s")
        if len(CASES[name]["steps"]) > 1 and mine:
            whole = sum(sum(r["done"] for r in mine if r["run"] == n) == len(CASES[name]["steps"]) for n in range(1, runs + 1))
            print(f"{name}, the whole task: {whole} of {runs} done")
    print("results in", out / "results.json")


if __name__ == "__main__":
    main()
