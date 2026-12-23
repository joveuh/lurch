// About <name>: the icon, the name, the version, what the app does and its license. The version and the license
// line come from the bundle's Info.plist.
import SwiftUI

struct AboutView: View {
    let app: String
    let icon: NSImage
    let version: String
    let license: String
    let homepage: URL?

    var body: some View {
        VStack(spacing: 0) {
            Image(nsImage: icon).resizable().interpolation(.high).frame(width: 112, height: 112).accessibilityHidden(true)
            Text(app).font(.system(size: 22, weight: .semibold)).padding(.top, 10)
            Text("Version \(version)").font(.system(size: 12)).foregroundStyle(Color.quiet).padding(.top, 2).textSelection(.enabled)
            Text("Say what you want done, and \(app) does it on your Mac.")
                .font(.system(size: 13)).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                .padding(.top, 14)
            if let homepage = homepage {
                Link("Project page", destination: homepage).font(.system(size: 13)).padding(.top, 10)
            }
            Text(license).font(.system(size: 12)).foregroundStyle(Color.quiet).multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true).padding(.top, 14).textSelection(.enabled)
        }
        .padding(.horizontal, 32).padding(.top, 14).padding(.bottom, 28)
        .frame(width: 320)
        .background(Color(nsColor: .windowBackgroundColor))
    }
}

final class AboutWindow {
    private let window: NSWindow

    static func text(_ key: String) -> String { Bundle.main.object(forInfoDictionaryKey: key) as? String ?? "not known" }

    static func make(_ identity: Identity, icon: NSImage, kind: NSWindow.Type = NSWindow.self) -> NSWindow {
        let app = identity.name
        let view = NSHostingView(rootView: AboutView(
            app: app, icon: icon, version: text("CFBundleShortVersionString"), license: text("NSHumanReadableCopyright"),
            homepage: identity.homepage.flatMap(URL.init(string:))))
        let window = kind.init(contentRect: NSRect(origin: .zero, size: view.fittingSize), styleMask: [.titled, .closable],
                              backing: .buffered, defer: true)
        window.title = "About \(app)"
        window.contentView = view
        window.isReleasedWhenClosed = false
        return window
    }

    init(_ identity: Identity) { window = AboutWindow.make(identity, icon: NSApp.applicationIconImage) }

    func show() {
        if !window.isVisible { window.center() }
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }
}
