// The macOS permissions the app needs: reading them, asking for them, and the System Settings page of each.
// Reading never shows anything. Asking and resetting happen only after a click in the setup window.
// Also here: the other copies of the app on this Mac, and the restart that opens this same copy.
import AVFoundation
import Cocoa

enum Permission: String, CaseIterable, Codable {
    case screen, control, keys, microphone

    /// The part of the address that opens the page. The names are in the privacy settings extension of macOS 27.2.
    var anchor: String {
        switch self {
        case .screen: return "Privacy_ScreenCapture"
        case .control, .keys: return "Privacy_Accessibility"
        case .microphone: return "Privacy_Microphone"
        }
    }

    var settingsAddress: URL {
        URL(string: "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?\(anchor)")!
    }

    /// The title of that page on this Mac.
    var pageName: String {
        let version = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
        switch self {
        case .screen:
            return SystemText.privacy("SCREENANDAUDIOCAPTURE")
                ?? (version >= 15 ? "Screen & System Audio Recording" : "Screen Recording")
        case .control, .keys:
            return SystemText.privacy("ACCESSIBILITY") ?? (version >= 27 ? "Device Control and Data Access" : "Accessibility")
        case .microphone:
            return SystemText.privacy("MICROPHONE") ?? "Microphone"
        }
    }

    /// The heading over the list the app is in, on a page that has more than 1 list. macOS 15 put a second list on
    /// the Screen Recording page. nil where the page has 1 list.
    var listHeading: String? {
        guard self == .screen, ProcessInfo.processInfo.operatingSystemVersion.majorVersion >= 15 else { return nil }
        return SystemText.privacy("SCREEN_CAPTURE_HEADER") ?? pageName
    }

    /// What `tccutil reset` calls it. nil where the setup window resets nothing.
    var resetName: String? {
        switch self {
        case .screen: return "ScreenCapture"
        case .control: return "Accessibility"
        case .keys, .microphone: return nil
        }
    }

    /// Whether an app can be dragged into the page's list. The microphone list has no way to add one.
    var listTakesApps: Bool { self != .microphone }
}

enum Access: String, Codable {
    case off, on
    /// macOS says yes to a newly started program, but not to this one until it starts again.
    case afterRestart
}

struct Grants: Equatable, Codable {
    var screen = Access.off
    var control = Access.off
    var keys = Access.off
    var microphone = Access.off
    var microphoneRefused = false       // macOS asks only once; after a no, the switch in System Settings is the way

    subscript(_ permission: Permission) -> Access {
        switch permission {
        case .screen: return screen
        case .control: return control
        case .keys: return keys
        case .microphone: return microphone
        }
    }

    /// What macOS tells this process.
    static func here() -> Grants {
        let microphone = AVCaptureDevice.authorizationStatus(for: .audio)
        return Grants(screen: CGPreflightScreenCaptureAccess() ? .on : .off,
                      control: AXIsProcessTrusted() ? .on : .off,
                      keys: CGPreflightPostEventAccess() ? .on : .off,
                      microphone: microphone == .authorized ? .on : .off,
                      microphoneRefused: microphone == .denied || microphone == .restricted)
    }

    /// What macOS tells a copy of this program that starts now. A running program can keep an old answer, and the
    /// server's screen tool is a new program each time, so this is the answer that counts for clicks and key presses.
    static func fresh() -> Grants? {
        guard let program = Bundle.main.executableURL else { return nil }
        let child = Process(), pipe = Pipe()
        child.executableURL = program
        child.arguments = ["--permission-state"]
        child.standardInput = FileHandle.nullDevice
        child.standardOutput = pipe
        child.standardError = FileHandle.nullDevice
        guard (try? child.run()) != nil else { return nil }
        let limit = DispatchWorkItem { child.terminate() }
        DispatchQueue.global().asyncAfter(deadline: .now() + 5, execute: limit)
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        child.waitUntilExit()
        limit.cancel()
        return child.terminationStatus == 0 ? try? JSONDecoder().decode(Grants.self, from: data) : nil
    }

