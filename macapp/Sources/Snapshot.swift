// Draws the app's native windows to PNG files without showing one, so they can be looked at and compared.
// No permission is read or asked for: every state in the pictures is made up here.
import SwiftUI

/// Draws itself as the window in front on a sharp screen, though it is never on one.
private final class PictureWindow: NSWindow {
    override var backingScaleFactor: CGFloat { 2 }
    override var isKeyWindow: Bool { true }
    override var isMainWindow: Bool { true }
    @objc func hasKeyAppearance() -> Bool { true }          // AppKit asks these 2 before it colours a button
    @objc func _hasActiveAppearance() -> Bool { true }
}

enum Snapshot {
    private static let build = "this-build"

    static func run(identity: Identity, folder: URL) -> Never {
        NSApplication.shared.setActivationPolicy(.prohibited)            // no Dock icon and no menu
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        } catch {
            fail("The folder for the pictures could not be made: \(error.localizedDescription)")
        }
        let icon = NSWorkspace.shared.icon(forFile: Bundle.main.bundlePath)
        for (look, name) in [("light", NSAppearance.Name.aqua), ("dark", .darkAqua)] {
            let appearance = NSAppearance(named: name)!
            NSApp.appearance = appearance
            for (file, model) in steps(identity.name, icon) {
                draw(SetupWindow.make(model, kind: PictureWindow.self), appearance, folder.appendingPathComponent("\(file)-\(look).png"))
            }
            for (file, model, side) in cards(identity.name, icon) {
                let view = PointerCardView(model: model, side: side, onClose: {})
                let window = PictureWindow(contentRect: .zero, styleMask: [.borderless], backing: .buffered, defer: true)
                window.isReleasedWhenClosed = false
                window.contentView = NSHostingView(rootView: view.padding(16).background(Color(nsColor: .underPageBackgroundColor)))
                window.setContentSize(window.contentView!.fittingSize)
                draw(window, appearance, folder.appendingPathComponent("\(file)-\(look).png"))
            }
            draw(AboutWindow.make(identity, icon: icon, kind: PictureWindow.self), appearance, folder.appendingPathComponent("about-\(look).png"))
        }
        menuBar(identity.name, folder)
        print(folder.path)
        exit(0)
    }

    // -- the states

    private static func model(_ app: String, _ icon: NSImage, _ step: SetupStep, _ grants: Grants,
                              record: SetupRecord = SetupRecord(), copies: [URL] = [], then edit: (inout SetupFlow) -> Void = { _ in }) -> SetupModel {
        var flow = SetupFlow(step: step, grants: grants, record: record, build: build)
        edit(&flow)
        let model = SetupModel(app: app, icon: icon, flow: flow, hasCertificate: false)
        model.shortcut = "Control + Shift + Space"
        model.copies = copies
        return model
    }

    /// Made-up places. The pictures never ask this Mac where its copies are.
    private static func others(_ app: String, _ count: Int) -> [URL] {
        let places = ["Downloads/\(app).app", "Projects/lurch/macapp/build/\(app).app", "Projects/lurch-old/worktrees/setup-window/macapp/build/\(app).app"]
        return (0..<count).map { URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent($0 < places.count ? places[$0] : "Copies/\($0)/\(app).app") }
    }

    private static func steps(_ app: String, _ icon: NSImage) -> [(String, SetupModel)] {
        let all = Grants(screen: .on, control: .on, keys: .on, microphone: .on)
        let ready = model(app, icon, .ready, all), unpicked = model(app, icon, .ready, all)
        let bare = model(app, icon, .ready, all), typed = model(app, icon, .ready, all)
        let blocked = model(app, icon, .ready, Grants(control: .on, keys: .on, microphone: .on))
        let answers: [String: Any] = ["answering": ["label": "Claude Opus", "where": "Anthropic"]]
        let nothing: [String: Any] = ["now": "Nothing turns speech into words yet."]
        let speech: [String: Any] = ["chosen": "m", "models": [["id": "m", "downloaded": true]],
                                     "now": "Handy's Parakeet V3 model turns your speech into words, on this Mac."]
        ready.tools = ToolReport(settings: answers, speech: speech, screenTool: true)
        blocked.tools = ready.tools
        typed.tools = ToolReport(settings: answers, speech: nothing, screenTool: true)
        unpicked.tools = ToolReport(settings: ["answering": ["label": "No local model picked", "where": ""]],
                                    speech: nothing, screenTool: true)
        bare.tools = ToolReport(settings: [:], speech: nothing, screenTool: false)
        let seen = Grants(screen: .on)
        return [
            ("1-welcome", model(app, icon, .welcome, Grants())),
            ("1-welcome-1-other-copy", model(app, icon, .welcome, Grants(), copies: others(app, 1))),
            ("2-screen-recording-off", model(app, icon, .screen, Grants())),
            ("2-screen-recording-asked", model(app, icon, .screen, Grants()) { $0.did(.askedMacOS, for: .screen) }),
            ("2-screen-recording-page-opened", model(app, icon, .screen, Grants()) { $0.did(.openedPage, for: .screen) }),
            ("2-screen-recording-still-off", model(app, icon, .screen, Grants()) {
                $0.did(.openedPage, for: .screen)
                $0.showChecks(true)
            }),
            ("2-screen-recording-new-build", model(app, icon, .screen, Grants(), record: SetupRecord(builds: ["screen": "another-build"]))),
            ("2-screen-recording-other-copies", model(app, icon, .screen, Grants(), copies: others(app, 7))),
            ("2-screen-recording-restart", model(app, icon, .screen, Grants(screen: .afterRestart))),
            ("2-screen-recording-restart-other-copies", model(app, icon, .screen, Grants(screen: .afterRestart), copies: others(app, 1))),
            ("2-screen-recording-on", model(app, icon, .screen, Grants(screen: .on))),
            ("3-accessibility-off", model(app, icon, .control, seen)),
            ("3-accessibility-asked", model(app, icon, .control, seen) { $0.did(.askedMacOS, for: .control) }),
            ("3-accessibility-page-opened", model(app, icon, .control, seen) { $0.did(.openedPage, for: .control) }),
            ("3-accessibility-still-off", model(app, icon, .control, seen) {
                $0.did(.askedMacOS, for: .control)
                $0.showChecks(true)
            }),
            ("3-accessibility-new-build", model(app, icon, .control, seen, record: SetupRecord(builds: ["control": "another-build"]))),
            ("3-accessibility-everything-at-once", model(app, icon, .control, seen, record: SetupRecord(builds: ["control": "another-build"]),
                                                         copies: others(app, 3)) {
                $0.did(.askedMacOS, for: .control)
                $0.showChecks(true)
            }),
            ("3-accessibility-on", model(app, icon, .control, Grants(screen: .on, control: .on, keys: .on))),
            ("4-key-presses-off", model(app, icon, .keys, Grants(screen: .on, control: .on))),
            ("4-key-presses-asked", model(app, icon, .keys, Grants(screen: .on, control: .on)) { $0.did(.askedMacOS, for: .keys) }),
            ("4-key-presses-page-opened", model(app, icon, .keys, Grants(screen: .on, control: .on)) { $0.did(.openedPage, for: .control) }),
            ("5-microphone-off", model(app, icon, .microphone, Grants(screen: .on, control: .on, keys: .on))),
            ("5-microphone-refused", model(app, icon, .microphone, Grants(screen: .on, control: .on, keys: .on, microphoneRefused: true))),
            ("6-ready", ready),
            ("6-ready-no-model-picked", unpicked),
            ("6-ready-screen-tool-missing", bare),
            ("6-ready-typing-only", typed),
            ("6-ready-screen-recording-missing", blocked),
        ]
    }

    private static func cards(_ app: String, _ icon: NSImage) -> [(String, SetupModel, CardPlace.Side)] {
        return [
            ("card-screen-recording", model(app, icon, .screen, Grants()), .right),
            ("card-screen-recording-restart", model(app, icon, .screen, Grants(screen: .afterRestart)), .right),
            ("card-screen-recording-restart-other-copies", model(app, icon, .screen, Grants(screen: .afterRestart), copies: others(app, 1)), .right),
            ("card-accessibility-on-the-left", model(app, icon, .control, Grants(screen: .on)), .left),
            ("card-key-presses", model(app, icon, .keys, Grants(screen: .on, control: .on)), .right),
            ("card-microphone", model(app, icon, .microphone, Grants(microphoneRefused: true)), .inside),
        ]
    }

    // -- drawing

    private static func bitmap(_ size: NSSize, scale: CGFloat) -> NSBitmapImageRep {
        let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width * scale), pixelsHigh: Int(size.height * scale),
                                   bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                   colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        rep.size = size
        return rep
    }

    private static func write(_ rep: NSBitmapImageRep, _ file: URL) {
        do {
            try rep.representation(using: .png, properties: [:])!.write(to: file)
        } catch {
            fail("A picture could not be written: \(error.localizedDescription)")
        }
    }

    /// The whole window with its title bar. The window is never put on the screen.
    private static func draw(_ window: NSWindow, _ appearance: NSAppearance, _ file: URL) {
        window.appearance = appearance
        let view = window.contentView!.superview ?? window.contentView!
        view.layoutSubtreeIfNeeded()
        RunLoop.main.run(until: Date().addingTimeInterval(0.05))          // SwiftUI finishes its layout
        let rep = bitmap(view.bounds.size, scale: 2)
        appearance.performAsCurrentDrawingAppearance { view.cacheDisplay(in: view.bounds, to: rep) }
        precondition(!window.isVisible, "a window was shown")
        write(rep, file)
    }

    /// The menu bar item at 1x and 2x on a light and a dark bar, and the same 4 enlarged 6 times.
    private static func menuBar(_ name: String, _ folder: URL) {
        guard let icon = AppDelegate.menuBarIcon(name: name) else { return }
        let bar = NSSize(width: 34, height: 24)
        for scale in [CGFloat(1), 2] {
            for (look, paper, ink) in [("light", NSColor(white: 0.93, alpha: 1), NSColor.black),
                                       ("dark", NSColor(white: 0.13, alpha: 1), NSColor.white)] {
                let rep = bitmap(bar, scale: scale)
                paint(on: rep) {
                    let place = NSRect(x: (bar.width - icon.size.width) / 2, y: (bar.height - icon.size.height) / 2,
                                       width: icon.size.width, height: icon.size.height)
                    icon.draw(in: place)
                    ink.set()
                    place.fill(using: .sourceIn)                          // a template takes the bar's text colour
                    paper.set()
                    NSRect(origin: .zero, size: bar).fill(using: .destinationOver)
                }
                write(rep, folder.appendingPathComponent("menu-bar-\(look)-\(Int(scale))x.png"))
                let big = bitmap(NSSize(width: bar.width * 6, height: bar.height * 6), scale: 1)
                paint(on: big) {
                    NSGraphicsContext.current?.imageInterpolation = .none
                    rep.draw(in: NSRect(origin: .zero, size: big.size))
                }
                write(big, folder.appendingPathComponent("menu-bar-\(look)-\(Int(scale))x-enlarged.png"))
            }
        }
    }

    private static func paint(on rep: NSBitmapImageRep, _ draw: () -> Void) {
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        draw()
        NSGraphicsContext.restoreGraphicsState()
    }
}
