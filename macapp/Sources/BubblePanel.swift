// The bubble's window. It becomes the key window only when the page asks for the keyboard (a text field to type
// in), and it moves when a press on 1 of its shapes moves. Such a press never reaches the page and never takes
// the keyboard from the app in front, so nothing is clicked, selected or focused by a drag.
import Cocoa

final class BubblePanel: NSPanel {
    /// Where things are on the page, from its top left corner.
    struct Places {
        var shapes: [NSRect] = []       // what is drawn: a press here drags
        var controls: [NSRect] = []     // buttons, and text fields with text in them: a press here is for the page
        var fields: [NSRect] = []       // empty text fields: a click types, and a press that moves drags

        init() {}

        /// From the page's message, where each place is [left, top, width, height].
        init(page: [String: Any]) {
            func rects(_ name: String) -> [NSRect] {
                (page[name] as? [[NSNumber]] ?? []).filter { $0.count == 4 }.map { r in
                    NSRect(x: r[0].doubleValue, y: r[1].doubleValue, width: r[2].doubleValue, height: r[3].doubleValue)
                }
            }
            (shapes, controls, fields) = (rects("shapes"), rects("controls"), rects("fields"))
        }
    }

    private enum Part { case nothing, shape, control, field }
    private struct Press {
        let pointer: NSPoint            // on the screen, when the button went down
        let top: NSPoint                // the bubble's top centre at that moment
        let held: NSEvent?              // a press on an empty text field, kept until it is known to be a click
        var moving = false
    }

    var wantsKeys = false
    var aside = false       // next to where it belongs, while Lurch clicks on something under it
    private(set) var placing = BubblePlacing()      // and where a running task has it for now
    var places = Places()
    var pointer = { NSEvent.mouseLocation }     // the self-test moves a pointer of its own,
    var toPage: ((NSEvent) -> Void)?            // and counts what would reach the page
    var workArea = { NSScreen.main?.visibleFrame }     // of the screen the owner works on, which the self-test pins
    private(set) var position: BubblePosition
    private var press: Press?
    private var size = NSSize(width: 200, height: 100)

    override var canBecomeKey: Bool { wantsKeys }
    override var canBecomeMain: Bool { false }