    /// Joins the 2 answers. Clicks, key presses and pictures are the work of newly started programs, but macOS
    /// itself asks for a restart after Screen Recording, and the microphone is used by this process.
    static func joined(here: Grants, fresh: Grants?) -> Grants {
        guard let fresh = fresh else { return here }
        func wait(_ now: Access, _ new: Access) -> Access { now == .on ? .on : new == .on ? .afterRestart : .off }
        return Grants(screen: wait(here.screen, fresh.screen),
                      control: here.control == .on || fresh.control == .on ? .on : .off,
                      keys: here.keys == .on || fresh.keys == .on ? .on : .off,
                      microphone: wait(here.microphone, fresh.microphone),
                      microphoneRefused: here.microphoneRefused && fresh.microphone != .on)
    }
}

/// What the setup window does to macOS, always after a click.
enum PermissionActions {
    /// Puts the app in the page's list. macOS shows a message of its own.
    static func ask(for permission: Permission) {
        switch permission {
        case .screen: DispatchQueue.global(qos: .userInitiated).async { _ = CGRequestScreenCaptureAccess() }
        case .control:
            _ = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue(): true] as CFDictionary)
        case .keys: DispatchQueue.global(qos: .userInitiated).async { _ = CGRequestPostEventAccess() }
        case .microphone: break
        }
    }

    static func resetArguments(_ permission: Permission, bundleID: String) -> [String]? {
        guard let name = permission.resetName, bundleID.contains("."), !bundleID.hasPrefix("-") else { return nil }
        return ["reset", name, bundleID]
    }

    /// Makes macOS forget its answer for this app ID only. Returns nil when that worked and the reason when it did
    /// not. It waits for the program to end, so call it off the main thread.
    static func reset(_ permission: Permission, bundleID: String) -> String? {
        guard let arguments = resetArguments(permission, bundleID: bundleID) else { return "there is nothing to reset" }
        let process = Process(), pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/tccutil")
        process.arguments = arguments
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = pipe
        process.standardError = pipe
        do { try process.run() } catch { return error.localizedDescription }
        let words = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        process.waitUntilExit()
        if process.terminationStatus == 0 { return nil }
        return "tccutil ended with \(process.terminationStatus): \(words)"
    }
}

/// The other copies of the app on this Mac. macOS finds an app by its ID, so it can open one of them instead of this one.
enum OtherCopies {
    static func registered(_ bundleID: String) -> [URL] {
        NSWorkspace.shared.urlsForApplications(withBundleIdentifier: bundleID)
    }

    /// The folders in the list that still exist, without this copy and without what is in the Trash already.
    static func among(_ apps: [URL], mine: URL = Bundle.main.bundleURL) -> [URL] {
        var seen = Set<String>()
        return apps.map { $0.resolvingSymlinksInPath().standardizedFileURL }.filter { app in
            var isFolder: ObjCBool = false
            return FileManager.default.fileExists(atPath: app.path, isDirectory: &isFolder) && isFolder.boolValue
                && !app.pathComponents.contains(".Trash") && !app.pathComponents.contains(".Trashes")
                && !isMine(app, mine: mine) && seen.insert(app.path).inserted
        }.sorted { $0.path < $1.path }
    }

    /// True for this copy, whatever way its path is written, and for a folder that holds it.
    static func isMine(_ app: URL, mine: URL = Bundle.main.bundleURL) -> Bool {
        let other = app.resolvingSymlinksInPath().standardizedFileURL, own = mine.resolvingSymlinksInPath().standardizedFileURL
        if own.path == other.path || own.path.hasPrefix(other.path + "/") { return true }
        func number(_ url: URL) -> NSObject? {
            (try? url.resourceValues(forKeys: [.fileResourceIdentifierKey]))?.fileResourceIdentifier as? NSObject
        }
        if let one = number(own), let two = number(other), one.isEqual(two) { return true }
        // macOS runs a downloaded app from a hidden copy of its folder. The folder it came from is this app too.
        return own.pathComponents.contains("AppTranslocation") && SetupRecord.build(of: other) == SetupRecord.thisBuild
    }

