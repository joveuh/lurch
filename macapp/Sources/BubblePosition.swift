// Where the bubble sits: the point its owner dragged its top centre to, kept in bubble-position.json in the
// settings folder, and the frame that follows from it. With no such point it is at the top centre of the screen.
// While Lurch works it can sit elsewhere for a time (BubblePlacing), and that never changes the point.
import Cocoa

struct BubblePosition {
    struct Screen {
        let whole: NSRect           // with the menu bar and the Dock
        let usable: NSRect          // without them
    }

    /// The bubble's top centre, in screen points from the bottom left of the first screen.
    var anchor: NSPoint?
    private let file: URL?

    init(folder: URL?) {
        file = folder?.appendingPathComponent("bubble-position.json")
        guard let file = file, let data = try? Data(contentsOf: file),
              let saved = try? JSONDecoder().decode([String: Double].self, from: data),
              let x = saved["x"], let y = saved["y"] else { return }
        anchor = NSPoint(x: x, y: y)
    }

    /// Writes the point down, or forgets it when there is none.
    func save() {
        guard let file = file else { return }
        guard let anchor = anchor else {
            try? FileManager.default.removeItem(at: file)
            return
        }
        let data = try? JSONEncoder().encode(["x": Double(anchor.x), "y": Double(anchor.y)])
        try? data?.write(to: file, options: .atomic)
    }

    /// The frame for a bubble of this size: under the point, moved as little as it takes to be fully on that
    /// point's screen. A point on none of the screens is passed over for the top centre of `main`.
    func frame(for size: NSSize, screens: [Screen], main: NSRect) -> NSRect {
        var top = NSPoint(x: main.midX, y: main.maxY)
        var area = main
        // 1 point lower, because the top edge of a screen belongs to the screen above it
        if let anchor = anchor,
           let screen = screens.first(where: { $0.whole.contains(NSPoint(x: anchor.x, y: anchor.y - 1)) }) {
            (top, area) = (anchor, screen.usable)
        }
        let width = min(size.width, area.width), height = min(size.height, area.height * 0.7)
        let x = min(max(top.x - width / 2, area.minX), area.maxX - width)
        let y = min(max(top.y - height, area.minY), area.maxY - height)
        return NSRect(x: x, y: y, width: width, height: height)
    }
}

/// What the server knows about where the bubble should be for now. The rectangles are [left, top, width, height] in
/// points from the top left of the main screen, as windows and clicks are.
struct BubbleWish: Equatable {
    var task = ""                   // the task that is running, when one is
    var avoid: [Double] = []        // the spot the step about to run acts on
    var window: [Double] = []       // the window Lurch works in
    var beside = false              // a card waits for the owner, or the answer of the task shows

    init() {}

    init(page: [String: Any]) {
        func numbers(_ name: String) -> [Double] {
            let found = (page[name] as? [NSNumber] ?? []).map { $0.doubleValue }
            return found.count == 4 ? found : []
        }
        (task, avoid, window) = (page["task"] as? String ?? "", numbers("avoid"), numbers("window"))
        beside = page["beside"] as? Bool ?? false
    }
}

/// Moves the bubble away from the owner's place for as long as a task needs it, and no longer.
struct BubblePlacing {
    static let gap: CGFloat = 8

    private(set) var wish = BubbleWish()
    private var detour: NSPoint?    // the top centre it moved to, to be clear of a step's spot
    private var held = false        // the owner dragged it meanwhile, so it isn't put beside the window again

    mutating func hear(_ next: BubbleWish) {
        if next.task != wish.task || next.beside != wish.beside { (detour, held) = (nil, false) }
        wish = next
    }

    mutating func dragged() { (detour, held) = (nil, true) }

