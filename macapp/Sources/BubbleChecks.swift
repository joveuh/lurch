// The self-test's checks of the bubble's window: where it sits, how it is dragged, and that screenshots show it.
// The windows here are never put on screen, and the mouse presses are made up and go only to them.
import Cocoa

enum BubbleChecks {
    static func run(in home: URL, check: (Bool, String, String) -> Void) {
        NSApplication.shared.setActivationPolicy(.prohibited)       // no Dock icon while the self-test runs
        rules(check)
        window(in: home, check)
    }

    // -- the rules for the frame, on made-up screens

    private static func rules(_ check: (Bool, String, String) -> Void) {
        let left = BubblePosition.Screen(whole: NSRect(x: 0, y: 0, width: 1440, height: 900),
                                         usable: NSRect(x: 0, y: 70, width: 1440, height: 800))
        let right = BubblePosition.Screen(whole: NSRect(x: 1440, y: 0, width: 1920, height: 1080),
                                          usable: NSRect(x: 1440, y: 0, width: 1920, height: 1050))
        let small = NSSize(width: 200, height: 60), big = NSSize(width: 360, height: 300)
        func frame(_ anchor: NSPoint?, _ size: NSSize, _ screens: [BubblePosition.Screen]) -> NSRect {
            var position = BubblePosition(folder: nil)
            position.anchor = anchor
            return position.frame(for: size, screens: screens, main: left.usable)
        }
        func expect(_ got: NSRect, _ x: CGFloat, _ y: CGFloat, _ size: NSSize, _ text: String) {
            check(got == NSRect(origin: NSPoint(x: x, y: y), size: size), text, "it is at \(got)")
        }
        let both = [left, right]
        expect(frame(nil, small, both), 620, 810, small, "a bubble that was never dragged is at the top centre of the screen")
        let point = NSPoint(x: 2000, y: 700)
        expect(frame(point, small, both), 1900, 640, small, "a dragged bubble hangs from the point it was dragged to")
        expect(frame(point, big, both), 1820, 400, big, "it keeps that point when it grows")
        expect(frame(NSPoint(x: 1430, y: 100), big, both), 1080, 70, big, "near a corner it moves just enough to stay fully on that screen")
        expect(frame(point, small, [left]), 620, 810, small, "a point on a screen that is gone gives way to the top centre")
        let tall = frame(nil, NSSize(width: 360, height: 2000), both)
        check(tall.height == 560 && tall.maxY == left.usable.maxY, "a very long bubble takes at most 70% of the screen's height", "it is \(tall)")
    }

    // -- a real window that is never shown