    static func trash(_ app: URL) -> String? {
        do {
            try FileManager.default.trashItem(at: app, resultingItemURL: nil)
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    /// A path the way a person reads it, with ~ for the home folder.
    static func short(_ app: URL, home: String = NSHomeDirectory()) -> String {
        app.path.hasPrefix(home + "/") ? "~" + app.path.dropFirst(home.count) : app.path
    }
}

/// The words macOS itself shows, read from its own files, so the setup window names a page the way this Mac does.
enum SystemText {
    private static let extensionFiles =
        "/System/Library/ExtensionKit/Extensions/SecurityPrivacyExtension.appex/Contents/Resources/"
    private static let pages = table(extensionFiles + "Localizable.loctable")
    private static let names = table(extensionFiles + "InfoPlist.loctable")
    private static let prompts = table("/System/Library/PrivateFrameworks/TCC.framework/Resources/Localizable.loctable")
    /// The small program that shows the message for Screen Recording and Accessibility.
    private static let messageFiles = "/System/Library/PrivateFrameworks/UniversalAccess.framework/Versions/A/Resources/"
        + "universalAccessAuthWarn.app/Contents/Resources/"
    private static let messages = table(messageFiles + "Localizable.loctable")
    private static let messageButtons = table(messageFiles + "SecurityWarning.loctable")

    static func privacy(_ key: String) -> String? { pages[key] }
    static var privacyTitle: String { names["CFBundleDisplayName"] ?? "Privacy & Security" }
    static func prompt(_ key: String) -> String? { prompts[key] }
    static func message(_ key: String) -> String? { messages[key] }
    static var openSettingsButton: String { messageButtons["933.title"] ?? "Open System Settings" }
    static var denyButton: String { messageButtons["940.title"] ?? "Deny" }

    /// The strings in the language the owner's Mac uses, or none when the file is missing or reads differently.
    private static func table(_ path: String) -> [String: String] {
        guard let data = FileManager.default.contents(atPath: path),
              let all = try? PropertyListSerialization.propertyList(from: data, format: nil) as? [String: Any] else { return [:] }
        let language = Bundle.preferredLocalizations(from: Array(all.keys), forPreferences: Locale.preferredLanguages).first
        let strings = (language.flatMap { all[$0] } ?? all["en"]) as? [String: Any]
        return (strings ?? [:]).compactMapValues { $0 as? String }
    }
}

/// Ends this copy of the app and opens it again.
enum Relaunch {
    /// The arguments for /bin/sh: it waits until the process is gone, then runs the opener with the rest.
    static func arguments(waitingFor process: pid_t, opener: [String]) -> [String] {
        ["-c", "while kill -0 \"$1\" 2>/dev/null; do sleep 0.1; done; shift; exec \"$@\"", "relaunch", String(process)] + opener
    }

    /// `open`, with the options this copy was started with.
    static func opener(app: URL, options: [String], home: URL?) -> [String] {
        var words = ["/usr/bin/open", "-n", app.path]
        if let home = home { words += ["--env", "LURCH_HOME=\(home.path)"] }
        return options.isEmpty ? words : words + ["--args"] + options
    }

    static func now(options: [String]) {
        if let folder = try? Identity.load().logFolder {
            SetupLog(folder).add(nil, "restart: this copy ends and opens again at \(Bundle.main.bundlePath)")
        }
        let shell = Process()
        shell.executableURL = URL(fileURLWithPath: "/bin/sh")
        shell.arguments = arguments(waitingFor: ProcessInfo.processInfo.processIdentifier,
                                    opener: opener(app: Bundle.main.bundleURL, options: options, home: Identity.chosenHome))
        shell.standardInput = FileHandle.nullDevice
        shell.standardOutput = FileHandle.nullDevice
        shell.standardError = FileHandle.nullDevice
        guard (try? shell.run()) != nil else { return NSSound.beep() }
        NSApp.terminate(nil)
    }
}
