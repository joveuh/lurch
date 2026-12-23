// The setup window: opens at the right step, reads the permissions twice a second, does what its buttons say, and
// writes what happened to setup.log.
import AVFoundation
import SwiftUI

/// Everything the setup window does outside itself. The self-test hands in stand-ins, so it asks macOS for nothing.
struct SetupActions {
    var here: () -> Grants = Grants.here
    var fresh: () -> Grants? = Grants.fresh
    var ask: (Permission) -> Void = PermissionActions.ask
    var openPage: (URL) -> Bool = { NSWorkspace.shared.open($0) }
    var askForMicrophone: (@escaping () -> Void) -> Void = { done in AVCaptureDevice.requestAccess(for: .audio) { _ in done() } }
    var reset: (Permission, String) -> String? = { PermissionActions.reset($0, bundleID: $1) }      // nil: it worked
    var copies: (String) -> [URL] = OtherCopies.registered
    var trash: (URL) -> String? = OtherCopies.trash             // nil: it worked
    var reveal: ([URL]) -> Void = { NSWorkspace.shared.activateFileViewerSelecting($0) }
    var copy: (String) -> Void = {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString($0, forType: .string)
    }
    var onScreen = true                 // false: the window and the card are never shown
    var interval: TimeInterval = 0.5    // between 2 reads inside this app. A new process is asked on every 2nd one.
}

final class SetupWindow: NSObject, NSWindowDelegate {
    private let identity: Identity
    private let actions: SetupActions
    let model: SetupModel
    private let window: NSWindow
    private let card: PointerCard
    private let log: SetupLog
    private let reading = DispatchQueue(label: "permission state")
    private let looking = DispatchQueue(label: "other copies")
    private var isReading = false
    private var isLooking = false
    private var reads = 0
    private var newProcess: Grants?         // what macOS told a newly started copy the last time it was asked
    private var answers: [Permission: String] = [:]     // the last line about each permission in the log
    private var copiesLogged: [URL]?
    private var timer: Timer?
    private var toolsAsked = Date.distantPast

    var onClose: (() -> Void)?
    var onRestart: (() -> Void)?
    var onSettings: (() -> Void)?
    /// Asks the server what it says about its tools, and calls back on the main thread.
    var readTools: ((@escaping (ToolReport?) -> Void) -> Void)?
    var shortcut: (() -> String?)?

    init(identity: Identity, actions: SetupActions = SetupActions()) {
        self.identity = identity
        self.actions = actions
        let record = SetupRecord.load(from: identity.logFolder)
        model = SetupModel(app: identity.name, icon: NSApp.applicationIconImage,
                           flow: SetupFlow(step: .welcome, grants: Grants(), record: record))
        card = PointerCard(model: model)
        log = SetupLog(identity.logFolder)
        window = SetupWindow.make(model)
        super.init()
        window.delegate = self
        model.onMain = { [weak self] in self?.mainButton() }
        model.onSkip = { [weak self] in self?.change { $0.goOn() } }
        model.onShow = { [weak self] step in self?.change { $0.show(step) } }
        model.onChecks = { [weak self] show in self?.change { $0.showChecks(show) } }
        model.onSettings = { [weak self] in self?.onSettings?() }
        model.onReveal = { [weak self] in self.map { $0.actions.reveal($0.model.copies) } }
        model.onTrash = { [weak self] in self?.trashCopies() }
        log.add(nil, "launch: \(Bundle.main.bundlePath), build \(SetupRecord.thisBuild), app ID \(identity.bundleID), "
                + (SetupRecord.hasCertificate ? "signed with a certificate" : "signed without a certificate"))
        findCopies()
    }

    static func make(_ model: SetupModel, kind: NSWindow.Type = NSWindow.self) -> NSWindow {
        let window = kind.init(contentRect: NSRect(origin: .zero, size: SetupView.size),
                              styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: true)
        window.title = "Set Up \(model.app)"
        window.contentView = NSHostingView(rootView: SetupView(model: model))
        window.isReleasedWhenClosed = false
        fit(window)
        return window
    }

    /// As high as its words need, with the title bar where it was.
    private static func fit(_ window: NSWindow) {
        guard let view = window.contentView else { return }
        view.layoutSubtreeIfNeeded()
        let size = NSSize(width: SetupView.size.width, height: view.fittingSize.height), old = window.frame
        guard view.frame.size != size else { return }
        window.setContentSize(size)
        if window.isVisible { window.setFrameTopLeftPoint(NSPoint(x: old.minX, y: old.maxY)) }
    }