    private static func window(in home: URL, _ check: (Bool, String, String) -> Void) {
        guard let area = NSScreen.main?.visibleFrame, area.width > 900, area.height > 500 else {
            check(false, "there is a screen to measure against", "none of at least 900 by 500 points")
            return
        }
        let folder = home.appendingPathComponent("bubble-check", isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let size = NSSize(width: 324, height: 72)
        var mouse = NSPoint.zero
        func launch() -> BubblePanel {
            let panel = BubblePanel(position: BubblePosition(folder: folder))
            panel.pointer = { mouse }
            panel.workArea = { area }           // the owner may go on to another screen while this runs
            panel.places = BubblePanel.Places(page: [               // the text line, as the page describes it
                "shapes": [[12, 12, 300, 48]], "controls": [[240, 19, 34, 34], [276, 22, 28, 28]],
                "fields": [[30, 26, 202, 20]]])
            panel.wantsKeys = true
            panel.place(size)
            return panel
        }
        /// A press at a place on the page (from its top left), a move by dx and dy on the screen, and the release.
        func drag(_ panel: BubblePanel, from page: NSPoint, by dx: CGFloat, _ dy: CGFloat, clicks: Int = 1) {
            let inWindow = NSPoint(x: page.x, y: panel.frame.height - page.y)
            let start = panel.convertPoint(toScreen: inWindow)
            func send(_ type: NSEvent.EventType) {
                if let event = NSEvent.mouseEvent(with: type, location: inWindow, modifierFlags: [], timestamp: 0,
                                                  windowNumber: panel.windowNumber, context: nil, eventNumber: 0,
                                                  clickCount: clicks, pressure: 1) { panel.sendEvent(event) }
            }
            mouse = start
            send(.leftMouseDown)
            for part in [0.5, 1.0] where dx != 0 || dy != 0 {
                mouse = NSPoint(x: start.x + dx * part, y: start.y + dy * part)
                send(.leftMouseDragged)
            }
            send(.leftMouseUp)
        }
        func top(_ panel: BubblePanel) -> NSPoint { NSPoint(x: panel.frame.midX, y: panel.frame.maxY) }

        let first = launch()
        var clicks = 0
        first.toPage = { if $0.type == .leftMouseDown { clicks += 1 } }
        let start = top(first)
        check(first.sharingType != .none, "the bubble shows in screenshots and recordings", "its window is hidden from them")
        check(!first.canHide, "the bubble stays when Lurch or every other app is hidden", "it goes with them")
        check(start == NSPoint(x: area.midX, y: area.maxY), "the bubble starts at the top centre of this screen", "\(start)")

        let edge = NSPoint(x: 20, y: 36), button = NSPoint(x: 257, y: 36), field = NSPoint(x: 100, y: 36)
        drag(first, from: button, by: -100, -100)
        check(top(first) == start && clicks == 1, "a press on a button goes to the page and never moves the bubble",
              "\(top(first)), \(clicks) clicks")
        drag(first, from: edge, by: 2, -1)
        check(top(first) == start, "a click that shakes by 2 points doesn't move it", "\(top(first))")
        drag(first, from: edge, by: -150, -200)
        let moved = NSPoint(x: start.x - 150, y: start.y - 200)
        check(top(first) == moved, "dragging its edge moves the whole bubble with the pointer", "\(top(first)), not \(moved)")
        drag(first, from: field, by: 40, 20)
        let again = NSPoint(x: moved.x + 40, y: moved.y + 20)
        check(top(first) == again, "dragging the empty text field moves it too", "\(top(first)), not \(again)")
        check(clicks == 1, "the page never hears of a drag, so it selects nothing and asks for no keyboard", "\(clicks) clicks")
        drag(first, from: field, by: 0, 0)
        check(clicks == 2 && top(first) == again, "a click on the text field still reaches the page", "\(clicks) clicks")

        let second = launch()
        check(top(second) == again, "the bubble is where it was put after the app starts again", "\(top(second)), not \(again)")
        second.place(NSSize(width: 344, height: 260))
        check(top(second) == again, "its top centre stays put when it grows", "\(top(second))")
        second.place(size)
        for (panel, place) in [(first, "where it was dragged"), (launch(), "after a new start")] {
            let home = panel.frame
            panel.aside = true
            panel.place(size)
            check(!panel.frame.intersects(home) && area.contains(panel.frame), "it steps aside for a click \(place), and stays on the screen",
                  "\(panel.frame), from \(home)")
            panel.aside = false
            panel.place(size)
            check(panel.frame == home, "and it comes back \(place)", "\(panel.frame), not \(home)")
        }
        drag(second, from: edge, by: 9000, 9000)
        check(area.contains(second.frame.insetBy(dx: 1, dy: 1)) || NSScreen.screens.count > 1,
              "it can't be dragged off the screen", "\(second.frame)")
        drag(second, from: edge, by: 0, 0, clicks: 2)
        check(top(second) == start && top(launch()) == start, "a double-click puts it back at the top centre, for the next start too",
              "\(top(second))")
        drag(second, from: edge, by: -150, -200)
        NotificationCenter.default.post(name: Notification.Name("LurchResetBubblePosition"), object: nil)
        check(top(second) == start && top(launch()) == start, "the menu's \"Move the Bubble Back to the Top\" message does the same",
              "\(top(second))")
    }
}
