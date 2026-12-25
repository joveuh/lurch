#!/usr/bin/env python3
"""Times 3 fixed commands through a real model: Claude on this Mac's plan sign-in, or a model on this Mac.

    python3 tools/claude_bench.py --label "after" --model opus --out /tmp/times.jsonl
    python3 tools/claude_bench.py --model omlx:<id>

It starts a practice server (nothing on the real screen is looked at or touched) with scratch folders of
its own, so the owner's settings, records and running app are left alone. Only the `claude` program itself
is given the real home folder, because its sign-in lives there. With a Claude model, each pass costs 3 short runs of the plan
(and, as in real use, a short extra call that names each task that looked at the screen).
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from bench_model import model_settings  # noqa: E402

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
APP_PORT = 51236                        # the owner's own server: never used here


def steps(log):
    return [(row["tool"], row["target"]) for row in log if row["outcome"].startswith("done")]


TASKS = [
    {"name": "no look", "say": "What is 12 times 12?",
     "ok": lambda line, answer, log: "144" in answer},
    {"name": "1 look", "say": "Which buttons can you see on my screen?",
     "ok": lambda line, answer, log: line["looks"] >= 1 and "new note" in answer.lower()},
    {"name": "3 steps", "say": "Open Safari, click the address bar and type example.com.",
     "ok": lambda line, answer, log: steps(log) in [        # the shortcut does what a click there does
         [("open_app", "Safari"), there, ("type_text", "11 characters in Safari")]
         for there in (("click", "Address and search bar in Safari"), ("hotkey", "cmd+l in Safari"))]},
]


def call(port, path, token="", body=None, timeout=30):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                     headers={"X-Lurch-Token": token, "Content-Type": "application/json"})
    with OPENER.open(request, timeout=timeout) as answer:
        return json.loads(answer.read())


def rows(path, skip=0):
    return [json.loads(line) for line in path.read_text().splitlines()[skip:]] if path.exists() else []


def one_pass(args):
    scratch = Path(tempfile.mkdtemp(prefix="lurch-bench-"))
    home, folder = scratch / "home", scratch / "lurch"
    home.mkdir()
    folder.mkdir()
    claude = scratch / "claude"
    claude.write_text(f'#!/bin/sh\nexport HOME="{Path.home()}"\nexec "{args.claude}" "$@"\n')
    claude.chmod(0o755)
    settings = {**model_settings(args.model), "memory_minutes": 0, "notify": False, "speak": "off"}
    if args.effort:
        settings["claude_effort"] = args.effort
    (folder / "settings.json").write_text(json.dumps(settings))
    # what the app hands its server when it is opened from the Finder: none of a Claude session's own variables
    env = {k: os.environ[k] for k in ("PATH", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR") if k in os.environ}
    # first on PATH, because a `claude_bin` written into settings.json by hand is held back as a safety setting
    env.update(HOME=str(home), LURCH_HOME=str(folder), PATH=f"{scratch}{os.pathsep}{env.get('PATH', '')}")
    server = subprocess.Popen([sys.executable, args.server, "serve", "--dry-run", "--port", str(args.port)],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out = []
    try:
        for _ in range(100):
            try:
                call(args.port, "/voice/health", timeout=2)
                break
            except OSError:
                time.sleep(0.1)
        token = (folder / "token").read_text().strip()
        for task in TASKS:
            if args.task and task["name"] not in args.task:
                continue
            before = len(rows(folder / "actions.log"))
            done = len(rows(folder / "runs.jsonl"))
            call(args.port, "/voice/listening", token, {"on": True})
            time.sleep(args.speaking)                       # the owner says the command
            call(args.port, "/voice/command", token, {"text": task["say"], "via": "mic"})
            end = time.time() + args.timeout
            while len(rows(folder / "runs.jsonl")) == done:
                if time.time() > end:
                    call(args.port, "/voice/stop", token, {})
                    end = time.time() + 30
                time.sleep(0.05)
            line = rows(folder / "runs.jsonl")[-1]
            cards = call(args.port, "/voice/state", token)["cards"]
            answer = next((c.get("more") or c["text"] for c in cards if c["kind"] in ("answer", "error")), "")
            for card in cards:
                call(args.port, f"/voice/cards/{card['id']}/dismiss", token, {})
            good = line["outcome"] == "done" and bool(task["ok"](line, answer, rows(folder / "actions.log", before)))
            stages = line.get("stages") or {}
            row = {"label": args.label, "task": task["name"], "model": args.model, "effort": args.effort or "default",
                   "ok": good, "seconds": stages.get("total", line["seconds"]), "process": stages.get("process"),
                   "ready": stages.get("ready"), "first_output": stages.get("first_output"),
                   "model_seconds": line["model_seconds"], "tools": line.get("tool_seconds"), "turns": line["turns"],
                   "load": round(os.getloadavg()[0], 1), "answer": answer[:300],
                   "did": steps(rows(folder / "actions.log", before))}
            out.append(row)
            print("{label:<26} {task:<8} {effort:<8} {seconds:>6.2f} s  process {process}  ready {ready}  "
                  "first output {first_output}  model {model_seconds:.2f}  turns {turns}  load {load}  {mark}".format(
                      mark="passed" if good else "FAILED: " + answer[:120], **row), flush=True)
            if args.out:
                with open(args.out, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row) + "\n")
            time.sleep(args.rest)
    finally:
        server.send_signal(signal.SIGTERM)
        try:
            server.wait(10)
        except subprocess.TimeoutExpired:
            server.kill()
        shutil.rmtree(scratch, ignore_errors=True)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", default="now", help="a name for this pass in the output")
    parser.add_argument("--model", default="opus", help="opus, sonnet, haiku, omlx:<id> or ollama:<id>")
    parser.add_argument("--effort", default="", help="low, medium, high, xhigh or max; empty is the app's default")
    parser.add_argument("--task", action="append", choices=[t["name"] for t in TASKS], help="only this one (repeatable)")
    parser.add_argument("--passes", type=int, default=1)
    parser.add_argument("--port", type=int, default=36640)
    parser.add_argument("--speaking", type=float, default=3.0, help="seconds from listening to the words arriving")
    parser.add_argument("--rest", type=float, default=3.0, help="seconds between two commands")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--claude", default=shutil.which("claude") or "claude")
    parser.add_argument("--server", default=str(ROOT / "lurch.py"), help="the lurch.py to time")
    parser.add_argument("--out", help="also add each result to this file, 1 JSON line each")
    args = parser.parse_args()
    if args.port == APP_PORT:
        parser.error(f"port {APP_PORT} is the app's own")
    results = [row for _ in range(args.passes) for row in one_pass(args)]
    return 0 if results and all(row["ok"] for row in results) else 1


if __name__ == "__main__":
    sys.exit(main())
