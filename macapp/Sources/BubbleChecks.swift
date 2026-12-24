// The self-test's checks of the bubble's window: where it sits, how it is dragged, and that screenshots show it.
// The windows here are never put on screen, and the mouse presses are made up and go only to them.
import Cocoa

enum BubbleChecks {
    static func run(in home: URL, check: (Bool, String, String) -> Void) {
        NSApplication.shared.setActivationPolicy(.prohibited)       // no Dock icon while the self-test runs
        rules(check)
        placing(check)
        window(in: home, check)
    }

    // -- where a running task has the bubble, on made-up screens

    private static func placing(_ check: (Bool, String, String) -> Void) {
        let main = BubblePosition.Screen(whole: NSRect(x: 0, y: 0, width: 1920, height: 1080),
                                         usable: NSRect(x: 0, y: 0, width: 1920, height: 1050))
        let right = BubblePosition.Screen(whole: NSRect(x: 1920, y: 0, width: 1920, height: 1080),
                                          usable: NSRect(x: 1920, y: 0, width: 1920, height: 1050))
        let home = NSRect(x: 780, y: 930, width: 360, height: 120)        // the top centre of the main screen
        let far = NSRect(x: 2724, y: 918, width: 360, height: 120)        // a place on the right hand screen
        var placing = BubblePlacing()
        func hear(_ task: String, avoid: [Double] = [], window: [Double] = [], beside: Bool = false,
                  from place: NSRect? = nil) -> NSRect {
            var wish = BubbleWish()
            (wish.task, wish.avoid, wish.window, wish.beside) = (task, avoid, window, beside)
            placing.hear(wish)
            return placing.frame(home: place ?? home, screens: [main, right], top: 1080)
        }
        // a spot as windows and clicks count it, from the top left of the main screen, as AppKit counts it
        func spot(_ r: [Double]) -> NSRect { NSRect(x: r[0], y: 1080 - r[1] - r[3], width: r[2], height: r[3]) }

        let free = hear("a")
        check(free == home, "it stays at its owner's place while a task has no spot to act on", "\(free)")
        let elsewhere = hear("a", avoid: [100, 600, 80, 30])
        check(elsewhere == home, "and while it isn't over the spot", "\(elsewhere)")
        let search: [Double] = [1040, 60, 90, 36]          // a search button under the bubble
        let moved = hear("a", avoid: search)
        check(!moved.intersects(spot(search)) && main.usable.contains(moved) && moved != home,
              "it moves off the spot Lurch is about to act on, and stays on that screen", "\(moved)")
        check(moved.minX == home.minX || moved.minY == home.minY, "by sliding to the nearest free edge", "\(moved)")
        let kept = hear("a", avoid: [100, 600, 80, 30])
        check(kept == moved, "it stays there for the next step, and doesn't jump back", "\(kept)")
        let under: [Double] = [Double(moved.midX), Double(1080 - moved.midY), 20, 20]
        let again = hear("a", avoid: under)
        check(!again.intersects(spot(under)), "a next spot under it moves it once more", "\(again)")
        let after = hear("", avoid: search)
        check(after == home, "the task ends and it is back at its owner's place", "\(after)")
        let filled = hear("b", avoid: [0, 0, 1920, 1080])
        check(filled == home, "with no free place on the screen it stays where it is", "\(filled)")

        let narrow: [Double] = [0, 30, 1400, 1050], wide: [Double] = [0, 30, 1920, 1050]
        let waiting = hear("c", window: narrow, beside: true, from: far)
        check(main.usable.contains(waiting) && !waiting.intersects(spot(narrow)) && waiting.minX == 1408,
              "a card that waits shows on the screen Lurch works on, beside its window", "\(waiting)")
        let answer = hear("", window: narrow, beside: true, from: far)
        check(answer == waiting, "so does the task's answer", "\(answer)")
        let full = hear("d", window: wide, beside: true, from: far)
        check(main.usable.contains(full) && full.maxX == 1912 && full.minY == 8,
              "a window with no room beside it gets the bubble in the bottom right corner of its screen", "\(full)")
        let there = hear("e", window: [1920, 30, 700, 900], beside: true, from: far)
        check(there == far, "the owner's place holds when it is on that screen and off the window", "\(there)")
        _ = hear("f", window: wide, beside: true, from: far)
        placing.dragged()
        let dragged = hear("f", window: wide, beside: true, from: far)
        check(dragged == far, "dragged while the card waits, it stays where the owner puts it", "\(dragged)")
        let idle = hear("", window: narrow, from: far)
        check(idle == far, "with nothing to show and no task it is at its owner's place", "\(idle)")
        let told = BubbleWish(page: ["task": "a1", "avoid": [1, 2, 3, 4], "window": NSNull(), "beside": true])
        check(told.task == "a1" && told.avoid == [1, 2, 3, 4] && told.window.isEmpty && told.beside
              && BubbleWish(page: [:]) == BubbleWish(), "it reads what the page passes on", "\(told)")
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
        // a step is about to act on what the bubble lies over, on the screen this check runs on
        let third = launch()
        let before = third.frame
        let under = NSRect(x: before.midX - 10, y: before.midY - 10, width: 20, height: 20)
        var wish = BubbleWish()
        wish.task = "a"
        wish.avoid = [Double(under.minX), Double((NSScreen.screens.first?.frame.maxY ?? area.maxY) - under.maxY), 20, 20]
        third.hear(wish)
        third.place(size)
        check(!third.frame.intersects(under), "its window moves off the spot a step is about to act on",
              "\(third.frame), from \(before)")
        third.hear(BubbleWish())
        third.place(size)
        check(third.frame == before, "and comes back when the task ends", "\(third.frame), not \(before)")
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
