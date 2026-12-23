// The setup window's rules, with no window in them: which step shows, when it moves on, and what is remembered.
import Foundation
import Security

enum SetupStep: String, Codable {
    case welcome, screen, control, keys, microphone, ready

    var permission: Permission? { Permission(rawValue: rawValue) }
}

/// What the app remembers between launches, in setup.json in its settings folder.
struct SetupRecord: Codable, Equatable {
    var finished = false
    var step: SetupStep?                    // the step to come back to when the app ended in the middle of it
    var builds: [String: String] = [:]      // the build each permission was last seen on for
    var paths: [String: String] = [:]       // where that build was

    init(finished: Bool = false, step: SetupStep? = nil, builds: [String: String] = [:], paths: [String: String] = [:]) {
        self.finished = finished
        self.step = step
        self.builds = builds
        self.paths = paths
    }

    /// A file from an older build has no paths, and it still counts.
    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        finished = try values.decodeIfPresent(Bool.self, forKey: .finished) ?? false
        step = try values.decodeIfPresent(SetupStep.self, forKey: .step)
        builds = try values.decodeIfPresent([String: String].self, forKey: .builds) ?? [:]
        paths = try values.decodeIfPresent([String: String].self, forKey: .paths) ?? [:]
    }

    private static func file(_ folder: URL) -> URL { folder.appendingPathComponent("setup.json") }

    static func load(from folder: URL) -> SetupRecord {
        guard let data = try? Data(contentsOf: file(folder)) else { return SetupRecord() }
        return (try? JSONDecoder().decode(SetupRecord.self, from: data)) ?? SetupRecord()
    }

    func save(in folder: URL) {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true,
                                                 attributes: [.posixPermissions: 0o700])
        try? JSONEncoder().encode(self).write(to: SetupRecord.file(folder), options: .atomic)
    }

    /// The code hash of the running app. macOS ties the permissions of an ad hoc signed app to it.
    static let thisBuild = build(of: Bundle.main.bundleURL) ?? "unsigned"

    /// Whether this build was signed with a certificate. An ad hoc signature has none.
    static let hasCertificate = (signature(of: Bundle.main.bundleURL)?[kSecCodeInfoCertificates as String] as? [Any])?.isEmpty == false

    static func build(of app: URL) -> String? {
        (signature(of: app)?[kSecCodeInfoUnique as String] as? Data).map { $0.map { String(format: "%02x", $0) }.joined() }
    }

    private static func signature(of app: URL) -> [String: Any]? {
        var code: SecStaticCode?, info: CFDictionary?
        guard SecStaticCodeCreateWithPath(app as CFURL, [], &code) == errSecSuccess, let code = code,
              SecCodeCopySigningInformation(code, SecCSFlags(rawValue: kSecCSSigningInformation), &info) == errSecSuccess else { return nil }
        return info as? [String: Any]
    }
}

/// What happened during setup, 1 line per event, in setup.log beside setup.json: the time, the permission (or "app")
/// and the event, with tabs between them. No setting and no token goes into it.
struct SetupLog {
    static let limit = 200_000              // bytes. A longer file loses its older half.
    let file: URL

    init(_ folder: URL) { file = folder.appendingPathComponent("setup.log") }

    func add(_ permission: Permission?, _ event: String, at time: Date = Date()) {
        let clock = ISO8601DateFormatter()
        clock.timeZone = .current
        let words = event.split(whereSeparator: \.isNewline).joined(separator: " ")
        let line = Data("\(clock.string(from: time))\t\(permission?.rawValue ?? "app")\t\(words)\n".utf8)
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true,
                                                 attributes: [.posixPermissions: 0o700])
        var text = (try? Data(contentsOf: file)) ?? Data()
        if text.count + line.count > SetupLog.limit {
            let half = text.suffix(SetupLog.limit / 2)
            text = Data(half.drop { $0 != 10 }.dropFirst())
            try? (text + line).write(to: file, options: .atomic)
        } else if let handle = try? FileHandle(forWritingTo: file) {
            handle.seekToEndOfFile()
            handle.write(line)
            try? handle.close()
        } else {
            FileManager.default.createFile(atPath: file.path, contents: line, attributes: [.posixPermissions: 0o600])
        }
    }
}

/// What the last step has to say. Only `.ready` means a spoken task can work from start to end.
enum Readiness: Equatable {
    case permissionOff(Permission)
    case notChecked             // the server has not said anything about its tools yet
    case screenToolMissing, noModel
    case typingOnly             // the microphone or the speech model is missing, so tasks can be typed and not said
    case ready

    init(_ grants: Grants, _ tools: ToolReport?) {
        if let off = [Permission.screen, .control].first(where: { grants[$0] != .on }) {
            self = .permissionOff(off)
        } else if let tools = tools {
            self = !tools.screenTool.ok ? .screenToolMissing : !tools.answering.ok ? .noModel
                : tools.speech.ok && grants.microphone == .on ? .ready : .typingOnly
        } else {
            self = .notChecked
        }
    }
}

