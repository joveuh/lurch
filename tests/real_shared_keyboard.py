#!/usr/bin/env python3
"""Checks on the real screen that Lurch types beside its owner: every key it sends reaches its own window.

It uses the real mouse, keyboard and windows for about 2 minutes, so it is no part of the other tests, and it asks
before it starts. It opens 2 text files of its own in TextEdit. Lurch works in the first one while a pretend owner
types in the second, which is in front. Keep your hands off the Mac until it is done. No model is used, nothing is
sent anywhere, and Lurch's own settings are neither read nor changed.

Start it in a terminal that has Accessibility and Screen Recording:

    python3 tests/real_shared_keyboard.py
"""
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lurch as tv  # noqa: E402

LURCHS, OWNERS = "Lurch works here.txt", "The owner types here.txt"
LONG = "".join(f"line {n} of a long list, " for n in range(30))         # 4 parts of 200 letters


class Screen:
    """The real screen: what each window holds, and an owner who types through Peekaboo."""

    def __init__(self, mac: tv.PeekabooBackend, lurchs: int, owners: int):
        self.mac, self.lurchs, self.owners = mac, lurchs, owners

    def text(self, window: int) -> str:
        """What a window holds, read by a look at that window, in front or not."""
        shot = self.mac.workdir / "read.png"
        look = json.loads(self.mac._run(self.mac._fill("see", png=str(shot)) + self.mac._fill("see_window", window=window)))
        fields = []

        def walk(node):
            if isinstance(node, dict):
                if "text" in str(node.get("role_description") or node.get("role") or "").lower() \
                        and isinstance(node.get("value"), str):
                    fields.append(node["value"])
                for inner in node.values():
                    walk(inner)
            elif isinstance(node, list):
                for inner in node:
                    walk(inner)
        walk(look)
        return max(fields, key=len, default="").lower()         # TextEdit can put in a capital by itself

    def front(self) -> int | None:
        return self.mac._front_window()["id"]

    def show(self, window: int):
        self.mac._run(self.mac._fill("focus_window", window=window))
        time.sleep(0.4)

    def owner_types(self, letters: str):
        """The pretend owner goes to their window and types. Nothing here tells Lurch that it wasn't a person."""
        self.mac._run(["type", "--foreground", "--window-id", str(self.owners), "--input-strategy", "synthOnly",
                       "--accept-dispatched", "--json"], tail=["--", letters])

    def put_away(self, window: int):
        self.mac._run(self.mac._fill("minimize_window", window=window))
        time.sleep(0.8)


class Checks:
    """The steps, 1 after the other. Each says what it saw, in 1 line."""

    def __init__(self, mac, screen, say=print):
        self.mac, self.screen, self.say = mac, screen, say
        self.failed: list[str] = []

    def check(self, what: str, right: bool, seen: str = ""):
        self.say(f"{'passed' if right else 'FAILED'}  {what}" + (f"  ({seen})" if seen else ""))
        if not right:
            self.failed.append(what)

    def look(self):
        """Lurch looks at its window, as after any step of its own, with the owner idle."""
        self.screen.show(self.screen.lurchs)
        self.mac.begin()
        self.mac.see()

    def step(self, tool: str, **args) -> str:
        try:
            return self.mac.act(tool, args)
        except tv.ToolError as exc:
            return f"{type(exc).__name__}: {exc}"

    def run(self) -> list[str]:
        lurchs, owners, text = self.screen.lurchs, self.screen.owners, self.screen.text
        self.look()
        self.screen.owner_types("abc")
        self.check("macOS counts the pretend owner's keys as somebody's typing", self.mac.where() is not None
                   and bool(self.mac._apart), "without this, the steps below prove nothing")
        if not self.mac._apart:
            return self.failed

        began, said = time.time(), self.step("type_text", text="oat milk")
        self.check("text reaches Lurch's window while the owner's is in front",
                   (text(lurchs), text(owners)) == ("oat milk", "abc"), f"{time.time() - began:.1f} seconds, {said}")
        self.check("the owner's window is still in front", self.screen.front() == owners)

        said = self.step("press", key="return")
        self.check("Return lands in Lurch's window only", (text(lurchs), text(owners)) == ("oat milk\n", "abc"), said)
        self.check("the owner's window is back in front after it", self.screen.front() == owners)

        self.step("hotkey", keys="cmd,a")
        said = self.step("type_text", text="eggs", press_return=True)
        self.check("a shortcut acts on Lurch's window only", (text(lurchs), text(owners)) == ("eggs\n", "abc"), said)

        self.mac.see()
        body = next((e for e in self.mac._frames if self.mac._frames[e][3] > 100), None)
        began, said = time.time(), self.step("click", on=body) if body else "no text field was listed"
        self.check("a click behind the owner's window is quick", said == "Done." and time.time() - began < 3,
                   f"{time.time() - began:.1f} seconds, {said}")

        before, typing = text(lurchs), threading.Thread(target=self.screen.owner_types, args=("busy " * 60,))
        typing.start()
        time.sleep(0.5)
        said = self.step("press", key="return")
        typing.join()
        self.check("while the owner types without a pause nothing is sent, or it waits until they are done",
                   text(owners) == "abc" + "busy " * 60 and text(lurchs) in (before, before + "\n"), said)

        self.look()
        self.step("hotkey", keys="cmd,a")
        cut = threading.Timer(0.6, self.screen.owner_types, args=("xyz",))
        self.mac.snapshot = None                        # so the text goes out in parts, with a look after each
        cut.start()
        said = self.step("type_text", text=LONG)
        cut.join()
        mine, theirs = text(lurchs), text(owners)
        extra = len(theirs) - len("abc" + "busy " * 60 + "xyz")
        self.check("a long text that the owner cuts into arrives whole, or the answer says how much did",
                   LONG.startswith(mine) and (mine == LONG or "stopped partway" in said), f"{len(mine)} of {len(LONG)}, {said}")
        self.check("letters that landed in the owner's window are owned up to", extra == 0 or "owner's window" in said,
                   f"{extra} letters")

        self.look()
        self.screen.owner_types("!")
        self.mac.where()
        self.screen.put_away(lurchs)
        before, said = text(owners), self.step("press", key="delete")
        self.check("with Lurch's window in the Dock nothing is pressed", text(owners) == before and "in the Dock" in said, said)
        return self.failed