    private func fitSoon() {
        DispatchQueue.main.async { [weak self] in self.map { SetupWindow.fit($0.window) } }
    }

    var isOpen: Bool { timer != nil }
    var height: CGFloat { window.contentView?.frame.height ?? 0 }

    /// Opens the window when it is needed. `asked` is true when the owner chose it, and false for a launch.
    func open(asked: Bool) {
        if isOpen { return bringForward() }
        newProcess = nil                // an answer from before the window was closed no longer counts
        let grants = actions.here(), record = SetupRecord.load(from: identity.logFolder)
        guard let step = SetupFlow.opening(record, grants, asked: asked) else { return }
        model.flow = SetupFlow(step: step, grants: grants, record: record, done: model.flow.done)
        save()
        findCopies()
        SetupWindow.fit(window)
        window.center()
        bringForward()
        toolsAsked = .distantPast
        let timer = Timer(timeInterval: actions.interval, repeats: true) { [weak self] _ in self?.look() }
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
        look()
    }

    func bringForward() {
        guard actions.onScreen else { return }
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.orderFrontRegardless()
    }

    func close() {
        window.close()
        ended()                         // AppKit reports the close only for a window that was on the screen
    }

    func windowWillClose(_ notification: Notification) { ended() }

    private func ended() {
        guard timer != nil else { return }
        timer?.invalidate()
        timer = nil
        card.hide()
        model.flow.closed()
        save()
        onClose?()
    }

    // -- the state of the permissions

    /// Twice a second. What macOS tells this process shows at once. A newly started copy gets the freshest answer, but
    /// it is a whole process, so it is asked on every 2nd read and only while something is off.
    private func look() {
        reads += 1
        let here = actions.here()
        let shortcut = self.shortcut?()
        if model.shortcut != shortcut { model.shortcut = shortcut }
        if model.flow.step == .ready { lookAtTools() }
        if reads % 10 == 0 { findCopies() }
        if Permission.allCases.allSatisfy({ here[$0] == .on }) { newProcess = nil }
        else if !isReading, reads % 2 == 1 { askNewProcess() }
        take(here)
    }

