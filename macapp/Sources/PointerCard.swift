// The small card beside System Settings that says what to switch on, while the owner looks for it there.
import SwiftUI

/// Where the card goes: right of the System Settings window, else left of it, else over its lower corner.
enum CardPlace {
    enum Side { case right, left, inside }
    static let gap: CGFloat = 10

    static func frame(card: CGSize, beside target: CGRect, on screens: [CGRect]) -> (frame: CGRect, side: Side) {
        func shared(_ screen: CGRect) -> CGFloat {
            let part = screen.intersection(target)
            return part.isNull ? 0 : part.width * part.height
        }
        let screen = screens.max { shared($0) < shared($1) } ?? target
        let wanted = target.maxY - 90 - card.height           // level with the top of the page's list
        let y = min(max(wanted, screen.minY + gap), max(screen.maxY - card.height - gap, screen.minY + gap))
        if target.maxX + gap + card.width <= screen.maxX {
            return (CGRect(origin: CGPoint(x: target.maxX + gap, y: y), size: card), .right)
        }
        if target.minX - gap - card.width >= screen.minX {
            return (CGRect(origin: CGPoint(x: target.minX - gap - card.width, y: y), size: card), .left)
        }
        let x = min(target.maxX, screen.maxX) - card.width - 16
        return (CGRect(origin: CGPoint(x: max(x, screen.minX + gap), y: max(target.minY + 16, screen.minY + gap)), size: card), .inside)
    }

    /// CGWindowList counts from the top of the main screen, AppKit from the bottom.
    static func flipped(_ frame: CGRect, mainHeight: CGFloat) -> CGRect {
        CGRect(x: frame.minX, y: mainHeight - frame.maxY, width: frame.width, height: frame.height)
    }

    /// The main System Settings window in the list macOS gives: the biggest ordinary window of that process.
    static func settingsWindow(in list: [[String: Any]], process: pid_t) -> CGRect? {
        list.compactMap { entry -> CGRect? in
            guard (entry[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == process,
                  (entry[kCGWindowLayer as String] as? NSNumber)?.intValue == 0,
                  let bounds = entry[kCGWindowBounds as String] as? NSDictionary,
                  let frame = CGRect(dictionaryRepresentation: bounds), frame.width > 300, frame.height > 200 else { return nil }
            return frame
        }.max { $0.width * $0.height < $1.width * $1.height }
    }
}

struct PointerCardView: View {
    static let width: CGFloat = 268
    @ObservedObject var model: SetupModel
    let side: CardPlace.Side
    let onClose: () -> Void

    private var permission: Permission { model.flow.step.permission ?? .screen }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top, spacing: 8) {
                if side != .inside {
                    Image(systemName: side == .right ? "arrow.left" : "arrow.right")
                        .font(.system(size: 13, weight: .bold)).foregroundStyle(Color.accentColor).padding(.top, 1)
                        .allowsHitTesting(false)              // a press on the words reaches the drag area behind them
                }
                Text(title).font(.system(size: 13, weight: .semibold)).fixedSize(horizontal: false, vertical: true)
                    .allowsHitTesting(false)
                Spacer(minLength: 0)
                Button(action: onClose) {
                    Image(systemName: "xmark").font(.system(size: 10, weight: .bold)).foregroundStyle(Color.quiet)
                        .frame(width: 20, height: 20).background(Circle().fill(Color.primary.opacity(0.08))).contentShape(Circle())
                }
                .buttonStyle(.plain).accessibilityLabel("Close this card")
            }
            if model.flow.grants[permission] == .off {
                if permission.listTakesApps {
                    HStack(spacing: 12) {
                        DragIcon(icon: model.icon).frame(width: 48, height: 48)
                            .accessibilityLabel("\(model.app)’s icon. Drag it into the list.")
                        Text("Not in the list? Drag this icon into it.").font(.system(size: 13)).foregroundStyle(Color.quiet)
                            .fixedSize(horizontal: false, vertical: true).allowsHitTesting(false)
                    }
                }
            } else {
                Text(restartText)
                    .font(.system(size: 13)).foregroundStyle(Color.quiet).fixedSize(horizontal: false, vertical: true)
                    .allowsHitTesting(false)
                Button("Restart \(model.app)", action: model.onMain)
            }
        }
        .padding(14)
        .frame(width: PointerCardView.width, alignment: .leading)
        .background(DragArea())
        .background(RoundedRectangle(cornerRadius: 12).fill(Color(nsColor: .windowBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Color.primary.opacity(0.16)))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    private var title: String { PointerCardView.title(model) }

    /// It names the page or the list, because System Settings may show another page when the card appears.
    static func title(_ model: SetupModel) -> String {
        let permission = model.flow.step.permission ?? .screen
        if model.flow.grants[permission] == .afterRestart {
            return "\(model.name(permission)) is on after a restart. Now click \(model.copies.isEmpty ? model.quitButton : model.laterButton)."
        }
        return permission == .keys ? "Switch \(model.app) off \(model.place(permission)), then on again."
            : "Switch on \(model.app) \(model.place(permission))."
    }

    private var restartText: String {
        model.copies.isEmpty ? "If you clicked \(model.laterButton), restart \(model.app) here. It comes back to the same step."
            : "Then restart \(model.app) here, which opens this same copy."
    }
}

/// Moves the card when the mouse presses on it and drags.
private struct DragArea: NSViewRepresentable {
    final class Area: NSView {
        override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) }
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    }
    func makeNSView(context: Context) -> Area { Area() }
    func updateNSView(_ view: Area, context: Context) {}
}