    /// The frame to show, when `home` is the frame at the owner's place. `top` is the height of the main screen.
    mutating func frame(home: NSRect, screens: [BubblePosition.Screen], top: CGFloat) -> NSRect {
        var frame = home
        if wish.beside, !held, let window = Self.rect(wish.window, top) {
            frame = Self.beside(home, window: window, screens: screens)
        }
        if let point = detour, let area = screens.first(where: { $0.whole.contains(NSPoint(x: point.x, y: point.y - 1)) })?.usable {
            frame = Self.inside(NSRect(x: point.x - home.width / 2, y: point.y - home.height, width: home.width,
                                       height: home.height), area)
        }
        let clear = offSpot(frame, screens: screens, top: top)
        if clear != frame { (frame, detour) = (clear, NSPoint(x: clear.midX, y: clear.maxY)) }
        return frame
    }

    /// The frame moved off the spot the step about to run acts on, when a task runs and it lies over that.
    func offSpot(_ frame: NSRect, screens: [BubblePosition.Screen], top: CGFloat) -> NSRect {
        guard !wish.task.isEmpty, let spot = Self.rect(wish.avoid, top),
              let area = screens.first(where: { $0.whole.contains(NSPoint(x: frame.midX, y: frame.midY)) })?.usable
        else { return frame }
        return Self.clear(frame, of: spot.insetBy(dx: -Self.gap, dy: -Self.gap), in: area)
    }

    /// A rectangle as windows and clicks count it, from the top left of the main screen, as AppKit counts it.
    private static func rect(_ r: [Double], _ top: CGFloat) -> NSRect? {
        r.count == 4 && r[2] > 0 && r[3] > 0 ? NSRect(x: r[0], y: Double(top) - r[1] - r[3], width: r[2], height: r[3]) : nil
    }

    static func inside(_ frame: NSRect, _ area: NSRect) -> NSRect {
        NSRect(x: min(max(frame.minX, area.minX), area.maxX - frame.width),
               y: min(max(frame.minY, area.minY), area.maxY - frame.height), width: frame.width, height: frame.height)
    }

    /// The frame moved as little as it takes to the nearest edge or corner of the screen where it is off the spot.
    static func clear(_ frame: NSRect, of spot: NSRect, in area: NSRect) -> NSRect {
        guard frame.intersects(spot) else { return frame }
        let xs = [frame.minX, area.minX, area.maxX - frame.width], ys = [frame.minY, area.minY, area.maxY - frame.height]
        let free = xs.flatMap { x in ys.map { y in NSRect(x: x, y: y, width: frame.width, height: frame.height) } }
            .filter { !$0.intersects(spot) }
        func far(_ other: NSRect) -> CGFloat { hypot(other.minX - frame.minX, other.minY - frame.minY) }
        return free.min { far($0) < far($1) } ?? frame
    }

    /// On the screen of the window Lurch works in: at the owner's place when that is on this screen and off the
    /// window, else right of, left of, above or below the window where there is room for it. With no room, the
    /// owner's place when it is on this screen, else the bottom right corner.
    static func beside(_ home: NSRect, window: NSRect, screens: [BubblePosition.Screen]) -> NSRect {
        func shared(_ screen: BubblePosition.Screen) -> CGFloat {
            let both = screen.whole.intersection(window)
            return both.isNull ? 0 : both.width * both.height
        }
        guard let screen = screens.max(by: { shared($0) < shared($1) }), shared(screen) > 0 else { return home }
        let area = screen.usable, size = home.size
        let here = area.contains(home)
        if here && !home.intersects(window) { return home }
        let level = max(min(window.maxY, area.maxY) - size.height, area.minY)
        let middle = min(max(window.midX - size.width / 2, area.minX), area.maxX - size.width)
        let places = [NSPoint(x: window.maxX + gap, y: level), NSPoint(x: window.minX - gap - size.width, y: level),
                      NSPoint(x: middle, y: window.maxY + gap), NSPoint(x: middle, y: window.minY - gap - size.height)]
        if let free = places.map({ NSRect(origin: $0, size: size) }).first(where: { area.contains($0) }) { return free }
        return here ? home : NSRect(x: area.maxX - size.width - gap, y: area.minY + gap, width: size.width, height: size.height)
    }
}