    private func askNewProcess() {
        isReading = true
        reading.async { [weak self, actions] in
            let answer = actions.fresh()
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.isReading = false
                guard let answer = answer, self.timer != nil else { return }
                self.newProcess = answer
                self.take(self.actions.here())
            }
        }
    }

    private func take(_ here: Grants) {
        guard timer != nil else { return }
        logAnswers(here)
        var flow = model.flow
        let turnedOn = flow.take(Grants.joined(here: here, fresh: newProcess), at: Date())
        change { $0 = flow }
        if turnedOn {
            card.hide()
            bringForward()
        }
    }

    private func logAnswers(_ here: Grants) {
        for permission in Permission.allCases {
            var text = "macOS answers this copy \(here[permission] == .on ? "on" : "off")"
            if let new = newProcess { text += ", and a newly started copy \(new[permission] == .on ? "on" : "off")" }
            guard answers[permission] != text else { continue }
            answers[permission] = text
            log.add(permission, text)
        }
    }

    private func change(_ edit: (inout SetupFlow) -> Void) {
        let old = model.flow
        var new = old
        edit(&new)
        guard new != old else { return }
        model.flow = new
        if new.record != old.record { save() }
        fitSoon()
        guard new.step != old.step else { return }
        card.hide()
        if new.step == .ready { look() }
    }

    private func save() { model.flow.record.save(in: identity.logFolder) }

    private func lookAtTools() {
        guard Date().timeIntervalSince(toolsAsked) > 4 else { return }
        toolsAsked = Date()
        readTools? { [weak self] report in
            if self?.model.tools != report { self?.model.tools = report }
        }
    }

    // -- the buttons

    private func mainButton() {
        let flow = model.flow
        guard let permission = flow.step.permission else {
            if flow.step == .welcome { return change { $0.goOn() } }
            switch model.readiness {
            case .permissionOff(let missing): change { $0.show(SetupStep(rawValue: missing.rawValue)!) }
            case .screenToolMissing: actions.copy(SetupModel.installCommand)
            case .noModel: onSettings?()
            case .notChecked, .typingOnly, .ready: close()
            }
            return
        }
        log.add(permission, "clicked the button \(model.mainButton)")
        switch flow.grants[permission] {
        case .on: change { $0.goOn() }
        case .afterRestart: onRestart?()
        case .off:
            if permission == .microphone {
                if flow.grants.microphoneRefused { return openPage(permission) }
                log.add(permission, "asked macOS")
                actions.askForMicrophone { [weak self] in DispatchQueue.main.async { self?.look() } }
            } else if flow.asksNext(permission) {
                firstClick(permission)
            } else {
                openPage(permission)
            }
        }
    }

    /// Opens the page and brings System Settings to the front. Nothing is reset and macOS shows no message.
    private func openPage(_ permission: Permission) {
        guard actions.openPage(permission.settingsAddress) else {
            return log.add(permission, "System Settings did not open the page \(permission.anchor)")
        }
        log.add(permission, "opened the page \(permission.anchor)")
        change { $0.did(.openedPage, for: permission) }
        if actions.onScreen { card.show() }
    }

    private enum Before { case on, noAnswer, resetFailed(String), readyToAsk(String) }

    /// The first click in a launch. When macOS says no to this copy and to a newly started one, the answer it still
    /// holds for another build is cleared, and then macOS is asked. When that can't be done, the page opens.
    private func firstClick(_ permission: Permission) {
        guard !model.working else { return }
        model.working = true
        let here = actions.here(), bundleID = identity.bundleID
        DispatchQueue.global(qos: .userInitiated).async { [weak self, actions] in
            let fresh = actions.fresh(), before: Before
            if here[permission] == .on || fresh?[permission] == .on {
                before = .on
            } else if fresh == nil {
                before = .noAnswer
            } else if permission.resetName == nil {
                before = .readyToAsk("this step resets nothing")
            } else if let problem = actions.reset(permission, bundleID) {
                before = .resetFailed(problem)
            } else {
                before = .readyToAsk("reset \(permission.resetName ?? "") for \(bundleID): it worked")
            }
            DispatchQueue.main.async { self?.finishClick(permission, before, fresh) }
        }
    }

    private func finishClick(_ permission: Permission, _ before: Before, _ fresh: Grants?) {
        model.working = false
        if let fresh = fresh { newProcess = fresh }
        let isHere = timer != nil && model.flow.step.permission == permission
        switch before {
        case .on:
            log.add(permission, "nothing was reset or asked, because macOS already answers on")
            take(actions.here())
        case .noAnswer:
            log.add(permission, "nothing was reset or asked, because a newly started copy gave no answer")
            if isHere { openPage(permission) }
        case .resetFailed(let problem):
            log.add(permission, "reset \(permission.resetName ?? "") for \(identity.bundleID): it failed, \(problem)")
            if isHere { openPage(permission) }
        case .readyToAsk(let what):
            log.add(permission, what)
            guard isHere else { return log.add(permission, "macOS was not asked, because the step was left") }
            actions.ask(permission)
            log.add(permission, "asked macOS")
            change { $0.did(.askedMacOS, for: permission) }
            if actions.onScreen { card.show() }
        }
    }

    // -- the other copies of the app

    /// Looks again at launch, when the window opens, every 10th read and after a move to the Trash.
    private func findCopies() {
        guard !isLooking else { return }
        isLooking = true
        let bundleID = identity.bundleID
        looking.async { [weak self, actions] in
            let found = OtherCopies.among(actions.copies(bundleID))
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.isLooking = false
                let found = OtherCopies.among(found)           // 1 may have gone to the Trash in the meantime
                if self.copiesLogged != found {
                    self.copiesLogged = found
                    self.log.add(nil, "other copies on this Mac: \(found.count)"
                                 + (found.isEmpty ? "" : ": " + found.map(\.path).joined(separator: ", ")))
                }
                guard self.model.copies != found else { return }
                self.model.copies = found
                self.model.copiesProblem = nil
                self.fitSoon()
            }
        }
    }

    private func trashCopies() {
        guard !model.working else { return }
        model.working = true
        let copies = model.copies.filter { !OtherCopies.isMine($0) }
        DispatchQueue.global(qos: .userInitiated).async { [weak self, actions] in
            let results = copies.map { ($0, actions.trash($0)) }
            DispatchQueue.main.async {
                guard let self = self else { return }
                for (copy, problem) in results {
                    self.log.add(nil, "moved to the Trash: \(copy.path): \(problem.map { "it failed, \($0)" } ?? "it worked")")
                }
                let left = results.filter { $0.1 != nil }.map(\.0)
                self.model.working = false
                self.model.copies = left
                self.model.copiesProblem = left.isEmpty ? nil : "macOS did not let \(self.model.app) move "
                    + (left.count == 1 ? "this copy" : "these \(left.count) copies") + " to the Trash. Move "
                    + (left.count == 1 ? "it" : "them") + " there in Finder."
                self.fitSoon()
                self.findCopies()
            }
        }
    }
}
