"""Tests for the keys, letters, clicks and turns of the wheel that Lurch sends itself, instead of starting Peekaboo for each.

No event reaches macOS here: the events are made and thrown away, or a stand-in takes them. The tests of the Mac that
Lurch shares with its owner run a second time, with Lurch's own input in place of Peekaboo's.

Run everything with:  python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import scratch_home  # noqa: E402,F401
import lurch as tv  # noqa: E402
import test_shared_keyboard as shared  # noqa: E402
from pretend_screen import PretendInput  # noqa: E402


class SharedInput(PretendInput):
    """Lurch's own input on the shared Mac of test_shared_keyboard.py. A key press goes to the window in front."""

    def _arrive(self, argv, tail=None):
        self.sent.append(argv + (tail or []))
        if not self.lost:
            asked, self.mac.asked = self.mac.asked, []          # it isn't something Peekaboo was asked
            try:
                self.mac._run(argv, tail=tail)
            finally:
                self.mac.asked = asked
            if argv[0] == "scroll":
                self.mac.last["moves"] = tv.time.time()

    def click(self, point):
        super().click([round(n) for n in point])

    def move(self, point):
        super().move([round(n) for n in point])


class OwnInputInstead:
    def setUp(self):
        super().setUp()
        self.mac.own = SharedInput(self.mac)


class TypingBesideTheOwner(OwnInputInstead, shared.TypingBesideTheOwner):
    pass


class ATextGoesInWhole(OwnInputInstead, shared.ATextGoesInWhole):
    pass


class TypingThatIsCutShort(OwnInputInstead, shared.TypingThatIsCutShort):
    """The same with a click of the owner's after 25 letters, inside the first 40 that go out with no look between."""

    def test_letters_that_strayed_are_counted_and_never_taken_back(self):
        self.mac.cut_after = 25
        self.mac.during["type"] = lambda: (self.mac.owner_clicks_into(shared.OTHER),
                                           self.mac.owner_types(shared.ENDLESS, every=0.02))
        said = self.refusal("type_text", tv.Unconfirmed, text=self.LONG)
        strayed = len(self.text(shared.OTHER))
        self.assertTrue(0 < strayed <= 15, strayed)              # Peekaboo's 200 at once let up to 50 of these stray
        self.assertEqual(self.text(), self.LONG[:25])
        self.assertIn(f"Up to {strayed} letters may have landed in the owner's window", said)
        self.assertNotIn("delete", self.keys())

    def test_the_owner_hears_of_stray_letters_when_the_rest_went_well_too(self):
        self.mac.cut_after = 25
        self.mac.during["type"] = lambda: self.mac.owner_clicks_into(shared.OTHER)
        said = self.mac.act("type_text", {"text": self.LONG})
        strayed = len(self.text(shared.OTHER))
        self.assertEqual((self.text(), 0 < strayed <= 15), (self.LONG, True))
        self.assertIn(f"Up to {strayed} letters may have landed in the owner's window", said)


class WhoHasTheKeyboard(OwnInputInstead, shared.WhoHasTheKeyboard):
    pass


class ClickingBesideTheOwner(OwnInputInstead, shared.ClickingBesideTheOwner):
    pass


class TheOwnersClipboard(OwnInputInstead, shared.TheOwnersClipboard):
    pass


class WhenMacosDoesntCountIt(OwnInputInstead, shared.Shared):
    """An input that macOS never counted: it is said to be unclear, it isn't sent twice, and Peekaboo sends the next."""

    def test_it_is_unclear_and_peekaboo_takes_over(self):
        own = self.mac.own
        self.mac.front(shared.NOTE)
        own.lost = True
        with self.assertRaises(tv.Unconfirmed):
            self.mac.act("press", {"key": "tab"})
        self.assertEqual((len(own.sent), self.keys()), (1, []))
        self.assertIsNone(self.mac.own)
        self.mac.act("press", {"key": "tab"})
        self.assertEqual((len(own.sent), self.keys()), (1, ["tab"]))
        self.assertIn("press", [argv[0] for argv in self.mac.asked])

    def test_without_the_permission_peekaboo_does_it(self):
        self.mac.own.may = False
        self.mac.act("press", {"key": "tab"})
        self.assertEqual((self.mac.own.sent, self.keys()), ([], ["tab"]))

    def test_a_key_that_isnt_listed_goes_through_peekaboo(self):
        self.assertIsNone(tv.OwnInput.chord("cmd+volumeup"))
        self.mac._keys(["press", "f19"])
        self.assertEqual((self.mac.own.sent, self.keys()), ([], ["f19"]))


class TheEventsThemselves(unittest.TestCase):
    CMD, SHIFT = 0x100000, 0x20000

    def test_the_modifiers_go_down_first_and_all_come_up_again(self):
        self.assertEqual(tv.OwnInput.chord("cmd+shift+t"), [
            (55, True, self.CMD), (56, True, self.CMD | self.SHIFT), (17, True, self.CMD | self.SHIFT),
            (17, False, self.CMD | self.SHIFT), (56, False, self.CMD), (55, False, 0)])
        self.assertEqual(tv.OwnInput.chord("forward_delete"), [(117, True, 0), (117, False, 0)])

    def test_letters_stay_whole(self):
        self.assertEqual(tv.OwnInput.letters("n\u00e9 \U0001f44d\U0001f3fda\u0301\n"),
                         ["n", "\u00e9", " ", "\U0001f44d\U0001f3fd", "a\u0301", "\n"])
        text = "\u200d plain \U0001f468\u200d\U0001f469\u200d\U0001f467 text\ttab"
        self.assertEqual("".join(tv.OwnInput.letters(text)), text)

    def test_no_test_and_no_checkout_gets_one(self):
        self.assertIsNone(tv.OwnInput.for_this_copy())
        with mock.patch.object(tv, "RUN_AS_PROGRAM", True):
            self.assertIsNone(tv.OwnInput.for_this_copy())           # python3 lurch.py from a folder

    @unittest.skipUnless(sys.platform == "darwin", "needs macOS")
    def test_what_would_be_typed(self):
        """Real events, read and thrown away instead of sent."""
        own, out = tv.OwnInput(), []
        c, get = own.c, own.cg.CGEventGetIntegerValueField
        get.restype, get.argtypes = c.c_int64, [c.c_void_p, c.c_uint32]

        def keep(event):
            count, text = c.c_ulong(), (c.c_uint16 * 20)()
            own.cg.CGEventKeyboardGetUnicodeString(event, 20, c.byref(count), text)
            out.append((get(event, 9), bytes(text)[:2 * count.value].decode("utf-16-le")))
            own.cf.CFRelease(event)
        with mock.patch.object(own, "_post", keep), mock.patch.object(tv.time, "sleep"):
            own.write("Oat, n\u00e9 \U0001f44d?\n")
        self.assertEqual("".join(text for _, text in out[:-2][::2]), "Oat, n\u00e9 \U0001f44d?")
        self.assertEqual([key for key, _ in out[-2:]], [36, 36])


if __name__ == "__main__":
    unittest.main()
