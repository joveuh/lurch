// Where the bubble sits: the point its owner dragged its top centre to, kept in bubble-position.json in the
// settings folder, and the frame that follows from it. With no such point it is at the top centre of the screen.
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
