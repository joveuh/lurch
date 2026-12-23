// The settings window: a normal window around the server's own settings page.
import Cocoa
import WebKit

/// The empty strip along the top of the window. A web view keeps the mouse to itself, so without this the window
/// could not be dragged by its title bar, which the page runs up under.
private final class DragStrip: NSView {
    static let height: CGFloat = 52         // as tall as the page's own header, so it covers no control

    override func mouseDown(with event: NSEvent) {
        guard event.clickCount == 2 else { window?.performDrag(with: event); return }
        switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") {      // the owner's choice for every title bar
        case "Minimize": window?.performMiniaturize(nil)
        case "None": break
        default: window?.performZoom(nil)
        }
    }
}

final class SettingsWindow: NSObject, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private let window: NSWindow
    private let web: WKWebView
    private let url: URL
    private var capturing = false       // the page's shortcut field is waiting for keys
    private var loaded = false

    /// True while keys must reach the page and not the app's shortcut.
    var onCapture: ((Bool) -> Void)?
    var onSetShortcut: ((String) -> Void)?

    init(name: String, port: Int) {
        url = URL(string: "http://127.0.0.1:\(port)/")!
        let config = WKWebViewConfiguration()
        config.preferences.tabFocusesLinks = true           // Tab reaches every button and pop-up, not only text boxes
        let size = NSRect(x: 0, y: 0, width: 760, height: 560)
        web = WKWebView(frame: size, configuration: config)
        window = NSWindow(contentRect: size,
                          styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                          backing: .buffered, defer: false)
        super.init()
        config.userContentController.add(self, name: "voiceApp")
        config.userContentController.add(self, name: "lurch")
        web.navigationDelegate = self
        web.uiDelegate = self
        window.title = "\(name) Settings"
        window.titleVisibility = .hidden                    // the page shows it at the top of its sidebar
        window.titlebarAppearsTransparent = true
        window.titlebarSeparatorStyle = .none
        window.toolbar = NSToolbar()                        // empty: it gives the close button room, as in System Settings
        window.toolbarStyle = .unified
        let content = NSView(frame: size)
        let strip = DragStrip(frame: NSRect(x: 0, y: size.height - DragStrip.height, width: size.width, height: DragStrip.height))
        web.autoresizingMask = [.width, .height]
        strip.autoresizingMask = [.width, .minYMargin]
        content.addSubview(web)
        content.addSubview(strip)
        window.contentView = content
        web.underPageBackgroundColor = .windowBackgroundColor
        window.contentMinSize = NSSize(width: 680, height: 480)
        window.isReleasedWhenClosed = false
        window.delegate = self
        if !window.setFrameUsingName("Settings") { window.center() }
        window.setFrameAutosaveName("Settings")             // where it was put and how big it was made
    }

    func show() {
        if !loaded { reload() }
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }

    func reload() {
        web.load(URLRequest(url: url))
    }

    /// After the server started again: a page from before it holds nothing worth keeping.
    func serverStarted() {
        if loaded || window.isVisible { reload() }
    }

    func answerShortcut(ok: Bool, shortcut: String, reason: String?) {
        var answer: [String: Any] = ["ok": ok, "shortcut": shortcut]
        if let reason = reason { answer["reason"] = reason }
        guard let data = try? JSONSerialization.data(withJSONObject: answer) else { return }
        let json = String(decoding: data, as: UTF8.self)
        web.evaluateJavaScript("window.voiceAppShortcutResult && window.voiceAppShortcutResult(\(json))",
                               completionHandler: nil)
    }

    // -- messages from the page

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let origin = message.frameInfo.securityOrigin
        guard message.frameInfo.isMainFrame, origin.host == "127.0.0.1", origin.port == url.port,
              let body = message.body as? [String: Any] else { return }
        if message.name == "lurch" {
            if body["action"] as? String == "openSetup" {
                NotificationCenter.default.post(name: Notification.Name("LurchOpenSetup"), object: nil)
            }
            return
        }
        switch body["type"] as? String {
        case "captureShortcut": setCapturing((body["on"] as? Bool) ?? false)
        case "setShortcut": onSetShortcut?((body["shortcut"] as? String) ?? "")
        default: break
        }
    }

    // The shortcut comes back whenever the page can't be waiting for keys: another window is in front,
    // this one closed, or the page loaded again.
    private func setCapturing(_ on: Bool) {
        capturing = on
        onCapture?(on && window.isKeyWindow)
    }

    func windowDidBecomeKey(_ notification: Notification) { if capturing { onCapture?(true) } }
    func windowDidResignKey(_ notification: Notification) { if capturing { onCapture?(false) } }
    func windowWillClose(_ notification: Notification) { setCapturing(false) }

    // -- the page

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) { setCapturing(false) }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { loaded = true }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        loaded = false
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        setCapturing(false)
        loaded = false
        if window.isVisible { reload() }
    }

    // Links to other sites open in the default browser, never in this window.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let target = action.request.url else { return decisionHandler(.cancel) }
        if target.scheme == "http", target.host == "127.0.0.1", target.port == url.port { return decisionHandler(.allow) }
        if target.absoluteString == "about:blank" { return decisionHandler(.allow) }
        decisionHandler(.cancel)
        let outside = ["http", "https", "mailto", "x-apple.systempreferences"]
        if action.navigationType == .linkActivated || action.targetFrame == nil,
           outside.contains(target.scheme?.lowercased() ?? "") {
            NSWorkspace.shared.open(target)
        }
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        webView.load(action.request)       // only this server's own pages get this far
        return nil
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(microphoneDecision(origin, type))
    }

    // Without these 2, a page's alert() and confirm() do nothing in a web view.
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }
}
