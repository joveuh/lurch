#!/usr/bin/env python3
"""Runs the same sample tasks with 1 or more models on the pretend screen, and writes 1 table that compares them.

    python3 tools/try_models.py --model <oMLX id> --model <oMLX id> --packages <folder> --out <file>.jsonl
    python3 tools/try_models.py --model sonnet --packages <folder> --out <file>.jsonl --resume

--model is "opus", "sonnet", "haiku" or the id of a model that oMLX serves. --packages is the folder that has
node_modules/jsdom, which the whole tasks need (CONTRIBUTING.md says how to install it). --out gets 1 line of JSON
for every task, and a table in Markdown is written beside it. After a run that stopped, --resume goes on.

The tasks are the conversations of tests/talk_bench.py, the checks of tools/memory_check.py, the short tasks of
tools/claude_bench.py and the whole tasks of tests/whole_tasks.py, each in a process of its own with a time limit.
Nothing on the real screen is looked at or touched.

A model on oMLX is run only from a terminal. The command asks before it takes the address and the key that are saved
in Lurch's settings. The key stays in memory and in scratch folders that are deleted, and it is never printed or kept
in the results. Between 2 models, every loaded model is unloaded, so that the memory measured is 1 model's.
"""
import argparse
import datetime
import getpass
import json
import os
import re
import shutil
import signal
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CLAUDE = ("opus", "sonnet", "haiku")
PARTS = {"talk": "Conversations", "memory": "Memory checks", "short": "Short tasks", "whole": "Whole tasks"}
LIMITS = {"talk": 270, "memory": 900, "short": 200, "whole": 960}       # seconds 1 task may take
LOAD_LIMIT = 900
GIVE_UP = 3                 # tasks in a row that ran out of time, after which a model is left
APP_PORT = 51236            # the owner's own server: never used here
COLUMNS = ["Model", "Size on disk", "Most memory used", "Fits 64 GB", *PARTS.values(),
           "Seconds per task (middle / slowest)", "Mistakes seen", "Verdict"]
MISTAKES = {"wrong": "did the wrong thing", "time": "ran out of time", "error": "Lurch stopped with an error",
            "program": "the check program ended in an error"}
# a program that tests Lurch, as `ps` shows it. A shell that only waits for one has its name later in the line.
TEST_RUN = re.compile(
    r"^\S*[Pp]ython[\d.]*(?: -\S+)*? (?:\S*/)?(?:run-tests|talk_bench|claude_bench|memory_check|whole_tasks|try_models)\.py\b"
    r"|^\S*[Pp]ython[\d.]*(?: -\S+)*? -m unittest discover\b"
    r"|^\S*sh(?: -\S+)*? (?:\S*/)?(?:hunt-races|check-fresh-clone|rehearse-github)\.sh\b")


def say(text: str):
    print(text, flush=True)


# ---- what else runs on this Mac

def processes() -> list:
    """Every process as (pid, parent's pid, command line)."""
    out = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,command="], capture_output=True, text=True).stdout
    rows = (line.split(None, 2) for line in out.splitlines())
    return [(int(r[0]), int(r[1]), r[2]) for r in rows if len(r) == 3]


def family(pid: int, table: list) -> list:
    """This process and everything it started."""
    found = [pid]
    for one in found:
        found += [child for child, parent, _ in table if parent == one and child not in found]
    return found


def other_test_runs(table: list, me: int) -> list:
    parents = {pid: parent for pid, parent, _ in table}
    mine, up = set(family(me, table)), me
    while up in parents and parents[up] not in mine:
        up = parents[up]
        mine.add(up)
    return [command for pid, _, command in table if pid not in mine and TEST_RUN.search(command)]


def wait_for_quiet():
    """Timings taken beside a test run would be wrong."""
    told = 0.0
    while runs := other_test_runs(processes(), os.getpid()):
        if time.time() - told > 300:
            say(f"Waiting: another test run of Lurch is going on ({runs[0][:100]}).")
            told = time.time()
        time.sleep(15)


