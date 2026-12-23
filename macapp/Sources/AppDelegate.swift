// The app itself: the menu bar item, the start and end of the server, and what joins the parts.
import Cocoa

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private enum Phase: Equatable {
        case starting, running
        case stopped(String)        // the sentence the menu shows
    }

    private let identity: Identity
    private let port: Int
    private let practice: Bool
    private let options: [String]               // what this copy was started with, for a restart
    private let server: Server
    private let shortcuts = ShortcutKeeper()
    private let work = DispatchQueue(label: "server work")
    private var bubble: BubbleController!
    private var settings: SettingsWindow!
    private var setup: SetupWindow!
    private lazy var about = AboutWindow(identity)
    private var statusItem: NSStatusItem!
    private var signals: [DispatchSourceSignal] = []

    private var phase = Phase.starting
    private var token: String?
    private var answering: [String: Any] = [:]
    private var wantsSettings = false
    private var watch = 0                       // which start of the server the state is being followed for
    private let answeringItem = NSMenuItem(title: "", action: nil, keyEquivalent: "")

    init(identity: Identity, port: Int, practice: Bool, options: [String]) {
        self.identity = identity
        self.port = port
        self.practice = practice
        self.options = options
        server = Server(identity: identity, port: port, practice: practice)
        super.init()
    }

    // -- the app's life

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMainMenu()
        buildStatusItem()
        bubble = BubbleController(port: port)
        settings = SettingsWindow(name: identity.name, port: port)
        settings.onCapture = { [weak self] in self?.shortcuts.setSuspended($0) }
        settings.onSetShortcut = { [weak self] in self?.changeShortcut($0) }
        buildSetup()
        ShortcutKeeper.onPress = { [weak self] in self?.bubble.shortcutPressed() }
        server.onUnexpectedStop = { [weak self] in self?.serverStopped() }
        for number in [SIGTERM, SIGINT, SIGHUP] {        // a plain kill also ends the server
            signal(number, SIG_IGN)
            let source = DispatchSource.makeSignalSource(signal: number, queue: .main)
            source.setEventHandler { NSApp.terminate(nil) }
            source.resume()
            signals.append(source)
        }
        startServer()
        if !practice { setup.open(asked: false) }        // practice mode touches nothing, so it needs no permission
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if setup.isOpen {
            setup.bringForward()
            return false
        }
        switch phase {
        case .running: bubble.open()
        case .starting: break                    // serverStarted shows it
        case .stopped: startServer()
        }
        return false
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    func applicationWillTerminate(_ notification: Notification) {
        watch += 1
        shortcuts.release()
        server.close(token: token)
    }

    // -- the server

    @objc private func startServer() {
        phase = .starting
        work.async { [self] in
            if let health = server.client.health() {
                let managed = health["managed"] as? Bool == true
                DispatchQueue.main.async { self.askAboutOutsideCopy(managed: managed) }
            } else {
                startOwnCopy()
            }
        }
    }

    /// On the work queue.
    private func startOwnCopy() {
        let result = server.start()
        DispatchQueue.main.async { [self] in
            switch result {
            case .success(let answer): serverStarted(answer)
            case .failure(let failure): startFailed(failure)
            }
        }
    }

    private func askAboutOutsideCopy(managed: Bool) {
        let alert = NSAlert()
        alert.messageText = managed
            ? "A copy that an earlier launch of the app started is still running. Stop it and start a new one?"
            : "A copy started from Terminal is already running. Stop it and start it from the app?"
        alert.informativeText = "Stopping it also stops any command it is working on."
        alert.addButton(withTitle: "Stop it and start")
        alert.addButton(withTitle: "Leave it running")
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else {
            phase = .stopped("Not started: another copy is running")
            return
        }
        work.async { [self] in
            if server.stopOutsideCopy() { return startOwnCopy() }
            DispatchQueue.main.async {
                self.startFailed(StartFailure(
                    title: "The other copy did not stop.",
                    advice: "In Terminal, press Control + C in the window that runs it. Then choose "
                        + "\"Start again\" in the menu bar."))
            }
        }
    }

    private func serverStarted(_ answer: StartAnswer) {
        phase = .running
        token = answer.token
        answering = answer.answering
        if let shortcut = Shortcut(answer.shortcut) { shortcuts.start(with: shortcut) }
        bubble.start()
        settings.serverStarted()
        followState(token: answer.token)
        if wantsSettings { openSettings() } else if !setup.isOpen { bubble.open() }
    }

    private func startFailed(_ failure: StartFailure) {
        phase = .stopped("Not running: the server did not start")
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = failure.title
        alert.informativeText = failure.advice
        if !failure.log.isEmpty {
            let text = NSTextView(frame: NSRect(x: 0, y: 0, width: 460, height: 130))
            text.string = failure.log
            text.isEditable = false
            text.font = .monospacedSystemFont(ofSize: 11, weight: .regular)
            text.autoresizingMask = [.width]
            let scroll = NSScrollView(frame: text.frame)
            scroll.hasVerticalScroller = true
            scroll.borderType = .bezelBorder
            scroll.documentView = text
            alert.accessoryView = scroll
        }
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }

    private func serverStopped() {
        phase = .stopped("Not running: the server stopped")
        token = nil
        watch += 1
        shortcuts.release()
        bubble.stop()
    }

    // -- the setup window

    private func buildSetup() {
        setup = SetupWindow(identity: identity)
        setup.onRestart = { [weak self] in self?.restart() }
        setup.onSettings = { [weak self] in self?.openSettings() }
        setup.onClose = { [weak self] in
            if self?.phase == .running { self?.bubble.open() }
        }
        setup.shortcut = { [weak self] in
            guard let keeper = self?.shortcuts, keeper.problem == nil else { return nil }
            return keeper.current?.shown
        }
        setup.readTools = { [weak self] done in
            guard let self = self, self.phase == .running, let token = self.token else { return done(nil) }
            let server = self.server
            DispatchQueue.global(qos: .userInitiated).async {
                let report = server.tools(token: token)
                DispatchQueue.main.async { done(report) }
            }
        }
        NotificationCenter.default.addObserver(forName: AppDelegate.openSetup, object: nil, queue: .main) { [weak self] _ in
            self?.setup.open(asked: true)
        }
    }

    /// Any part of the app may post these 2: the first opens the setup window, the second is for the bubble.
    static let openSetup = Notification.Name("LurchOpenSetup")
    static let resetBubble = Notification.Name("LurchResetBubblePosition")

    // -- which model answers

    /// Follows /voice/state, which answers when something changes.
    private func followState(token: String) {
        watch += 1
        let mine = watch
        let client = server.client
        DispatchQueue.global(qos: .utility).async { [weak self] in
            var since = 0
            while true {
                let answer = client.call("GET", "/voice/state?since=\(since)&wait=50",
                                         headers: ["X-Lurch-Token": token], timeout: 65)
                let state = answer?.status == 200 ? answer?.json : nil
                since = state?["seq"] as? Int ?? since
                let goOn: Bool = DispatchQueue.main.sync {
                    guard let self = self, self.watch == mine else { return false }
                    self.take(state?["answering"])
                    return true
                }
                guard goOn else { return }
                if state == nil { Thread.sleep(forTimeInterval: 2) }
            }
        }
    }

    private func take(_ value: Any?) {
        guard let value = value as? [String: Any] else { return }
        answering = value
        if phase == .running { answeringItem.title = answeringLine }
    }

    private var answeringLine: String {
        let parts = [answering["label"], answering["where"]].compactMap { $0 as? String }.filter { !$0.isEmpty }
        return "Answers with: " + (parts.isEmpty ? "not known yet" : parts.joined(separator: ", "))
    }

    // -- the shortcut

    private func changeShortcut(_ text: String) {
        shortcuts.change(to: text, save: { [work, server] shortcut, done in
            work.async {
                let refusal = server.save(shortcut)
                DispatchQueue.main.async { done(refusal) }
            }
        }, done: { [weak self] outcome in
            guard let self = self else { return }
            switch outcome {
            case .accepted(let shortcut):
                self.settings.answerShortcut(ok: true, shortcut: shortcut.text, reason: nil)
            case .refused(let reason):
                self.settings.answerShortcut(ok: false, shortcut: self.shortcuts.current?.text ?? "", reason: reason)
            }
        })
    }

    // -- menus

    private func buildStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        statusItem.button?.image = AppDelegate.menuBarIcon(name: identity.name)
        statusItem.button?.toolTip = identity.name
        let menu = NSMenu()
        menu.autoenablesItems = false
        menu.delegate = self
        statusItem.menu = menu
    }

    /// The app's own mark, in the menu bar's colour. The stock symbol stands in when the build has no mark.
    static func menuBarIcon(name: String) -> NSImage? {
        let own = Bundle.main.url(forResource: "MenuBarIcon", withExtension: "pdf").flatMap { NSImage(contentsOf: $0) }
        own?.size = NSSize(width: 18, height: 18)
        own?.accessibilityDescription = name
        let image = own ?? NSImage(systemSymbolName: "waveform", accessibilityDescription: name)
        image?.isTemplate = true
        return image
    }

    @discardableResult
    private func command(_ title: String, _ action: Selector, _ key: String = "", in menu: NSMenu) -> NSMenuItem {
        let item = menu.addItem(withTitle: title, action: action, keyEquivalent: key)
        item.target = self
        return item
    }

    /// The commands that the app's menu and the menu bar menu share.
    private func addAppCommands(to menu: NSMenu) {
        command("About \(identity.name)", #selector(openAbout), in: menu)
        menu.addItem(.separator())
        command("Settings…", #selector(openSettings), ",", in: menu)
        command("Set Up Permissions…", #selector(openSetup), in: menu)
        command("Move the Bubble Back to the Top", #selector(resetBubble), in: menu)
        menu.addItem(.separator())
        command("Restart \(identity.name)", #selector(restart), in: menu)
        command("Quit \(identity.name)", #selector(quit), "q", in: menu)
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        func note(_ text: String) {
            menu.addItem(withTitle: text, action: nil, keyEquivalent: "").isEnabled = false
        }
        switch phase {
        case .running:
            answeringItem.title = answeringLine
            answeringItem.isEnabled = false
            menu.addItem(answeringItem)
            refreshAnswering()
        case .starting: note("Starting…")
        case .stopped(let sentence):
            note(sentence)
            command("Start again", #selector(startServer), in: menu)
        }
        if practice { note("Practice mode is on: nothing on screen is touched") }
        menu.addItem(.separator())
        let listen = command("Start listening", #selector(startListening), in: menu)
        listen.isEnabled = phase == .running
        if let problem = shortcuts.problem {
            note("The shortcut is off. \(problem)")
        } else if let shortcut = shortcuts.current {
            (listen.keyEquivalent, listen.keyEquivalentModifierMask) = shortcut.menuKey
        }
        menu.addItem(.separator())
        addAppCommands(to: menu)
    }

    private func refreshAnswering() {
        guard let token = token else { return }
        let client = server.client
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let answer = client.call("GET", "/voice/settings", headers: ["X-Lurch-Token": token])
            guard answer?.status == 200, let value = answer?.json["answering"] else { return }
            DispatchQueue.main.async { self?.take(value) }
        }
    }

    @objc private func startListening() { bubble.shortcutPressed() }

    @objc private func openSettings() {
        switch phase {
        case .running:
            wantsSettings = false
            settings.show()
        case .starting:
            wantsSettings = true
        case .stopped:
            wantsSettings = true
            startServer()
        }
    }

    @objc private func openAbout() { about.show() }
    @objc private func openSetup() { setup.open(asked: true) }
    @objc private func resetBubble() { NotificationCenter.default.post(name: AppDelegate.resetBubble, object: nil) }
    @objc private func restart() { Relaunch.now(options: options) }
    @objc private func quit() { NSApp.terminate(nil) }

    /// The menus at the top of the screen while the app is in front. Edit also makes Command + C work in the pages.
    func buildMainMenu() {
        let main = NSMenu()
        func add(_ title: String) -> NSMenu {
            let item = main.addItem(withTitle: title, action: nil, keyEquivalent: "")
            let menu = NSMenu(title: title)
            item.submenu = menu
            return menu
        }
        addAppCommands(to: add(identity.name))

        let edit = add("Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")

        let window = add("Window")
        window.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        window.addItem(withTitle: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        NSApp.mainMenu = main
    }
}