/// The app's icon, which can be dragged as the app itself, the way Finder drags it.
struct DragIcon: NSViewRepresentable {
    let icon: NSImage
    var bundle = Bundle.main.bundleURL

    final class Icon: NSImageView, NSDraggingSource {
        var bundle: URL!

        override var mouseDownCanMoveWindow: Bool { false }
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override func resetCursorRects() { addCursorRect(bounds, cursor: .openHand) }
        override func mouseDown(with event: NSEvent) {}
        override func mouseDragged(with event: NSEvent) {
            let item = NSDraggingItem(pasteboardWriter: bundle as NSURL)
            item.setDraggingFrame(bounds, contents: image)
            beginDraggingSession(with: [item], event: event, source: self)
        }
        func draggingSession(_ session: NSDraggingSession, sourceOperationMaskFor context: NSDraggingContext) -> NSDragOperation {
            context == .outsideApplication ? [.copy, .link, .generic] : []
        }
    }

    func makeNSView(context: Context) -> Icon {
        let view = Icon()
        view.image = icon
        view.imageScaling = .scaleProportionallyUpOrDown
        view.bundle = bundle
        view.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        view.setContentCompressionResistancePriority(.defaultLow, for: .vertical)
        return view
    }
    func updateNSView(_ view: Icon, context: Context) {}
}

/// Shows the card, follows the System Settings window, and takes the card away when that window goes.
final class PointerCard {
    private static let systemSettings = "com.apple.systempreferences"
    private let model: SetupModel
    private let panel: NSPanel
    private var timer: Timer?
    private var seen = false                // System Settings has been in front since the card was asked for
    private var side = CardPlace.Side.right
    private var placed = NSPoint.zero       // where the card was last put by this class
    private var moved: NSPoint?             // how far the owner dragged it from that place

    init(model: SetupModel) {
        self.model = model
        panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: PointerCardView.width, height: 120),
                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
        panel.level = .floating
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.isReleasedWhenClosed = false
        panel.title = "\(model.app): what to switch on"
        fill()
    }

    private func fill() {
        panel.contentView = NSHostingView(rootView: PointerCardView(
            model: model, side: side, onClose: { [weak self] in self?.hide() }))
    }

    func show() {
        seen = false
        moved = nil
        timer?.invalidate()
        let timer = Timer(timeInterval: 0.15, repeats: true) { [weak self] _ in self?.follow() }
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
    }

    func hide() {
        timer?.invalidate()
        timer = nil
        panel.orderOut(nil)
    }

    private func follow() {
        guard let process = NSRunningApplication.runningApplications(withBundleIdentifier: PointerCard.systemSettings)
            .first?.processIdentifier else {
            panel.orderOut(nil)
            if seen { hide() }              // it was in front and has quit. Before that, macOS's own message may still open it.
            return
        }
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
            as? [[String: Any]] ?? []
        guard let window = CardPlace.settingsWindow(in: list, process: process) else { return panel.orderOut(nil) }
        // Until System Settings comes to the front, macOS's message may be showing, and the card must not cover it.
        let front = NSWorkspace.shared.frontmostApplication
        if front?.processIdentifier == process { seen = true }
        guard seen else { return panel.orderOut(nil) }
        // Another app in front means the owner went to do something else: the card waits out of sight.
        if let front = front, front.activationPolicy == .regular,
           front.processIdentifier != process, front.processIdentifier != ProcessInfo.processInfo.processIdentifier {
            panel.orderOut(nil)
            return
        }
        let height = NSScreen.screens.first?.frame.height ?? 0
        let size = panel.contentView?.fittingSize ?? panel.frame.size
        let place = CardPlace.frame(card: size, beside: CardPlace.flipped(window, mainHeight: height),
                                    on: NSScreen.screens.map(\.visibleFrame))
        if panel.isVisible, panel.frame.origin != placed {
            let base = NSPoint(x: placed.x - (moved?.x ?? 0), y: placed.y - (moved?.y ?? 0))
            moved = NSPoint(x: panel.frame.minX - base.x, y: panel.frame.minY - base.y)
            placed = panel.frame.origin
        }
        if place.side != side {
            side = place.side
            fill()
        }
        if NSEvent.pressedMouseButtons != 0, panel.isVisible { return }       // the owner may be dragging it now
        let origin = NSPoint(x: place.frame.minX + (moved?.x ?? 0), y: place.frame.minY + (moved?.y ?? 0))
        let frame = NSRect(origin: origin, size: size)
        if panel.frame != frame { panel.setFrame(frame, display: true) }
        placed = panel.frame.origin
        panel.orderFrontRegardless()
    }
}
