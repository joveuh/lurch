"""A pretend Mac with several browser windows on it, each with tabs of its own, for testing how Lurch gets to a page
that is already open. Import tests/scratch_home.py, or set a scratch home, before this file."""
import lurch as tv

MAIN = {"frame": [0, 0, 1496, 967], "main": True, "builtin": True}
RIGHT = {"frame": [1496, 0, 1920, 1080], "main": False, "builtin": False}
ABOVE = {"frame": [0, -1080, 1920, 1080], "main": False, "builtin": False}
BRAVE = "Brave Browser"
COPILOT, NEWS, CHAT = "Microsoft Copilot", "Harbour News: the ferry is back", "Test Chat"
PAGES = {
    COPILOT: [("text area", "Message Copilot"), ("button", "Attach a file")],
    CHAT: [("text area", "Message Test Chat"), ("button", "Send")],
    NEWS: [("heading", "The ferry is back"), ("link", "Read the story"), ("link", "Weather")],
}


def window(number, *tabs, front=0, frame=(80, 60, 1200, 800), docked=False, app=BRAVE):
    """`front` is the tab that shows: its title is the window's."""
    return {"id": number, "pid": 1, "app": app, "tabs": list(tabs), "front": front, "frame": list(frame), "docked": docked}


class WindowsMac(tv.DryRunBackend):
    """The windows are held front one first. As on a real Mac, an app opened by its name shows the window that was in
    front of its others, a window's title is its front tab's, and a new address gets a new tab in the front window."""

    def __init__(self, *windows, screens=(MAIN, RIGHT, ABOVE), stuck=0, slow=0):
        """`stuck`: how many looks still show the window before, after one was brought to the front by its number.
        `slow`: how many looks still show the words in the box, after Return or Send sent them."""
        super().__init__()
        self.stuck, self.looked_at, self.stale = stuck, None, 0
        self.slow, self.unsent = slow, 0
        self.all = [dict(w, tabs=list(w["tabs"]), frame=list(w["frame"])) for w in windows]
        self.displays = list(screens)
        self.app = self.all[0]["app"]
        self.said: dict[str, str] = {}              # what was typed, by the title of the page it went into
        self.sent: list[str] = []                   # and the pages where Return sent it

    @staticmethod
    def title_of(w):
        return w["tabs"][w["front"]]

    def front_window(self, app=None):
        return next((w for w in self.all if not w["docked"] and w["app"] == (app or self.app)), None)

    def desk(self):
        return [{"id": w["id"], "pid": w["pid"], "app": w["app"], "title": self.title_of(w), "frame": list(w["frame"])}
                for w in self.all if not w["docked"]]

    def open_apps(self):
        return {name: name for name in dict.fromkeys([*(w["app"] for w in self.all), "Notes"])}

    def windows(self, app):
        mine = sorted((w for w in self.all if w["app"] == app), key=lambda w: w["docked"])
        return [{"id": w["id"], "app": app, "title": self.title_of(w), "shown": not w["docked"]} for w in mine]

    def default_browser(self):
        return BRAVE

    def shown_window(self):
        return next((w for w in self.all if w["id"] == self.looked_at and not w["docked"]), None) or self.front_window()

    def elements(self):
        w = self.shown_window()
        if not w:
            return super().elements()
        rows = [("tab", title, "") for title in w["tabs"]]
        rows += [("button", "New Tab", ""), ("button", "Reload", ""), ("text field", "Address and search bar", "")]
        title = self.title_of(w)
        shows = title in self.sent and self.unsent <= 0
        for role, name in PAGES.get(title, [("heading", title)]):
            rows.append((role, name, self.said.get(title, "") if role == "text area" and not shows else ""))
        if shows:
            rows += [("text", f"You said: {self.said[title]}", ""), ("text", f"{title.split()[-1]} said: Milo, Luna and Pepper.", "")]
        return [{"id": f"A{n}", "role": role, "label": name, "value": value} for n, (role, name, value) in enumerate(rows, 1)]

    def see(self, app=None):
        if self.stale <= 0:
            self.looked_at = None
        self.stale -= 1
        self.unsent -= 1
        w = self.shown_window()
        self.window = self.title_of(w) if w else self.app
        return {**super().see(app), "frame": list(w["frame"]) if w else None, "number": w["id"] if w else None}

    def _to_front(self, w):
        w["docked"] = False
        self.all.remove(w)
        self.all.insert(0, w)
        self.app = w["app"]

    def _send(self, title):
        self.sent.append(title)
        self.unsent = self.slow + 1

    def act(self, tool, args):
        here = {e["id"]: e["label"] for e in self.elements()}
        front = self.shown_window()
        self.calls.append((tool, dict(args)))
        if tool == "open_app":
            name = next((app for app in self.open_apps() if tv.same_app(app, args["name"])), args["name"])
            found = next((w for w in self.all if w["id"] == args.get("window")), None) or self.front_window(name)
            if args.get("window") and front and front["id"] != args["window"]:
                self.looked_at, self.stale = front["id"], self.stuck
            if found:
                self._to_front(found)
            self.app = name
        elif tool == "open_address":
            title = COPILOT if "copilot" in args["address"] else tv.site_of(args["address"])
            w = self.front_window(args["app"])
            if w:
                w["tabs"].append(title)
                w["front"] = len(w["tabs"]) - 1
            else:
                w = window(900 + len(self.calls), title, app=args["app"])
                self.all.append(w)
            self._to_front(w)
            self.looked_at = None
        elif tool in ("minimize_window", "hide_app", "close_window"):
            number = (args.get("window") or {}).get("id")
            for w in [w for w in self.all if w["app"] == args["app"] and (tool == "hide_app" or w["id"] == number)]:
                w["docked"] = True
                if tool == "close_window":
                    self.all.remove(w)
            self.app = next((w["app"] for w in self.all if not w["docked"]), "Notes")
        elif tool == "click" and front and here.get(args.get("on")) in front["tabs"]:
            front["front"] = front["tabs"].index(here[args["on"]])
        elif tool == "type_text" and front:
            title = self.title_of(front)
            self.said[title] = self.said.get(title, "") + str(args.get("text") or "")
            if args.get("press_return"):
                self._send(title)
        elif tool == "press" and front and args.get("key") == "return" and self.said.get(self.title_of(front)):
            self._send(self.title_of(front))
        elif tool == "click" and front and here.get(args.get("on")) == "Send" and self.said.get(self.title_of(front)):
            self._send(self.title_of(front))
        return "Done (dry run, nothing was really pressed)."