def lock_folder() -> Path:
    """1 folder for every copy of this project on the Mac, so that only 1 test uses the real mouse at a time."""
    shared = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True).stdout.strip()
    root = Path(shared).parent if shared else HERE.parent
    return root / ".claude" / "session-notes" / "2026-12-23" / "real-screen.lock"


def open_files(mac, folder: Path) -> tuple[int, int]:
    numbers = []
    for name in (LURCHS, OWNERS):
        (folder / name).write_text("", encoding="utf-8")
        subprocess.run(["open", "-a", "TextEdit", str(folder / name)], check=True, timeout=20)
        end, found = time.time() + 15, None
        while not found and time.time() < end:
            time.sleep(0.3)
            found = next((w["id"] for w in mac.desk() if w["app"] == "TextEdit"
                          and (w["title"] or "").startswith(Path(name).stem)), None)
        if not found:
            raise SystemExit(f"The window of {name} didn't open, so nothing was typed.")
        numbers.append(found)
    if not set(numbers) <= {w["id"] for w in mac.desk()} or numbers[0] == numbers[1]:
        raise SystemExit("TextEdit opened the 2 files as tabs of 1 window, so nothing was typed. In System Settings, under "
                         "Desktop & Dock, set \"Prefer tabs when opening documents\" to Never for this test.")
    return tuple(numbers)


def main() -> int:
    if not sys.stdin.isatty():
        raise SystemExit("Start this yourself in a terminal, because it types and clicks on your screen.")
    print("This types and clicks on your real screen for about 2 minutes, in 2 empty text files of its own in TextEdit.\n"
          "Keep your hands off the mouse and the keyboard until it says that it is done.")
    if input("Type yes to start: ").strip().lower() != "yes":
        print("Nothing was done.")
        return 1
    lock = lock_folder()
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.mkdir()
    except FileExistsError:
        raise SystemExit(f"Another test is using the real screen. If none is, remove this folder: {lock}") from None
    try:
        with tempfile.TemporaryDirectory(prefix="lurch-real-") as temporary:
            folder = Path(temporary)
            mac = tv.PeekabooBackend(tv.Settings(folder / "settings.json"), folder / "shots")
            windows = open_files(mac, folder)
            try:
                failed = Checks(mac, Screen(mac, *windows)).run()
            finally:
                for window in windows:                  # only the 2 windows it opened: TextEdit may hold others
                    try:
                        mac._run(mac._fill("close_window", window=window))
                    except tv.ToolError:
                        print("A TextEdit window of this test is still open. Close it yourself.")
    finally:
        lock.rmdir()
    print(f"Done. {len(failed)} checks failed." if failed else "Done. Every check passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
