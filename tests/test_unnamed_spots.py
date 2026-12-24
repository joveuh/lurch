"""Tests for clicks at a place that Lurch has no name for.

On 2026-12-23 Lurch asked the owner for a Go before a click at 46% across and 56% down in a Brave window, because it
couldn't read a name there. The look had listed 316 elements of that window, so the page was awake. Only plain groups
lay at that point: it was an empty part of the page, and an empty part has no name. These tests show that place, a
place that does have a name, and a page that lists nothing yet.

Run everything with:  python3 -m unittest discover -s tests
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
from safety_rows import LEVELS  # noqa: E402
from pretend_screen import PretendMac  # noqa: E402
from test_web_tasks import NEEDS_JSDOM, NODE, WEB  # noqa: E402

ASLEEP = ("html content", "web area")


@unittest.skipUnless(NODE, NEEDS_JSDOM)
class PageSpotTests(unittest.TestCase):
    """The chat page, with the real reading of the screen, aiming and safety check."""

    EMPTY, SEND = (1200, 800), (970, 573)       # on the screen: nothing is drawn there, and the Send button

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.settings = tv.Settings(Path(folder) / "settings.json")
        self.settings.update({"notify": False, **LEVELS["paying"]})
        self.mac = PretendMac(self.settings, Path(folder) / "shots", WEB)
        self.mac.PAGE_WAIT = 0.01
        self.mac.install()
        self.addCleanup(self.mac.remove)
        self.addCleanup(self.mac.browser.close)
        size = mock.patch.object(tv, "png_size", return_value=(1496, 939))        # 1 pixel is 1 point
        size.start()
        self.addCleanup(size.stop)
        self.engine = tv.Engine(settings=self.settings, backend=self.mac, port=0)
        self.asked = []
        self.engine.hub.ask_confirm = lambda run, question, **_: (self.asked.append(question), False)[1]
        self.mac.browser("reset", url="http://127.0.0.1:36621/chat.html")

    def click(self, point, via="mic", level="paying"):
        """Look, click a place on the screen, and say what the page got."""
        self.settings.update(LEVELS[level])
        self.asked.clear()
        run = self.engine.hub.run = tv.Run("copy what the page says", via, "Claude", self.settings)
        self.engine.tools.execute(run, "see", {})
        self.told = self.engine.tools.execute(run, "click", {"x": point[0], "y": point[1] - 28})["text"]
        return [e["type"] for e in self.mac.browser("events") if e["type"] == "click"]

    def looks(self, change):
        """Let `change` alter what each look lists. Returns the list that counts the looks."""
        taken, run = [], self.mac._run

        def look(argv, *args, **kwargs):
            out = run(argv, *args, **kwargs)
            if argv[0] != "see":
                return out
            taken.append(argv)
            data = json.loads(out)
            data["data"]["ui_elements"] = change(data["data"]["ui_elements"], len(taken))
            return json.dumps(data)
        self.mac._run = look
        return taken

    def test_an_empty_part_of_a_page_is_clicked_with_no_card(self):
        for level in LEVELS:
            self.assertEqual(self.click(self.EMPTY, level=level), ["click"], (level, self.told))
            self.assertEqual(self.asked, [])

    def test_the_same_click_in_an_outside_agents_task_waits(self):
        for level in LEVELS:
            self.assertEqual(self.click(self.EMPTY, via="mcp", level=level), [])
            self.assertEqual(self.asked, ["Click a spot 80% across and 82% down in Brave Browser? "
                                          "I can't read the name of anything there."])

    def test_a_button_that_the_look_left_out_is_named_by_macos(self):
        self.looks(lambda rows, n: [row for row in rows if row["label"] != "Send"])
        self.click(self.SEND, level="sending")
        self.assertEqual(self.asked, ['Click "Send", 65% across and 58% down in Brave Browser?'])
        self.click(self.SEND, level="sending", via="mcp")
        self.assertIn("I can't read the name of anything there.", self.asked[0])

    def test_a_page_that_lists_nothing_yet_is_looked_at_once_more(self):
        def asleep(rows, n):
            return [r for r in rows if r["frame"][0][1] < 140 or r["roleDescription"].lower() in ASLEEP] if n == 1 else rows
        taken = self.looks(asleep)
        self.assertIn("Message Test Chat", self.mac.see()["text"])
        self.assertEqual(len(taken), 2)

    def test_a_page_not_even_listed_is_looked_at_once_more_too(self):
        taken = self.looks(lambda rows, n: [r for r in rows if r["frame"][0][1] < 140 and "HTML" not in r["roleDescription"]]
                           if n == 1 else rows)
        self.assertIn("Message Test Chat", self.mac.see()["text"])
        self.assertEqual(len(taken), 2)

    def test_a_page_that_stays_empty_takes_2_looks_and_a_full_one_takes_1(self):
        taken = self.looks(lambda rows, n: [r for r in rows if r["frame"][0][1] < 140])
        self.mac.see()
        self.assertEqual(len(taken), 2)
        self.mac._run = PretendMac._run.__get__(self.mac)
        taken = self.looks(lambda rows, n: rows)
        self.mac.see()
        self.assertEqual(len(taken), 1)


class NamesFromMacos(unittest.TestCase):
    """The questions put to macOS about 1 point, with a stand-in for its answers."""

    def ask(self, *chain):
        """`chain` is what is there, the innermost first: each a dict of attributes, `kids` for what it holds."""
        chain = [dict(e) for e in chain]
        for inner, outer in zip(chain, chain[1:]):
            inner["AXParent"] = outer
        ax = mock.MagicMock()
        ax.__enter__.return_value = ax
        ax.at.return_value = chain[0] if chain else None
        ax.get.side_effect = lambda element, name: element.get(name)
        ax.text.side_effect = lambda value, room=0: value or ""
        ax.role.side_effect = lambda element: element.get("AXRole", "")
        ax.frame.side_effect = lambda element: element.get("frame")
        ax.children.side_effect = lambda element: element.get("kids", [])
        with mock.patch.object(tv, "Accessibility", return_value=ax), mock.patch.object(tv, "at_point", return_value=[]):
            return [(row["role"], row["label"], row["frame"]) for row in tv.names_at(42, (5, 5))]

    def test_it_reads_the_name_the_tooltip_and_the_words_inside(self):
        box = (0, 0, 40, 40)
        text = {"AXRole": "AXStaticText", "AXValue": "Delete", "frame": box}
        self.assertEqual(self.ask(
            {"AXRole": "AXButton", "AXRoleDescription": "button", "frame": box, "kids": [{"AXRole": "AXGroup", "kids": [text]}]},
            {"AXRole": "AXLink", "AXHelp": "Open the post", "frame": box},
            {"AXRole": "AXTextField", "AXRoleDescription": "text field", "AXValue": "what was typed", "frame": box},
            {"AXRole": "AXGroup", "frame": box, "kids": [text]},
            {"AXRole": "AXWebArea", "AXTitle": "A page", "frame": (0, 0, 0, 0)}),
            [("button", "Delete", [0, 0, 40, 40]), ("link", "Open the post", [0, 0, 40, 40]),
             ("text field", "", [0, 0, 40, 40]), ("group", "", [0, 0, 40, 40])])

    def test_nothing_there_and_no_answer_are_never_an_error(self):
        self.assertEqual(self.ask(), [])
        with mock.patch("ctypes.CDLL", side_effect=OSError("no such library")):
            self.assertEqual(tv.names_at(42, (1, 1)), [])

    @unittest.skipUnless(sys.platform == "darwin", "asks macOS")
    def test_the_real_libraries_take_the_questions(self):
        self.assertEqual(tv.names_at(2 ** 22, (1, 1)), [])           # no such process: asked, and nothing read
        with tv.Accessibility() as ax:
            self.assertEqual(ax.children(None), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