def footprint(pid: int) -> int:
    """The bytes of memory macOS counts to this process, the graphics chip's included. `ps` leaves those out."""
    try:
        import ctypes
        buffer = ctypes.create_string_buffer(256)
        if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(pid, 0, buffer):
            return 0
    except (OSError, AttributeError):
        return 0
    return struct.unpack_from("<Q", buffer, 72)[0]              # ri_phys_footprint of rusage_info_v0


def mac_memory() -> tuple:
    """The Mac's free memory and the swap in use, in GB."""
    def out(*command):
        try:
            return subprocess.run(command, capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            return ""
    free = re.search(r"free percentage: (\d+)%", out("memory_pressure", "-Q"))
    total = out("sysctl", "-n", "hw.memsize").strip()
    swap = re.search(r"used = ([\d.]+)M", out("sysctl", "-n", "vm.swapusage"))
    return (round(int(free[1]) / 100 * int(total) / 2**30, 1) if free and total else None,
            round(float(swap[1]) / 1024, 1) if swap else None)


class Watch:
    """The most memory the model server used while a task ran, and what the Mac had left at that moment."""

    def __init__(self, pid, every: float = 2.0):
        self.pid, self.every, self.peak, self.kept = pid, every, 0, {}
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._watch, daemon=True)

    def sample(self):
        used = sum(map(footprint, family(self.pid, processes())))
        if used > self.peak:
            free, swap = mac_memory()
            self.peak = used
            self.kept = {"memory_gb": round(used / 1e9, 1), "free_gb": free, "swap_gb": swap}

    def _watch(self):
        while not self.done.wait(self.every):
            self.sample()

    def __enter__(self):
        if self.pid:
            self.sample()
            self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        if self.pid:
            self.thread.join()
            self.sample()


# ---- the model server

class Server:
    def __init__(self, url: str, key: str):
        self.url, self.key = url.rstrip("/"), key

    def ask(self, path: str, body=None, timeout: float = 30.0):
        headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {self.key}"} if self.key else {})}
        data = None if body is None else json.dumps(body).encode()
        with OPENER.open(urllib.request.Request(self.url + path, data=data, headers=headers), timeout=timeout) as answer:
            return json.loads(answer.read() or b"{}")

    def models(self) -> list:
        return [m["id"] for m in self.ask("/v1/models").get("data") or []]

    def up(self) -> bool:
        for attempt in range(6):
            try:
                self.models()
                return True
            except (OSError, ValueError):
                time.sleep(10 if attempt < 5 else 0)
        return False

    def pid(self):
        port = urllib.parse.urlsplit(self.url).port or 80
        out = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
        return int(out.split()[0]) if out.split() else None

    def unload_all(self):
        """Ask for every loaded model to be put away. A server that has no such request is left as it is."""
        try:
            loaded = [m["id"] for m in self.ask("/v1/models/status").get("models") or [] if m.get("loaded")]
        except (OSError, ValueError):
            return
        for name in loaded:
            try:
                self.ask(f"/v1/models/{urllib.parse.quote(name)}/unload", {}, timeout=120)
            except (OSError, ValueError):
                say(f"oMLX didn't unload {name}, so the memory measured next counts it too.")

    def load(self, name: str, limit: float) -> str:
        """Load the model and have it say 1 word. Returns what went wrong, or nothing."""
        try:
            try:
                self.ask(f"/v1/models/{urllib.parse.quote(name)}/load", {}, timeout=limit)
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
            self.ask("/v1/chat/completions", {"model": name, "max_tokens": 5,
                                              "messages": [{"role": "user", "content": "Say OK."}]}, timeout=limit)
        except urllib.error.HTTPError as exc:
            return f"oMLX could not load it ({exc.code}: {exc.read(300).decode('utf-8', 'replace')})"
        except (OSError, ValueError) as exc:
            return f"it gave no answer to a request for 1 word ({exc})"
        return ""