    init(position: BubblePosition) {
        self.position = position
        super.init(contentRect: NSRect(origin: .zero, size: size), styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered, defer: false)
        level = .floating
        isFloatingPanel = true
        hidesOnDeactivate = false
        canHide = false                         // "Hide Others" must never hide that the microphone is on
        becomesKeyOnlyIfNeeded = true
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        isReleasedWhenClosed = false
        sharingType = .readOnly                 // in the owner's screenshots and recordings, like any other window

        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(putBack), name: Notification.Name("LurchResetBubblePosition"), object: nil)
        center.addObserver(self, selector: #selector(screensChanged),
                           name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    // -- where it is

    /// Gives the window this size (or keeps the one it has) and puts it where it belongs.
    func place(_ newSize: NSSize? = nil) {
        size = newSize ?? size
        guard let main = workArea() else { return }
        let screens = NSScreen.screens.map { BubblePosition.Screen(whole: $0.frame, usable: $0.visibleFrame) }
        var wanted = position.frame(for: size, screens: screens, main: main)
        let top = NSScreen.screens.first?.frame.maxY ?? main.maxY
        if press?.moving != true {      // a drag follows the pointer, whatever a task wants
            wanted = placing.frame(home: wanted, screens: screens, top: top)
        }
        if aside {          // it stays on the screen: macOS can suspend a hidden page, and its microphone with it
            let screen = screens.first { $0.whole.contains(NSPoint(x: wanted.midX, y: wanted.midY)) }?.usable ?? main
            wanted.origin.x += wanted.midX > screen.midX ? -wanted.width : wanted.width
            wanted = placing.offSpot(wanted, screens: screens, top: top)      // never onto the spot it moved off
        }
        if frame != wanted { setFrame(wanted, display: true) }
    }

    /// What the server says about where the bubble should be for now.
    func hear(_ wish: BubbleWish) { placing.hear(wish) }

    /// Back to the top centre of the screen, and stay there.
    @objc func putBack() {
        press = nil
        position.anchor = nil
        position.save()
        placing.dragged()
        place()
    }

    @objc private func screensChanged() { place() }

    private var topCentre: NSPoint { NSPoint(x: frame.midX, y: frame.maxY) }

    // -- dragging

    private func part(at point: NSPoint) -> Part {
        let onPage = NSPoint(x: point.x, y: frame.height - point.y)
        func hit(_ rects: [NSRect]) -> Bool { rects.contains { $0.contains(onPage) } }
        if hit(places.controls) { return .control }
        if hit(places.fields) { return .field }
        return hit(places.shapes) ? .shape : .nothing
    }

    override func sendEvent(_ event: NSEvent) {
        switch event.type {
        case .leftMouseDown:
            press = nil
            let part = self.part(at: event.locationInWindow)
            guard part == .shape || part == .field else { break }
            if part == .shape, event.clickCount == 2 { return putBack() }
            press = Press(pointer: pointer(), top: topCentre, held: part == .field ? event : nil)
            return
        case .leftMouseDragged:
            guard var press = press else { break }
            let now = pointer()
            let dx = now.x - press.pointer.x, dy = now.y - press.pointer.y
            guard press.moving || hypot(dx, dy) >= 4 else { return }        // a click with a small shake stays a click
            press.moving = true
            self.press = press
            placing.dragged()
            position.anchor = NSPoint(x: press.top.x + dx, y: press.top.y + dy)
            place()
            NSCursor.closedHand.set()
            return
        case .leftMouseUp:
            guard let press = press else { break }
            self.press = nil
            if press.moving {
                position.anchor = topCentre                     // where it stopped, not where the pointer went
                position.save()
                NSCursor.openHand.set()
            } else if let down = press.held {
                pass(down)
                pass(event)
            }
            return
        default:
            break
        }
        pass(event)
    }

    private func pass(_ event: NSEvent) {
        if let toPage = toPage { toPage(event) } else { super.sendEvent(event) }
    }

    // -- the pointer: an open hand over what can be dragged

    /// WebKit sets the page's own pointer shapes only while the window has the keyboard, which the bubble rarely has.
    func followPointer(over view: NSView) {
        view.addTrackingArea(NSTrackingArea(rect: .zero, options: [.activeAlways, .mouseMoved, .mouseEnteredAndExited, .inVisibleRect],
                                            owner: self, userInfo: nil))
        // macOS ignores the pointer shape of an app that isn't in front unless the app asks. The call has no public
        // name, so it is looked up, and without it only the shape is lost.
        typealias Connection = @convention(c) () -> Int32
        typealias SetProperty = @convention(c) (Int32, Int32, CFString, CFTypeRef) -> Int32
        let everywhere = UnsafeMutableRawPointer(bitPattern: -2)            // RTLD_DEFAULT
        guard let first = dlsym(everywhere, "_CGSDefaultConnection"),
              let second = dlsym(everywhere, "CGSSetConnectionProperty") else { return }
        let mine = unsafeBitCast(first, to: Connection.self)()
        _ = unsafeBitCast(second, to: SetProperty.self)(mine, mine, "SetsCursorInBackground" as CFString, kCFBooleanTrue)
    }

    override func mouseMoved(with event: NSEvent) {
        guard press == nil else { return }
        switch part(at: event.locationInWindow) {
        case .shape: NSCursor.openHand.set()
        case .field: NSCursor.iBeam.set()
        case .control, .nothing: NSCursor.arrow.set()
        }
    }

    override func mouseExited(with event: NSEvent) {
        if press == nil { NSCursor.arrow.set() }
    }
}
