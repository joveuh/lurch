#!/usr/bin/env python3
"""Times a spoken command from the end of speech to each stage, on this Mac, in practice mode.

    python3 tools/speed_test.py --packages <node_modules holding jsdom> --passes 3 --out /tmp/speed.jsonl

Each command is made into a recording with macOS's `say` and played at real speed into the real bubble page,
so it goes through the same sentence cutting, speech to text (Handy) and command path as a microphone. The
server is a practice one with scratch folders of its own: nothing on the real screen is looked at or touched.
Only `claude` and Handy are given the real home folder, for the sign-in and the speech model. A command that
needs no quick answer costs a run of the Claude plan, plus the short call that names the task.

Stages, in seconds after the last loud sound of the recording:
  cut     the page decides the sentence is over          output  Claude's first whole step
  words   the words are back from speech to text         action  the first step lands on the practice screen
  pill    the pill stops reading "Listening"             done    the task is over
A practice step takes no time. On the real screen, add what the screen tool takes (tool_seconds in runs.jsonl).

--from-log adds the spoken commands from your own runs.jsonl between --since and --until. They are timed and not
judged. Their words are printed only by number, so a saved result never holds names from them unless --keep-words
is given.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
APP_PORT = 51236                        # the owner's own server: never used here
STAGES = ("cut", "words", "pill", "output", "action", "done")


def did(calls, *tools):
    """The arguments of every practice step of these kinds, as 1 lowercase string each."""
    return [json.dumps(args).lower() for tool, args in calls if tool in tools]


def anywhere(calls, pattern, *tools):
    return any(re.search(pattern, args) for args in did(calls, *tools))


TASKS = [
    {"name": "open notes", "say": "Open Notes.",
     "ok": lambda calls, answer, line: anywhere(calls, "notes", "open_app")},
    {"name": "scroll down", "say": "Scroll down.",
     "ok": lambda calls, answer, line: anywhere(calls, "down", "scroll")},
    {"name": "on screen", "say": "What's on my screen?",
     "ok": lambda calls, answer, line: line["looks"] >= 1 and bool(re.search("new note|note", answer, re.I))},
    {"name": "address bar", "say": "Open Safari, click the address bar and type example.com.",
     "ok": lambda calls, answer, line: anywhere(calls, r"example\.com", "type_text", "open_address")
     and anywhere(calls, "safari", "open_app", "open_address")},
    {"name": "long one",
     "say": "So okay, open Amazon dot C A and search for a memory foam contour pillow that is more than 4.5 in ratings. "
            "And let's see if we can find something that is cheaper than $40, and it should be wave contour style.",
     "ok": lambda calls, answer, line: anywhere(calls, r"amazon\.ca.*pillow", "open_address")
     or (anywhere(calls, r"amazon\.ca", "open_address") and anywhere(calls, "pillow", "type_text"))},
]


def log_tasks(path, since, until):
    rows = [json.loads(line) for line in Path(path).expanduser().read_text().splitlines() if line.strip()]
    said = [row["command"] for row in rows if row.get("via") == "mic" and since <= row["time"] <= until]
    return [{"name": f"log {n}", "say": re.sub(r"(?i)amazon\.ca\b", "Amazon dot C A", text), "ok": None, "private": True}
            for n, text in enumerate(said, 1)]


def serve(lurch, record, port):
    """Run that lurch.py as a practice server, noting when each practice step and each task started."""
    spec = importlib.util.spec_from_file_location("lurch", lurch)
    app = importlib.util.module_from_spec(spec)
    sys.modules["lurch"] = app
    spec.loader.exec_module(app)

    def note(**row):
        with open(record, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": time.time(), **row}) + "\n")

    act, run_init, start = app.DryRunBackend.act, app.Run.__init__, app.DryRunBackend.__init__

    def acting(self, tool, args):
        note(tool=tool, args={k: v for k, v in args.items() if isinstance(v, (str, int, float, bool))})
        return act(self, tool, args)

    def made(self, *a, **k):
        run_init(self, *a, **k)
        note(run=self.id, started=self.started)

    def screen(self):
        start(self)
        self.open["Google Chrome"] = 1                  # so there is a Chrome to quit

    app.DryRunBackend.act, app.Run.__init__, app.DryRunBackend.__init__ = acting, made, screen
    return app.main(["serve", "--dry-run", "--port", str(port)])


def wrapper(path, program):
    path.write_text(f'#!/bin/sh\nexport HOME="{Path.home()}"\nexec "{program}" "$@"\n')
    path.chmod(0o755)
    return str(path)


def recording(text, path, voice):
    command = ["say", "-o", str(path), "--data-format=LEI16@48000"]
    subprocess.run(command + (["-v", voice] if voice else []) + ["--", text], check=True, timeout=60)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def one(args, label, program, task, model, effort, scratch):
    folder, home = scratch / "lurch", scratch / "home"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    home.mkdir(exist_ok=True)
    record = scratch / "record.jsonl"
    record.unlink(missing_ok=True)
    handy = wrapper(scratch / "handy", args.handy)
    settings = {"source": "claude", "claude_auth": "plan", "claude_model": model, "claude_effort": effort,
                "claude_bin": wrapper(scratch / "claude", args.claude), "handy_bin": handy,
                "transcribe_cmd": [handy, "--transcribe-file", "{wav}", "--json"],
                "auto_mode": True, "memory_minutes": 0, "notify": False, "speak": "off"}
    (folder / "settings.json").write_text(json.dumps(settings))
    # what the app hands its server when it is opened from the Finder: none of a Claude session's own variables
    env = {k: os.environ[k] for k in ("PATH", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR") if k in os.environ}
    env.update(HOME=str(home), LURCH_HOME=str(folder))
    server = subprocess.Popen([sys.executable, __file__, "--serve", program, str(record), str(args.port)],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}"
    try:
        for _ in range(100):
            try:
                OPENER.open(base + "/voice/health", timeout=2).read()
                break
            except OSError:
                time.sleep(0.1)
        driver = subprocess.run(["node", str(ROOT / "tools" / "speed_page.mjs"), base, str(args.packages),
                                 str(task["wav"]), str(args.lead), str(args.timeout)],
                                capture_output=True, text=True, timeout=args.timeout + 90)
        if driver.returncode != 0:
            raise RuntimeError(driver.stderr[-800:])
        seen = json.loads(driver.stdout.strip().splitlines()[-1])
        line = {}
        for _ in range(100):                            # the run's line is written as the run ends
            line = next((r for r in rows(folder / "runs.jsonl") if r["run"] == seen["run"]), {})
            if line or not seen["run"]:
                break
            time.sleep(0.05)
    finally:
        server.send_signal(signal.SIGTERM)
        try:
            server.wait(10)
        except subprocess.TimeoutExpired:
            server.kill()
    notes = rows(record)
    spoken = seen["spoken"]
    started = next((n["started"] for n in notes if n.get("run") == seen["run"]), None)
    stages = line.get("stages") or {}
    after = lambda key: round(started + stages[key] - spoken, 3) if started and key in stages else None
    steps = [n for n in notes if "tool" in n]
    calls = [(n["tool"], n["args"]) for n in steps]
    check = task["ok"]
    # a task that ends by asking the owner something is stopped here, and its steps are judged like any other's
    ended = bool(line) and (line["outcome"] == "done" or (line["outcome"] == "stopped" and seen["asked"]))
    good = None if check is None else bool(ended and check(calls, seen["answer"], line))
    row = {"label": label, "task": task["name"], "model": model, "effort": effort, "ok": good,
           "cut": seen["cut"], "words": seen["words"], "pill": seen["pill"], "output": after("first_output"),
           "action": round(steps[0]["at"] - spoken, 3) if steps else None, "done": after("total"),
           "cuts": seen["cuts"], "turns": line.get("turns"), "tokens_out": line.get("tokens_out"),
           "outcome": line.get("outcome", "no run"), "asked": seen["asked"], "gos": seen["gos"],
           "load": round(os.getloadavg()[0], 1)}
    if args.keep_words or not task.get("private"):
        row.update(heard=seen["heard"], answer=seen["answer"], steps=calls)
    return row


def shown(value):
    return "  -  " if value is None else f"{value:5.2f}"


def middle(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def summary(results):
    print("\nMiddle of the passes, seconds after the end of speech")
    print(f"{'command':<14}{'label':<9}{'model':<14}" + "".join(f"{s:>7}" for s in STAGES) + "  turns  right")
    keys = list(dict.fromkeys((r["task"], r["model"], r["effort"], r["label"]) for r in results))
    for key in keys:
        mine = [r for r in results if (r["task"], r["model"], r["effort"], r["label"]) == key]
        judged = [r for r in mine if r["ok"] is not None]
        right = f"{sum(r['ok'] for r in judged)}/{len(judged)}" if judged else "not judged"
        turns = middle([r["turns"] for r in mine])
        print(f"{key[0]:<14}{key[3]:<9}{key[1] + ' ' + key[2]:<14}" + "".join(f"  {shown(middle([r[s] for r in mine]))}" for s in STAGES)
              + f"  {'-' if turns is None else f'{turns:g}':>5}  {right}")
    print(f"\n{'label':<9}{'model':<14}{'right':>8}{'first action':>14}{'done':>8}")
    for label, model, effort in dict.fromkeys((r["label"], r["model"], r["effort"]) for r in results):
        mine = [r for r in results if (r["label"], r["model"], r["effort"]) == (label, model, effort)]
        judged = [r for r in mine if r["ok"] is not None]
        print(f"{label:<9}{model + ' ' + effort:<14}{sum(r['ok'] for r in judged):>4}/{len(judged):<3}"
              f"{shown(middle([r['action'] for r in mine])):>14}{shown(middle([r['done'] for r in mine])):>8}")


def main():
    if sys.argv[1:2] == ["--serve"]:
        return serve(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--packages", type=Path, default=ROOT / "node_modules", help="a node_modules folder with jsdom")
    parser.add_argument("--label", default="now", help="a name for this pass in the output")
    parser.add_argument("--models", default="opus:low", help="model:effort, comma separated")
    parser.add_argument("--task", action="append", help="only this command, by name (repeatable)")
    parser.add_argument("--passes", type=int, default=1)
    parser.add_argument("--from-log", nargs="?", const="~/.lurch/runs.jsonl", help="add the spoken commands of a runs.jsonl")
    parser.add_argument("--since", default="2026-12-22 23:06:58")
    parser.add_argument("--until", default="2026-12-23 00:34:22")
    parser.add_argument("--keep-words", action="store_true", help="save what was heard and answered for log commands")
    parser.add_argument("--voice", default="", help="a `say` voice; empty is the Mac's own")
    parser.add_argument("--port", type=int, default=36647)
    parser.add_argument("--lead", type=float, default=1.5, help="seconds of listening before the words start")
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--claude", default=shutil.which("claude") or "claude")
    parser.add_argument("--handy", default=shutil.which("handy") or "/Applications/Handy.app/Contents/MacOS/handy")
    parser.add_argument("--server", default=str(ROOT / "lurch.py"), help="the lurch.py to time, with its web folder")
    parser.add_argument("--against", action="append", default=[], metavar="LABEL=LURCH.PY",
                        help="another lurch.py, run turn about with --server, for a fair comparison (repeatable)")
    parser.add_argument("--out", help="also add each result to this file, 1 JSON line each")
    args = parser.parse_args()
    if args.port == APP_PORT:
        parser.error(f"port {APP_PORT} is the app's own")
    tasks = TASKS + (log_tasks(args.from_log, args.since, args.until) if args.from_log else [])
    if args.task:
        tasks = [t for t in tasks if t["name"] in args.task]
    if not tasks:
        parser.error("no command of that name")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", args.port)) == 0:
            parser.error(f"something is already listening on port {args.port}: give another with --port")
    results = []
    scratch = Path(tempfile.mkdtemp(prefix="lurch-speed-"))
    try:
        for n, task in enumerate(tasks):
            task["wav"] = scratch / f"said-{n}.wav"
            recording(task["say"], task["wav"], args.voice)
        programs = [(args.label, args.server)] + [tuple(other.partition("=")[::2]) for other in args.against]
        for number in range(args.passes):
            for task in tasks:
                for pair in args.models.split(","):
                    for label, program in (programs if number % 2 == 0 else programs[::-1]):
                        model, _, effort = pair.partition(":")
                        row = one(args, label, program, task, model, effort or "low", scratch)
                        results.append(row)
                        print(f"pass {number + 1}  {row['task']:<13} {label:<8} {model} {row['effort']:<6} "
                              + " ".join(f"{s} {shown(row[s])}" for s in STAGES)
                              + f"  turns {row['turns']}  load {row['load']}  "
                              + {True: "right", False: "WRONG", None: "not judged"}[row["ok"]], flush=True)
                        if args.out:
                            with open(args.out, "a", encoding="utf-8") as fh:
                                fh.write(json.dumps(row) + "\n")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    summary(results)
    return 0 if all(r["ok"] is not False for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
