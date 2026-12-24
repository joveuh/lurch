// The bubble: a small window over every app, at the top centre of the screen until its owner drags it elsewhere.
// It shows the page the server serves at /bubble, never takes keyboard focus on its own, sizes itself to
// what the page shows, and hides when the page says nothing is to be shown. BubblePanel.swift is its window.
import Cocoa
import WebKit

/// The microphone: only a page from this Mac's own address may use it.
func microphoneDecision(_ origin: WKSecurityOrigin, _ type: WKMediaCaptureType) -> WKPermissionDecision {
    origin.host == "127.0.0.1" && type == .microphone ? .grant : .deny
}

final class BubbleController: NSObject, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private let panel: BubblePanel
    private let web: WKWebView
    private let url: URL
    private var active = false
    private var loaded = false
    private var wantsOpen = false        // the owner opened the app: show the bubble and give it the keyboard

    init(port: Int) {
        url = URL(string: "http://127.0.0.1:\(port)/bubble")!
        let config = WKWebViewConfiguration()
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 200, height: 100), configuration: config)
        panel = BubblePanel(position: BubblePosition(folder: (try? Identity.load())?.home))
        super.init()
        config.userContentController.add(self, name: "lurchSize")
        config.userContentController.add(self, name: "lurch")
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")      // let the page be see-through around the shapes
        web.autoresizingMask = [.width, .height]

        panel.contentView = web
        panel.followPointer(over: web)
    }

    func start() {
        active = true
        loaded = false
        web.load(URLRequest(url: url))
    }

    func stop() {
        active = false
        loaded = false
        web.load(URLRequest(url: URL(string: "about:blank")!))      // the old page lets go of the microphone
        panel.orderOut(nil)
    }

    func shortcutPressed() {
        guard loaded else { return }
        web.evaluateJavaScript("window.lurchHotkey && window.lurchHotkey()", completionHandler: nil)
    }

    /// Shows the bubble with its text line ready, as soon as the page is there. The microphone stays off.
    func open() {
        wantsOpen = true
        if loaded { showPage() }
    }

    private func showPage() {
        web.evaluateJavaScript("window.lurchOpen && window.lurchOpen()", completionHandler: nil)
    }

    // The page says whether anything is to be shown, how big it is, where it can be dragged, and whether it needs
    // the keyboard. Its other message asks for the window that sets up the macOS permissions.
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard active, let body = message.body as? [String: Any] else { return }
        if message.name == "lurch" {
            if body["action"] as? String == "openSetup" {
                NotificationCenter.default.post(name: Notification.Name("LurchOpenSetup"), object: nil)
            }
            return
        }
        let visible = (body["visible"] as? Bool) ?? false
        let width = CGFloat((body["width"] as? NSNumber)?.doubleValue ?? 0)
        let height = CGFloat((body["height"] as? NSNumber)?.doubleValue ?? 0)
        panel.wantsKeys = (body["keys"] as? Bool) ?? false
        panel.aside = (body["aside"] as? Bool) ?? false
        panel.hear(BubbleWish(page: body["place"] as? [String: Any] ?? [:]))
        panel.places = BubblePanel.Places(page: body)
        guard visible, width > 0, height > 0 else {
            panel.orderOut(nil)
            return
        }
        panel.place(NSSize(width: width, height: height))
        if panel.isKeyWindow, !panel.wantsKeys { panel.orderOut(nil) }      // typing goes to the app in front again
        panel.orderFrontRegardless()
        if wantsOpen, panel.wantsKeys {
            wantsOpen = false
            panel.makeKey()
            panel.makeFirstResponder(web)
        }
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(microphoneDecision(origin, type))
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loaded = active && webView.url?.path == url.path
        if loaded, wantsOpen { showPage() }
    }

    // If the page isn't there yet, try again shortly.
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        loaded = false
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self = self, self.active, !self.loaded else { return }
            self.web.load(URLRequest(url: self.url))
        }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        if active { start() }
    }
}
