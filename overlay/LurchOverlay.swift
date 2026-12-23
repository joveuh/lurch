// LurchOverlay.swift
// The Lurch bubble: a small window over every app, at the top centre of the screen until it is dragged.
// It shows the page the server serves at /bubble, never takes keyboard focus on its own, sizes itself to
// what the page shows, hides when the page says nothing is to be shown, and opens the page's listening
// when the shortcut is pressed (the shortcut works only while this program runs). The X on the page, or Escape while
// it has the keyboard, hides it. A drag moves it until this program ends, and a double-click puts it back; the desktop
// app (macapp/Sources/BubblePanel.swift) also remembers the place.
//
// Build:  swiftc -O LurchOverlay.swift -o lurch-overlay -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker Info.plist
//         (the Info.plist next to this file holds the line macOS shows when it asks for the microphone)
// Run:    ./lurch-overlay [port] [--shortcut ctrl+option+space]
//         `python3 lurch.py bubble` builds it when needed and starts it with the server.
//
// Built with swiftc 6.4.4 on 2026-12-22. The window, the shortcut and the microphone have not been tried on a real screen.

import Cocoa
import WebKit
import Carbon.HIToolbox

// A panel that becomes the key window only when the page asks for the keyboard (the idle input line).
// A press on 1 of the page's shapes moves the panel and never reaches the page.
final class BubblePanel: NSPanel {
    var wantsKeys = false
    var places: [String: [NSRect]] = [:]        // the page's shapes, controls and empty text fields, from its top left
    private var anchor: NSPoint?                // the top centre it was dragged to
    private var size = NSSize(width: 200, height: 100)
    private var press: (pointer: NSPoint, top: NSPoint, held: NSEvent?, moving: Bool)?
    override var canBecomeKey: Bool { wantsKeys }
    override var canBecomeMain: Bool { false }

    /// Hangs the window from the dragged point, fully on that point's screen, or from the top centre of the main one.
    func place(_ newSize: NSSize? = nil) {
        size = newSize ?? size
        guard let main = NSScreen.main?.visibleFrame else { return }
        var top = NSPoint(x: main.midX, y: main.maxY), area = main
        if let anchor = anchor,
           let screen = NSScreen.screens.first(where: { $0.frame.contains(NSPoint(x: anchor.x, y: anchor.y - 1)) }) {
            (top, area) = (anchor, screen.visibleFrame)
        }
        let w = min(size.width, area.width), h = min(size.height, area.height * 0.7)
        let wanted = NSRect(x: min(max(top.x - w / 2, area.minX), area.maxX - w),
                            y: min(max(top.y - h, area.minY), area.maxY - h), width: w, height: h)
        if frame != wanted { setFrame(wanted, display: true) }
    }

    override func sendEvent(_ event: NSEvent) {
        let point = NSPoint(x: event.locationInWindow.x, y: frame.height - event.locationInWindow.y)
        func on(_ name: String) -> Bool { (places[name] ?? []).contains { $0.contains(point) } }
        let mouse = NSEvent.mouseLocation
        switch event.type {
        case .leftMouseDown:
            press = nil
            guard on("shapes"), !on("controls") else { break }
            let field = on("fields")                            // a click there types, and a press that moves drags
            if event.clickCount == 2, !field {
                anchor = nil
                return place()
            }
            press = (mouse, NSPoint(x: frame.midX, y: frame.maxY), field ? event : nil, false)
            return
        case .leftMouseDragged:
            guard let from = press else { break }
            let dx = mouse.x - from.pointer.x, dy = mouse.y - from.pointer.y
            guard from.moving || hypot(dx, dy) >= 4 else { return }
            press?.moving = true
            anchor = NSPoint(x: from.top.x + dx, y: from.top.y + dy)
            return place()
        case .leftMouseUp:
            guard let from = press else { break }
            press = nil
            if from.moving {
                anchor = NSPoint(x: frame.midX, y: frame.maxY)
            } else if let down = from.held {
                super.sendEvent(down)
                super.sendEvent(event)
            }
            return
        default:
            break
        }
        super.sendEvent(event)
    }
}

let keyCodes: [String: Int] = [
    "space": kVK_Space,
    "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D, "e": kVK_ANSI_E, "f": kVK_ANSI_F,
    "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J, "k": kVK_ANSI_K, "l": kVK_ANSI_L,
    "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O, "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R,
    "s": kVK_ANSI_S, "t": kVK_ANSI_T, "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X,
    "y": kVK_ANSI_Y, "z": kVK_ANSI_Z,
    "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3, "4": kVK_ANSI_4,
    "5": kVK_ANSI_5, "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9,
    "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3, "f4": kVK_F4, "f5": kVK_F5, "f6": kVK_F6,
    "f7": kVK_F7, "f8": kVK_F8, "f9": kVK_F9, "f10": kVK_F10, "f11": kVK_F11, "f12": kVK_F12,
]