def open_server(args) -> Server:
    if args.no_key:
        server = Server(args.url, "")
    else:
        if not sys.stdin.isatty():
            sys.exit("A model on this Mac runs only from a terminal, where the owner of the oMLX key types yes. "
                     "Nothing was run.")
        say("This run will use the oMLX address and key saved in Lurch's settings, for this run only.")
        if input("Type yes to go on: ").strip().lower() != "yes":
            sys.exit("Nothing was run.")
        sys.path.insert(0, str(ROOT))
        import lurch
        settings = lurch.Settings()
        server = Server(settings["omlx_url"], settings["omlx_key"])
    for attempt in (1, 2):
        try:
            server.models()
            return server
        except urllib.error.HTTPError as exc:
            if exc.code not in (401, 403):
                sys.exit(f"oMLX at {server.url} answered with an error ({exc.code}). Nothing was run.")
            if attempt == 2:
                sys.exit("oMLX refused that key too. Nothing was run.")
            if not sys.stdin.isatty():
                sys.exit(f"oMLX asks for a key ({exc.code}), and there is no terminal to type it in. Nothing was run.")
            server.key = getpass.getpass("oMLX refused the saved key. Paste the key (it isn't shown): ").strip()
        except (OSError, ValueError):
            sys.exit(f"Nothing answers at {server.url}. Open oMLX and run this again.")


def size_gb(folder: Path, name: str):
    """The size of the model's folder, which is 1 or 2 folders below the folder of all models."""
    for found in [folder / name, *folder.glob(f"*/{name}")]:
        if found.is_dir():
            return round(sum(f.stat().st_size for f in found.rglob("*") if f.is_file()) / 1e9, 1)
    return None


# ---- the tasks

def short(text, most: int = 220) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most].rstrip() + "..."


def listed(part: str, env: dict, args) -> list:
    """Every task of a part, as (its name in the results, what its program calls it, what it is)."""
    def out(*command):
        return subprocess.run([sys.executable, *command], cwd=ROOT, env=env, capture_output=True, text=True,
                              check=True).stdout
    if part == "talk":
        found = [(f"case {n}", n, about) for n, about in re.findall(r"^ *(\d+)  (.+)$", out("tests/talk_bench.py"), re.M)]
    elif part == "memory":
        found = [(name, name, name) for name in out("tools/memory_check.py", "--list").split()]
    elif part == "short":
        sys.path.insert(0, str(ROOT / "tools"))
        import claude_bench
        found = [(f"{t['name']}, pass {n}", t["name"], t["say"]) for n in range(1, args.passes + 1) for t in claude_bench.TASKS]
    else:
        sys.path.insert(0, str(ROOT / "tests"))
        import whole_tasks
        found = [(f"{name}, run {n}", name, whole_tasks.CASES[name]["steps"][0][0])
                 for n in range(1, args.runs + 1) for name in whole_tasks.WHOLE_TASKS]
    return found[:args.first] if args.first else found


def free_port() -> int:
    while True:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        if port != APP_PORT:
            return port


def command(part: str, name: str, model: str, folder: Path, args) -> list:
    spec = model if model in CLAUDE else f"omlx:{model}"
    program = {"talk": ["tests/talk_bench.py", "--case", name, "--out", str(folder / "out.json")],
               "memory": ["tools/memory_check.py", "--only", name, "--out", str(folder / "out.json")],
               "short": ["tools/claude_bench.py", "--task", name, "--label", "compare", "--rest", "0", "--out", str(folder / "out.jsonl")],
               "whole": ["tests/whole_tasks.py", "--rehearse", "--only", name, "--runs", "1",
                         "--packages", str(args.packages), "--out", str(folder / "out")]}[part]
    return [sys.executable, *program, "--model", spec, "--port", str(free_port())]


def stop_all(proc):
    if proc.poll() is None:
        for pid in family(proc.pid, processes()):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        proc.wait()
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass


def outcome(part: str, name: str, folder: Path, output: str, over: bool, wall: float) -> dict:
    """What came of 1 task: whether it was done, the seconds the work took, and in 1 line what went wrong."""
    def crashed():
        lines = output.strip().splitlines()
        return "program", f"the check program ended in an error: {lines[-1] if lines else 'it printed nothing'}"

    ok, seconds, slow, mistake, what = False, wall, over, "", ""
    try:
        if part == "talk":
            row = json.loads((folder / "out.json").read_text())[0]
            ok, seconds, slow = row["passed"], row["took"], over or row["took"] >= 239
            errors = [line["error"] for line in row["lines"] if line.get("error")]
            steps = ", ".join(f"{tool} {next(iter(given.values()), '')}".strip() for _, tool, given in row["steps"])
            cards = [text for _, _, text in row["cards"]]
            if errors:
                mistake, what = "error", f"Lurch stopped with: {errors[0]}"
            else:
                mistake, what = "wrong", (f"it took {short(steps, 100) or 'no step'} and "
                                          + (f"said \"{short(cards[-1], 100)}\"" if cards else "showed no card"))
        elif part == "memory":
            checks = re.findall(r"^ +(passed|FAILED): (.*)$", output, re.M)
            failed = [text for mark, text in checks if mark == "FAILED"]
            kept = folder / "out.json"
            times = [one["seconds"] for one in json.loads(kept.read_text())[name]] if kept.exists() else []
            seconds, slow = sum(times) if times else wall, over or any(t >= 150 for t in times)
            broke = "Traceback" in output or not checks
            ok = not failed and not broke
            if failed:
                mistake, what = "wrong", "these checks failed: " + "; ".join(failed)
            elif broke:
                mistake, what = crashed()
        elif part == "short":
            row = json.loads((folder / "out.jsonl").read_text().splitlines()[0])
            ok, seconds, slow = row["ok"], row["seconds"], over or row["seconds"] >= 119
            steps = ", ".join(f"{tool} {target}" for tool, target in row.get("did", []))
            mistake, what = "wrong", f"it took {short(steps, 100) or 'no step'} and said \"{short(row['answer'], 100)}\""
        else:
            rows = json.loads((folder / "out" / "results.json").read_text())
            sys.path.insert(0, str(ROOT / "tests"))
            import whole_tasks
            ok = len(rows) == len(whole_tasks.CASES[name]["steps"]) and all(r["done"] for r in rows)
            seconds = sum(r["seconds"] for r in rows)
            slow = over or any(r["over_time"] or r["seconds"] >= 299 for r in rows)
            mistake, what = "wrong", f"{short(rows[-1]['seen'], 160)}; it said \"{short(rows[-1]['answer'], 80)}\""
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        mistake, what = crashed()
    if over:
        ok = False
    if ok:
        mistake, what = "", ""
    elif slow:
        mistake, what = "time", "it ran out of time" + (f" after {short(what, 160)}" if what and not over else "")
    return {"ok": bool(ok), "seconds": round(seconds, 1), "timed_out": bool(slow and not ok), "mistake": mistake,
            "what": short(what, 300)}