struct SetupFlow: Equatable {
    static let pauseBeforeMovingOn: TimeInterval = 1       // long enough to see the state turn to On

    /// What the app has done for a permission since it was launched.
    enum Done: Equatable { case askedMacOS, openedPage }

    private(set) var step: SetupStep
    private(set) var grants: Grants
    private(set) var record: SetupRecord
    private(set) var done: [Permission: Done]
    private(set) var showsChecks = false    // "It still says Off" was clicked on this step
    private var turnedOn: Date?             // when the permission of the step that is showing went on
    private var waitsForContinue = false    // the step was opened by hand with its permission already on
    private let build: String
    private let path: String

    /// `done` comes from the flow before this one when the window opens a second time in the same launch.
    init(step: SetupStep, grants: Grants, record: SetupRecord, done: [Permission: Done] = [:],
         build: String = SetupRecord.thisBuild, path: String = Bundle.main.bundlePath) {
        self.step = step
        self.grants = grants
        self.record = record
        self.done = done
        self.build = build
        self.path = path
        remember()
    }

    /// The step to open the window at, or nil when it stays closed. `asked` is true for the menu item and the
    /// buttons in the other windows, and false for a launch.
    static func opening(_ record: SetupRecord, _ grants: Grants, asked: Bool) -> SetupStep? {
        if let step = record.step { return step }
        if !record.finished { return .welcome }
        if grants.screen != .on { return .screen }
        if grants.control != .on { return .control }
        guard asked else { return nil }
        if grants.keys != .on { return .keys }
        return grants.microphone == .on ? .ready : .microphone
    }

    /// The steps the window shows. Key presses get one only when macOS allows clicks and still refuses keys.
    var steps: [SetupStep] {
        let keys = step == .keys || (grants.control == .on && grants.keys != .on)
        return [.welcome, .screen, .control] + (keys ? [.keys] : []) + [.microphone, .ready]
    }

    /// The first permission without which no task can work.
    var missing: Permission? {
        [Permission.screen, .control].first { grants[$0] != .on }
    }

    // -- what happens

    /// Takes the state macOS reports. True when the permission of the step that is showing has just gone on.
    @discardableResult
    mutating func take(_ new: Grants, at now: Date) -> Bool {
        grants = new
        if !offersChecks { showsChecks = false }
        defer { remember() }
        guard let permission = step.permission, grants[permission] == .on else {
            turnedOn = nil
            waitsForContinue = false
            return false
        }
        if waitsForContinue { return false }
        guard let since = turnedOn else {
            turnedOn = now
            return true
        }
        if now.timeIntervalSince(since) >= SetupFlow.pauseBeforeMovingOn { goOn() }
        return false
    }

    /// To the next step that still needs something.
    mutating func goOn() {
        let all = steps
        let rest = all[((all.firstIndex(of: step) ?? 0) + 1)...]
        show(rest.first { $0.permission.map { grants[$0] != .on } ?? true } ?? .ready)
    }

    mutating func show(_ step: SetupStep) {
        self.step = step
        turnedOn = nil
        showsChecks = false
        waitsForContinue = step.permission.map { grants[$0] == .on } ?? false
        remember()
    }

    /// Whether a click on the main button may ask macOS, which makes macOS show its own message. That happens once per
    /// permission and launch, and never over a page that this app has opened.
    func asksNext(_ permission: Permission) -> Bool {
        permission != .microphone && done[permission] == nil
            && !done.contains { $0.key.anchor == permission.anchor && $0.value == .openedPage }
    }

    mutating func did(_ what: Done, for permission: Permission) { done[permission] = what }

    /// The link "It still says Off" shows only after the first click, and only the owner opens what is behind it.
    var offersChecks: Bool {
        guard let permission = step.permission, permission != .microphone else { return false }
        return grants[permission] == .off && done[permission] != nil
    }

    mutating func showChecks(_ show: Bool) { showsChecks = show && offersChecks }

    private mutating func remember() {
        for permission in Permission.allCases where grants[permission] == .on {
            record.builds[permission.rawValue] = build
            record.paths[permission.rawValue] = path
        }
        if step == .ready, missing == nil { record.finished = true }
        record.step = step.permission.flatMap { grants[$0] == .on ? nil : step }
    }

    /// When the window closes, the next launch decides afresh.
    mutating func closed() { record.step = nil }

    // -- what the step says

    /// The permission was on for another build, and macOS says no to this one.
    func wasOnForAnotherBuild(_ permission: Permission) -> Bool {
        guard grants[permission] == .off, let last = record.builds[permission.rawValue] else { return false }
        return last != build
    }

    func stateText(_ permission: Permission) -> String {
        switch grants[permission] {
        case .on: return "On"
        case .afterRestart: return "On after a restart"
        case .off: return "Off"
        }
    }
}