// "ctrl+option+space" -> (key code, Carbon modifier mask), or nil when it can't be used.
func parseShortcut(_ text: String) -> (UInt32, UInt32)? {
    let parts = text.lowercased().split(separator: "+").map { String($0).trimmingCharacters(in: .whitespaces) }
    guard parts.count >= 2, let code = keyCodes[parts.last!] else { return nil }
    var mask: UInt32 = 0
    for mod in parts.dropLast() {
        switch mod {
        case "ctrl", "control": mask |= UInt32(controlKey)
        case "option", "opt", "alt": mask |= UInt32(optionKey)
        case "cmd", "command": mask |= UInt32(cmdKey)
        case "shift": mask |= UInt32(shiftKey)
        default: return nil
        }
    }
    return (UInt32(code), mask)
}

var hotKeyAction: (() -> Void)?

final class BubbleController: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private var panel: BubblePanel!
    private var web: WKWebView!
    private var url: URL!
    private var hotKeyRef: EventHotKeyRef?
    private var loaded = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        var port = "51236"
        var shortcut = "ctrl+option+space"
        var args = Array(CommandLine.arguments.dropFirst())
        while !args.isEmpty {
            let arg = args.removeFirst()
            if arg == "--shortcut", !args.isEmpty { shortcut = args.removeFirst() } else { port = arg }
        }
        url = URL(string: "http://127.0.0.1:\(port)/bubble")!

        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "lurchSize")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 200, height: 100), configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")      // let the page be see-through around the shapes
        web.autoresizingMask = [.width, .height]

        panel = BubblePanel(contentRect: NSRect(x: 0, y: 0, width: 200, height: 100),
                            styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        panel.level = .floating
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.sharingType = .readOnly                        // in the owner's screenshots and recordings, like any other window
        panel.contentView = web

        web.load(URLRequest(url: url))
        registerShortcut(shortcut)
    }

    // The shortcut: Carbon's hot key needs no permission, and works while this program runs.
    private func registerShortcut(_ text: String) {
        guard let (code, mask) = parseShortcut(text) else {
            FileHandle.standardError.write(Data("lurch-overlay: can't use the shortcut \"\(text)\"\n".utf8))
            return
        }
        hotKeyAction = { [weak self] in self?.shortcutPressed() }
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
            hotKeyAction?()
            return noErr
        }, 1, &spec, nil, nil)
        let id = EventHotKeyID(signature: OSType(0x4C524348), id: 1)           // "LRCH"
        let status = RegisterEventHotKey(code, mask, id, GetApplicationEventTarget(), 0, &hotKeyRef)
        if status != noErr {
            FileHandle.standardError.write(Data("lurch-overlay: macOS refused the shortcut \"\(text)\" (another program may own it)\n".utf8))
        }
    }

    private func shortcutPressed() {
        guard loaded else { return }
        web.evaluateJavaScript("window.lurchHotkey && window.lurchHotkey()", completionHandler: nil)
    }

    // The page says whether anything is to be shown, how big it is, where it can be dragged, and whether it needs the keyboard.
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        let visible = (body["visible"] as? Bool) ?? false
        let width = CGFloat((body["width"] as? NSNumber)?.doubleValue ?? 0)
        let height = CGFloat((body["height"] as? NSNumber)?.doubleValue ?? 0)
        panel.wantsKeys = (body["keys"] as? Bool) ?? false
        for name in ["shapes", "controls", "fields"] {
            panel.places[name] = (body[name] as? [[NSNumber]] ?? []).filter { $0.count == 4 }.map { r in
                NSRect(x: r[0].doubleValue, y: r[1].doubleValue, width: r[2].doubleValue, height: r[3].doubleValue)
            }
        }
        guard visible, width > 0, height > 0 else {
            panel.orderOut(nil)
            return
        }
        panel.place(NSSize(width: width, height: height))
        if panel.isKeyWindow, !panel.wantsKeys { panel.orderOut(nil) }      // typing goes to the app in front again
        panel.orderFrontRegardless()
    }

    // The microphone: only this page, from this Mac's own address, may use it.
    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(origin.host == "127.0.0.1" && type == .microphone ? .grant : .deny)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { loaded = true }

    // If Lurch isn't up yet, try again shortly.
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        loaded = false
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self = self else { return }
            self.web.load(URLRequest(url: self.url))
        }
    }
}

let app = NSApplication.shared
let controller = BubbleController()
app.delegate = controller
app.setActivationPolicy(.accessory)                          // no Dock icon, never the active app
app.run()