def run_task(part: str, name: str, model: str, scratch: Path, env: dict, args, log: Path) -> dict:
    folder = scratch / "task"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(scratch / "tmp", ignore_errors=True)
    for made in (folder, scratch / "tmp", scratch / "home"):
        made.mkdir(exist_ok=True)
    limit, began, over = args.limit or LIMITS[part], time.time(), False
    with open(folder / "output.txt", "w", encoding="utf-8") as fh:
        proc = subprocess.Popen(command(part, name, model, folder, args), cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            proc.wait(limit)
        except subprocess.TimeoutExpired:
            over = True
        finally:
            stop_all(proc)
    output = (folder / "output.txt").read_text(encoding="utf-8", errors="replace")
    got = outcome(part, name, folder, output, over, time.time() - began)
    log.parent.mkdir(parents=True, exist_ok=True)
    kept = output + "".join(f"\n==== {f.name}\n{f.read_text(errors='replace')}"
                            for f in sorted(folder.glob("out.*")) + sorted(folder.glob("out/*.json")) if f.is_file())
    log.write_text(without_key(kept, env), encoding="utf-8")
    shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(scratch / "tmp", ignore_errors=True)          # it can hold settings that have the key in them
    return got


def without_key(text: str, env: dict) -> str:
    key = env.get("LURCH_BENCH_KEY", "")
    return text.replace(key, "<key>") if len(key) > 3 else text


def environment(model: str, scratch: Path, server) -> dict:
    """What a test program is started with: scratch folders, so that the owner's own are never opened."""
    env = {k: os.environ[k] for k in ("PATH", "USER", "LOGNAME", "SHELL", "LANG") if k in os.environ}
    env.update(TMPDIR=str(scratch / "tmp"), LURCH_HOME=str(scratch / "lurch"), TARS_VOICE_HOME=str(scratch / "lurch"))
    if model in CLAUDE:
        env["HOME"] = os.environ.get("HOME", "")                # the sign-in of the `claude` program is there
    else:
        env.update(HOME=str(scratch / "home"), LURCH_BENCH_URL=server.url, LURCH_BENCH_KEY=server.key)
    return env


# ---- the results and the table

def read_results(path: Path) -> list:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass                        # a line that a stop cut off: its task runs again
    return rows


def write(path: Path, row: dict, env: dict):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(without_key(json.dumps(row), env) + "\n")


def of_model(rows: list, model: str) -> tuple:
    """This model's tasks, the latest result of each, and what was last noted about the model."""
    tasks = {(r["part"], r["task"]): r for r in rows if r.get("kind") == "task" and r.get("model") == model}
    noted = [r for r in rows if r.get("kind") == "model" and r.get("model") == model]
    return tasks, noted[-1] if noted else {}


def passed(tasks: list) -> str:
    return f"{sum(t['ok'] for t in tasks)} of {len(tasks)}"


def middle(tasks) -> float:
    return statistics.median(t["seconds"] for t in tasks)


def row_of(model: str, rows: list, models_dir: Path) -> list:
    tasks, noted = of_model(rows, model)
    local = model not in CLAUDE
    size = noted.get("size_gb") or (size_gb(models_dir, model) if local else None)
    name = model if local else f"Claude {model.title()}"
    on_disk = (f"{size} GB" if size else "not on disk") if local else "none, it runs at Anthropic"
    if not tasks:
        why = noted.get("error", "")
        fits = "no, it did not load" if why.startswith("oMLX could not load") else "-"
        return [name, on_disk, "-", fits, *["not run yet"] * len(PARTS), "-", "-", short(why, 160) or "not run yet"]
    memory = max((t for t in tasks.values() if t.get("memory_gb")), key=lambda t: t["memory_gb"], default=None)
    used = f"{memory['memory_gb']} GB" if memory else ("not measured" if local else "none on this Mac")
    fits = "-"
    if memory and memory.get("free_gb") is not None:
        fits = (f"{'yes' if memory['free_gb'] >= 3 else 'barely'}, {memory['free_gb']} GB free at the peak "
                f"(swap in use {memory['swap_gb']} GB)")
    cells, missing = [], 0
    for part in PARTS:
        mine = [t for (p, _), t in tasks.items() if p == part]
        left = max(0, noted.get("planned", {}).get(part, 0) - len(mine))
        missing += left
        cells.append((passed(mine) + (f", {left} not tried" if left else "")) if mine else "not run yet")
    every = list(tasks.values())
    wrong = [t for t in every if not t["ok"]]
    mistakes = ", ".join(f"{words} {n} times" if n > 1 else f"{words} 1 time" for kind, words in MISTAKES.items()
                         if (n := sum(t["mistake"] == kind for t in wrong))) or "none"
    share = 1 - len(wrong) / len(every)
    verdict = ("Does the tasks well" if share >= 0.9 else "Does most tasks, misses too many to leave alone"
               if share >= 0.75 else "Misses too much for real use" if share >= 0.5 else "Not usable")
    claude = [t for t in of_model(rows, "sonnet")[0].values()]
    if local and claude and middle(every) > 2 * middle(claude):
        verdict += f", and takes {middle(every) / middle(claude):.0f} times as long as Claude Sonnet"
    if missing:
        verdict = f"Not all tried ({missing} left). So far: {verdict[0].lower()}{verdict[1:]}"
    return [name, on_disk, used, fits if local else "nothing to fit", *cells,
            f"{middle(every):.0f} / {max(t['seconds'] for t in every):.0f}", mistakes, verdict]


def table(rows: list, asked: list, models_dir: Path) -> str:
    models = list(dict.fromkeys([r["model"] for r in rows if r.get("kind") in ("task", "model")] + asked))
    body = [row_of(model, rows, models_dir) for model in models]
    body += [[r["cells"].get(column, "-") for column in COLUMNS] for r in rows if r.get("kind") == "earlier"]
    lines = ["# Which models do Lurch's sample tasks on this Mac", "",
             "All tasks run on a pretend screen. Memory is what macOS counts to the model server, the graphics chip's "
             "share included. Seconds per task count the work of a whole task, which can be several commands.", "",
             *("| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |"
               for cells in [COLUMNS, ["---"] * len(COLUMNS), *body])]
    failed = []
    for model in models:
        for (part, _), t in of_model(rows, model)[0].items():
            if not t["ok"]:
                failed.append(f"- {model}, {PARTS[part].lower()}, {t['task']} ({short(t['title'], 90)}): "
                              f"{t['what'].rstrip('.')}.")
    return "\n".join(lines + (["", "## Each failed task", "", *failed] if failed else [])) + "\n"


# ---- the run

class ServerGone(Exception):
    pass


def run_model(model: str, parts: list, server, scratch: Path, args):
    local = model not in CLAUDE
    env = environment(model, scratch, server)
    (scratch / "tmp").mkdir(exist_ok=True)
    plan = {part: listed(part, env, args) for part in parts}
    done = of_model(read_results(args.out), model)[0]
    todo = [(part, *task) for part, found in plan.items() for task in found if (part, task[0]) not in done]
    if not todo:
        say(f"{model}: every task already has a result.")
        return
    before = of_model(read_results(args.out), model)[1].get("planned", {})
    noted = {"kind": "model", "model": model, "planned": {**before, **{p: len(f) for p, f in plan.items()}},
             "at": datetime.datetime.now().isoformat(timespec="seconds")}
    if local:
        noted["size_gb"] = size_gb(args.models_dir, model)
        if model not in server.models():
            noted["error"] = "oMLX doesn't serve it"
            write(args.out, noted, env)
            say(f"{model}: oMLX doesn't serve it. A model that was just downloaded shows up after oMLX is opened "
                "again. Going on without it.")
            return
        server.unload_all()
        say(f"{model}: loading ...")
        began = time.time()
        error = server.load(model, args.limit or LOAD_LIMIT)
        noted.update(load_seconds=round(time.time() - began), **({"error": without_key(error, env)} if error else {}))
        if error:
            write(args.out, noted, env)
            say(f"{model}: {without_key(error, env)}")
            server.unload_all()
            return
    write(args.out, noted, env)
    late = 0
    for t in reversed(list(done.values())):             # a resumed model that hung goes on counting where it stopped
        if not t["timed_out"]:
            break
        late += 1
    pid = server.pid() if local else None
    try:
        for number, (part, task, name, title) in enumerate(todo, 1):
            if late >= GIVE_UP:
                say(f"{model}: {GIVE_UP} tasks in a row ran out of time, so the other {len(todo) - number + 1} are not tried.")
                break
            log = args.out.parent / f"{args.out.stem}-logs" / re.sub(r"[^\w.-]+", "-", model) / \
                (re.sub(r"[^\w.-]+", "-", f"{part}-{task}") + ".log")
            with Watch(pid) as watch:
                got = run_task(part, name, model, scratch, env, args, log)
            if local and not got["ok"] and not server.up():
                raise ServerGone(model)
            late = late + 1 if got["timed_out"] else 0
            write(args.out, {"kind": "task", "model": model, "part": part, "task": task, "title": title, **got,
                             **watch.kept}, env)
            say(f"{model}: {number} of {len(todo)}, {PARTS[part].lower()}, {task}: "
                f"{'passed' if got['ok'] else 'FAILED'} in {got['seconds']:.0f} s"
                + ("" if got["ok"] else f" ({without_key(got['what'], env)[:120]})"))
    finally:
        if local:
            server.unload_all()


def clear_old_scratch():
    """A run that was killed outright can leave its scratch folder, and the key can be in it."""
    for folder in Path(tempfile.gettempdir()).glob("lurch-try-*"):
        try:
            os.kill(int((folder / "pid").read_text()), 0)
        except (ProcessLookupError, ValueError, FileNotFoundError):
            shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


def interrupted(*_):
    raise KeyboardInterrupt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", action="append", required=True, help="opus, sonnet, haiku or an oMLX id (repeatable)")
    parser.add_argument("--out", required=True, type=Path, help="the file of results, 1 line of JSON for each task")
    parser.add_argument("--packages", type=Path, help="the folder that has node_modules/jsdom, for the whole tasks")
    parser.add_argument("--resume", action="store_true", help="go on with a file of results: its tasks don't run again")
    parser.add_argument("--report", action="store_true", help="only write the table from the file of results")
    parser.add_argument("--part", action="append", choices=list(PARTS), help="only this part (repeatable)")
    parser.add_argument("--passes", type=int, default=3, help="how often each short task runs")
    parser.add_argument("--runs", type=int, default=1, help="how often each whole task runs")
    parser.add_argument("--first", type=int, help="only the first so many tasks of each part, for a quick try")
    parser.add_argument("--limit", type=float, help="seconds any 1 task or load may take, in place of the usual limits")
    parser.add_argument("--models-dir", type=Path, default=Path.home() / ".omlx" / "models", help="oMLX's models")
    parser.add_argument("--no-wait", action="store_true", help="don't wait for other test runs; timings may be off")
    parser.add_argument("--url", help="for tests: the address of a stand-in model server, with --no-key")
    parser.add_argument("--no-key", action="store_true", help="for tests: don't ask, and don't open Lurch's settings")
    args = parser.parse_args()
    args.model = [m.removeprefix("omlx:") for m in args.model]
    args.out = args.out.resolve()
    if bool(args.url) != args.no_key:
        parser.error("--url and --no-key go together. They are for a stand-in server in the tests")
    report = args.out.with_suffix(".md")

    def show():
        text = table(read_results(args.out), args.model, args.models_dir)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(text, encoding="utf-8")
        say(f"\n{text}\nThe table is in {report}")

    if args.report:
        show()
        return 0
    if args.out.exists() and not args.resume:
        parser.error(f"{args.out} already holds results. Add --resume to go on with it, or name another file")
    parts = [p for p in PARTS if p in (args.part or PARTS)]
    if "whole" in parts:
        if not args.packages or not (args.packages / "node_modules" / "jsdom").is_dir() or not shutil.which("node"):
            parser.error("the whole tasks need node, and --packages with a folder that has node_modules/jsdom")
        args.packages = args.packages.resolve()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    signal.signal(signal.SIGINT, signal.default_int_handler)
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, interrupted)
    try:
        server = open_server(args) if any(m not in CLAUDE for m in args.model) else None
    except (KeyboardInterrupt, EOFError):
        say("\nNothing was run.")
        return 130
    clear_old_scratch()
    code = 0
    with tempfile.TemporaryDirectory(prefix="lurch-try-") as made:
        scratch = Path(made)
        (scratch / "pid").write_text(str(os.getpid()))
        try:
            for model in args.model:
                if not args.no_wait:
                    wait_for_quiet()
                run_model(model, parts, server, scratch, args)
        except KeyboardInterrupt:
            say("\nStopped. Run the same command with --resume to go on.")
            code = 130
        except ServerGone as exc:
            say(f"\noMLX stopped answering while {exc} ran, so that task has no result. Open oMLX and run the same "
                "command with --resume.")
            code = 2
        except OSError as exc:                                  # a full disk, for one
            say(f"\nStopped: {exc.strerror or exc}. Put that right and run the same command with --resume.")
            code = 2
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)               # the scratch folder goes, whatever is pressed now
    show()
    return code


if __name__ == "__main__":
    sys.exit(main())
