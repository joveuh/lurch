// What the setup window shows: the row of steps, each step's words and buttons, and the drawings of System Settings.
import SwiftUI

enum Brand {
    static let ink = Color(red: 14 / 255, green: 16 / 255, blue: 20 / 255)
    static let signal = Color(red: 155 / 255, green: 242 / 255, blue: 92 / 255)
}

extension Color {
    /// For the text that matters less. The system's own secondary grey is too light on white to read easily.
    static let quiet = Color.primary.opacity(0.7)
}

/// What the views read, and the clicks they pass on.
final class SetupModel: ObservableObject {
    let app: String
    let icon: NSImage
    @Published var flow: SetupFlow
    @Published var tools: ToolReport?
    @Published var shortcut: String?        // "Control + Shift + Space"
    @Published var working = false          // a click is being carried out
    @Published var copies: [URL] = []       // the other copies of the app on this Mac
    @Published var copiesProblem: String?   // what macOS did not let the app move to the Trash
    let hasCertificate: Bool

    var onMain: () -> Void = {}
    var onSkip: () -> Void = {}
    var onChecks: (Bool) -> Void = { _ in }
    var onReveal: () -> Void = {}
    var onTrash: () -> Void = {}
    var onShow: (SetupStep) -> Void = { _ in }
    var onSettings: () -> Void = {}

    init(app: String, icon: NSImage, flow: SetupFlow, hasCertificate: Bool = SetupRecord.hasCertificate) {
        self.app = app
        self.icon = icon
        self.flow = flow
        self.hasCertificate = hasCertificate
    }

    static let installCommand = "brew install openclaw/tap/peekaboo"

    var readiness: Readiness { Readiness(flow.grants, tools) }

    var mainButton: String {
        switch flow.step {
        case .welcome: return "Get Started"
        case .screen, .control, .keys, .microphone:
            let permission = flow.step.permission!
            switch flow.grants[permission] {
            case .on: return "Continue"
            case .afterRestart: return "Restart \(app)"
            case .off:
                if permission == .microphone { return flow.grants.microphoneRefused ? openButton : "Allow the Microphone" }
                return flow.asksNext(permission) ? askButton(permission) : openButton
            }
        case .ready:
            switch readiness {
            case .permissionOff(let permission): return "Go to \(name(permission))"
            case .screenToolMissing: return "Copy the Command"
            case .noModel: return "Open Settings"
            case .notChecked, .typingOnly, .ready: return "Start Using \(app)"
            }
        }
    }

    let openButton = "Open System Settings"
    func askButton(_ permission: Permission) -> String { "Allow \(name(permission))" }

    func name(_ permission: Permission) -> String {
        switch permission {
        case .screen: return "Screen Recording"
        case .control: return "Accessibility"
        case .keys: return "Key Presses"
        case .microphone: return "Microphone"
        }
    }

    func name(_ step: SetupStep) -> String {
        switch step {
        case .welcome: return "Welcome"
        case .ready: return "Ready"
        default: return name(step.permission!)
        }
    }

    // -- the words of a permission step

    var title: String {
        switch flow.step {
        case .welcome: return "Welcome to \(app)"
        case .screen: return "Let \(app) see your screen"
        case .control: return "Let \(app) click and type"
        case .keys: return "Let \(app) press keys"
        case .microphone: return "Let \(app) hear you"
        case .ready:
            switch readiness {
            case .permissionOff(let permission): return "\(name(permission)) is still off"
            case .notChecked: return "The permissions are on"
            case .screenToolMissing: return "Install Peekaboo to finish"
            case .noModel: return "Pick a model to finish"
            case .typingOnly: return "\(app) is ready for typed tasks"
            case .ready: return "\(app) is ready"
            }
        }
    }

    var reason: String {
        switch flow.step {
        case .screen: return "\(app) takes pictures of the window it works in, to find what to click."
        case .control: return "\(app) moves the pointer, clicks and types for you."
        case .keys: return "Clicks are allowed on this Mac, but key presses are not yet."
        case .microphone: return "Then you can say a task out loud. Without it, you can still type one."
        default: return ""
        }
    }

    /// Where the switch is, by the names on this Mac.
    func place(_ permission: Permission) -> String {
        permission.listHeading.map { "in the first list, under “\($0)”" } ?? "in the list on the page “\(permission.pageName)”"
    }

    /// The steps follow what the app has done so far and what macOS answers. No step says where a switch stands,
    /// because no app can see that.
    var instructions: [String] {
        guard let permission = flow.step.permission else { return [] }
        let page = permission.pageName
        let restart = copies.isEmpty ? "When macOS asks, click \(quitButton). This window comes back by itself."
            : "When macOS asks, click \(laterButton). Then click Restart \(app) here, which opens this same copy."
        if flow.grants[permission] == .afterRestart {
            let own = "Click Restart \(app) below. It opens this same copy again, at this step."
            return copies.isEmpty ? [own, "If macOS asks to quit \(app), you can click \(quitButton) there instead."]
                : ["If macOS asks to quit \(app), click \(laterButton) there.", own]
        }
        switch permission {
        case .screen: return [start(permission), "Switch on \(app) \(place(permission)).", restart]
        case .control:
            let renamed = page == "Accessibility" ? "" : " It is the new name for Accessibility."
            return [start(permission), "Switch on \(app) \(place(permission)).\(renamed)", "If macOS asks, enter your password or use Touch ID."]
        case .keys: return [start(permission), "Switch \(app) off \(place(permission)), then on again."]
        case .microphone:
            if flow.grants.microphoneRefused {
                return ["Click \(openButton). The page “\(page)” opens.", "Switch on \(app) in the list.", restart]
            }
            return ["Click Allow the Microphone.", "macOS shows a message. Click \(allowButton) in it."]
        }
    }

    /// The first step: what to click, or what the last click did.
    private func start(_ permission: Permission) -> String {
        let message = "When macOS shows its message, click “\(SystemText.openSettingsButton)” in it."
        switch flow.done[permission] {
        case .askedMacOS?:
            let cleared = permission.resetName == nil ? "" : "cleared any earlier answer and "
            return "\(app) \(cleared)asked macOS for \(name(permission)). \(message) If no message comes, click \(openButton) below."
        case .openedPage?:
            return "\(app) opened the page “\(permission.pageName)”. The button below brings it to the front again."
        case nil:
            return flow.asksNext(permission) ? "Click \(askButton(permission)). \(message)"
                : "Click \(openButton). The page “\(permission.pageName)” opens."
        }
    }

    /// Instead of the steps, once there is nothing left to click.
    var onNote: String? {
        guard let permission = flow.step.permission, flow.grants[permission] == .on else { return nil }
        return "macOS answers On for this copy of \(app). Nothing is left to do on this step."
    }

    /// Why a permission that was on before has to be given again. nil when that did not happen.
    var newBuildNote: String? {
        guard let permission = flow.step.permission, flow.wasOnForAnotherBuild(permission) else { return nil }
        let given = "This permission was given to another build of \(app), and macOS "
        return given + (hasCertificate ? "answers Off for this one, so it has to be given again."
                        : "treats a build without a signing certificate as a new app, so it has to be given again.")
    }

    // -- behind "It still says Off"

    let checksLink = "It still says Off"
    var checksTitle: String { "If \(flow.step.permission.map(name) ?? "") still says Off" }
    var checks: [(symbol: String, text: String)] {
        guard let permission = flow.step.permission else { return [] }
        return [
            ("switch.2", "Find \(app) \(place(permission)). Its switch has to be on."),
            ("square.on.square", copies.isEmpty ? "macOS lists no other copy of \(app) on this Mac."
                : "\(copiesTitle) The button above moves \(copies.count == 1 ? "it" : "them") to the Trash."),
            ("minus.circle", "Select \(app) in the list and click the minus button under it. Then drag \(app)’s icon from the card into the list."),
        ]
    }

    // -- the other copies

    static let pathsShown = 3
    var copiesTitle: String {
        copies.count == 1 ? "1 other copy of \(app) is on this Mac." : "\(copies.count) other copies of \(app) are on this Mac."
    }
    let copiesReason = "macOS can give a permission to one copy and reopen another."
    func copyPaths(home: String = NSHomeDirectory()) -> [String] {
        let rest = copies.count - SetupModel.pathsShown
        return copies.prefix(SetupModel.pathsShown).map { OtherCopies.short($0, home: home) } + (rest > 0 ? ["and \(rest) more"] : [])
    }
    var trashButton: String {
        copies.count == 1 ? "Move the Other Copy to the Trash" : "Move the \(copies.count) Other Copies to the Trash"
    }
    /// Before the first permission step and on every one of them.
    var showsCopies: Bool { !copies.isEmpty && flow.step != .ready }

    // -- the words macOS uses

    var quitButton: String { SystemText.privacy("QUIT_APP") ?? "Quit & Reopen" }
    var laterButton: String { SystemText.privacy("QUIT_LATER") ?? "Later" }
    var allowButton: String { SystemText.prompt("REQUEST_ACCESS_ALLOW") ?? "Allow" }
    var refuseButton: String { SystemText.prompt("REQUEST_ACCESS_DENY") ?? "Don’t Allow" }
    var quitMessage: String {
        let own = flow.step == .microphone
            ? SystemText.privacy("MICROPHONE_QUIT_ALLOW_TITLE") ?? "“%@” will not have access to your microphone until it is quit."
            : SystemText.privacy("SCREEN_CAPTURE_QUIT_ALLOW_TITLE")
                ?? "“%@” may not be able to record the contents of your screen until it is quit."
        return own.replacingOccurrences(of: "%@", with: app)
    }
    var microphoneReason: String { Bundle.main.object(forInfoDictionaryKey: "NSMicrophoneUsageDescription") as? String ?? "" }
    var microphoneMessage: String {
        (SystemText.prompt("REQUEST_ACCESS_SERVICE_kTCCServiceMicrophone") ?? "Allow “%@” to access your microphone?")
            .replacingOccurrences(of: "%@", with: app)
    }

    /// The message macOS shows after the app asks for one of the permissions in System Settings.
    func askMessage(_ permission: Permission) -> String {
        let text: String
        switch permission {
        case .screen:
            text = SystemText.message("message.title.formatter.screencapture") ?? "“%@” would like to record this computer’s screen and audio."
        case .keys: text = SystemText.message("message.title.formatter.events") ?? "“%@” would like to control this computer."
        default: text = SystemText.message("message.title.formatter.accessibility") ?? "“%@” would like to control this computer."
        }
        return text.replacingOccurrences(of: "%@", with: app)
    }
}

// -- the window

struct SetupView: View {
    static let size = NSSize(width: 820, height: 500)         // the height grows when the words need more
    @ObservedObject var model: SetupModel

    var body: some View {
        VStack(spacing: 0) {
            StepRow(model: model).padding(.horizontal, 28).padding(.top, 14).padding(.bottom, 14)
            Divider()
            if model.showsCopies { CopiesNote(model: model).padding(.horizontal, 28).padding(.top, 20) }
            HStack(alignment: .top, spacing: 32) {
                VStack(alignment: .leading, spacing: 0) {
                    words
                    Spacer(minLength: 20)
                    footer
                }
                .frame(width: 350, alignment: .leading)
                picture.frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            .padding(28)
        }
        .frame(width: SetupView.size.width)
        .frame(minHeight: SetupView.size.height)
        .background(Color(nsColor: .windowBackgroundColor))
    }

    @ViewBuilder private var words: some View {
        Text(model.title).font(.system(size: 22, weight: .semibold)).accessibilityAddTraits(.isHeader)
        switch model.flow.step {
        case .welcome: WelcomeWords(model: model).padding(.top, 8)
        case .ready: ReadyWords(model: model).padding(.top, 8)
        default:
            Text(model.reason).font(.system(size: 13)).foregroundStyle(Color.quiet).padding(.top, 6)
                .fixedSize(horizontal: false, vertical: true)
            if let note = model.newBuildNote {
                Text(note).font(.system(size: 13)).foregroundStyle(Color.quiet).padding(.top, 10)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Group {
                if let note = model.onNote {
                    Text(note).font(.system(size: 13)).fixedSize(horizontal: false, vertical: true)
                } else if model.flow.showsChecks {
                    Checks(model: model)
                } else {
                    steps
                }
            }
            .padding(.top, 20)
        }
    }

    private var steps: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(Array(model.instructions.enumerated()), id: \.offset) { index, text in
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    NumberMark(number: index + 1)
                    Text(text).font(.system(size: 13)).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }

    @ViewBuilder private var footer: some View {
        VStack(alignment: .leading, spacing: 14) {
            if let permission = model.flow.step.permission {
                HStack(spacing: 14) {
                    StateLine(model: model, permission: permission)
                    if model.flow.offersChecks {
                        Button(model.flow.showsChecks ? "Show the steps" : model.checksLink) { model.onChecks(!model.flow.showsChecks) }
                            .buttonStyle(.link).font(.system(size: 13))
                    }
                }
            }
            HStack(spacing: 14) {
                Button(action: model.onMain) { Text(model.mainButton).padding(.horizontal, 6) }
                    .buttonStyle(.borderedProminent).controlSize(.large).keyboardShortcut(.defaultAction)
                    .disabled(model.working)
                if let permission = model.flow.step.permission, model.flow.grants[permission] != .on {
                    Button("Skip for Now", action: model.onSkip).buttonStyle(.link).font(.system(size: 13))
                }
            }
        }
    }

    @ViewBuilder private var picture: some View {
        switch model.flow.step {
        case .welcome: HeaderArt(icon: model.icon)
        case .ready: ToolList(model: model)
        case .microphone where !model.flow.grants.microphoneRefused: MicrophonePicture(model: model)
        default: PagePicture(model: model)
        }
    }
}

/// The 5 steps with the live state of each permission. A click opens a step.
private struct StepRow: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        HStack(spacing: 10) {
            ForEach(Array(model.flow.steps.enumerated()), id: \.element) { index, step in
                if index > 0 { Rectangle().fill(Color(nsColor: .separatorColor)).frame(height: 1).frame(maxWidth: .infinity) }
                let here = step == model.flow.step
                Button { model.onShow(step) } label: {
                    HStack(spacing: 6) {
                        mark(step, here: here)
                        Text(model.name(step)).font(.system(size: 13, weight: here ? .semibold : .regular))
                            .foregroundStyle(here ? Color.primary : Color.quiet)
                    }
                    .fixedSize().contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(label(step))
                .accessibilityAddTraits(here ? .isSelected : [])
            }
        }
    }

    private func isDone(_ step: SetupStep) -> Bool {
        switch step {
        case .welcome: return model.flow.step != .welcome
        case .ready: return model.flow.step == .ready && model.readiness == .ready
        default: return model.flow.grants[step.permission!] == .on
        }
    }

    @ViewBuilder private func mark(_ step: SetupStep, here: Bool) -> some View {
        if isDone(step) {
            Image(systemName: "checkmark.circle.fill").font(.system(size: 14)).foregroundStyle(.green)
        } else if here {
            Image(systemName: "circle.inset.filled").font(.system(size: 14)).foregroundStyle(Color.accentColor)
        } else {
            Image(systemName: "circle").font(.system(size: 14)).foregroundStyle(.tertiary)
        }
    }

    private func label(_ step: SetupStep) -> String {
        guard let permission = step.permission else { return model.name(step) }
        return "\(model.name(step)), \(model.flow.stateText(permission))"
    }
}

/// The same number stands beside a sentence and on the spot in the drawing the sentence is about.
struct NumberMark: View {
    let number: Int

    var body: some View {
        Text("\(number)").font(.system(size: 12, weight: .semibold)).monospacedDigit()
            .foregroundStyle(Color(nsColor: .windowBackgroundColor))
            .frame(width: 20, height: 20).background(Circle().fill(Color.primary))
            .accessibilityLabel("Step \(number)")
    }
}

private struct StateLine: View {
    @ObservedObject var model: SetupModel
    let permission: Permission

    var body: some View {
        HStack(spacing: 7) {
            switch model.flow.grants[permission] {
            case .on: Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
            case .afterRestart: Image(systemName: "arrow.clockwise.circle.fill").foregroundStyle(.orange)
            case .off: Image(systemName: "circle.dashed").foregroundStyle(Color.quiet)
            }
            Text("\(model.name(permission)): ") + Text(model.flow.stateText(permission)).fontWeight(.semibold)
        }
        .font(.system(size: 13))
        .accessibilityElement(children: .combine)
    }
}

/// 3 things to check, shown only after a click on "It still says Off".
private struct Checks: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(model.checksTitle).font(.system(size: 13, weight: .semibold))
            ForEach(Array(model.checks.enumerated()), id: \.offset) { _, check in
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    Image(systemName: check.symbol).font(.system(size: 13)).foregroundStyle(Color.accentColor).frame(width: 20)
                        .accessibilityHidden(true)
                    Text(check.text).font(.system(size: 13)).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

/// The other copies of the app on this Mac, where they are, and the 2 things to do about them.
private struct CopiesNote: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange).accessibilityHidden(true)
                (Text(model.copiesTitle).fontWeight(.semibold) + Text(" " + model.copiesReason))
                    .fixedSize(horizontal: false, vertical: true)
            }
            VStack(alignment: .leading, spacing: 3) {
                ForEach(model.copyPaths(), id: \.self) { Text($0).foregroundStyle(Color.quiet) }
            }
            .textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
            .help(model.copies.map(\.path).joined(separator: "\n"))
            if let problem = model.copiesProblem { Text(problem).fixedSize(horizontal: false, vertical: true) }
            HStack(spacing: 8) {
                Button("Show in Finder", action: model.onReveal)
                Button(model.trashButton, action: model.onTrash).disabled(model.working)
            }
            .padding(.top, 2)
        }
        .font(.system(size: 13))
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.orange.opacity(0.12)))
    }
}

// -- Welcome and Ready

private struct WelcomeWords: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            Text("Say what you want done, and \(model.app) does it on your Mac.")
                .font(.system(size: 13)).foregroundStyle(Color.quiet)
            VStack(alignment: .leading, spacing: 14) {
                row("display", "Screen Recording", "It sees the window it works in.")
                row("cursorarrow.rays", "Accessibility", "It clicks and types for you.")
                row("mic", "Microphone", "It hears what you ask for.")
            }
            Text("macOS lets you decide on each of these 3. The next steps show you where to click. "
                 + "\(model.app) looks at the screen only while it works on something you asked for.")
                .font(.system(size: 13)).foregroundStyle(Color.quiet)
        }
        .fixedSize(horizontal: false, vertical: true)
    }

    private func row(_ symbol: String, _ name: String, _ text: String) -> some View {
        HStack(spacing: 12) {
            Image(systemName: symbol).font(.system(size: 17)).foregroundStyle(Color.accentColor).frame(width: 26)
            VStack(alignment: .leading, spacing: 1) {
                Text(name).font(.system(size: 13, weight: .semibold))
                Text(text).font(.system(size: 13)).foregroundStyle(Color.quiet)
            }
        }
        .accessibilityElement(children: .combine)
    }
}

private struct ReadyWords: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            switch model.readiness {
            case .permissionOff(let permission):
                note(permission == .screen ? "\(model.app) can’t do a task until it can see your screen."
                     : "\(model.app) can’t do a task until it can click and type.")
            case .notChecked:
                note("\(model.app) is still starting. This page fills in by itself.")
            case .screenToolMissing:
                note("Peekaboo is a free program that reads the screen, clicks and types for \(model.app). "
                     + "Open Terminal, paste this command and press Return.")
                Text(SetupModel.installCommand).font(.system(size: 13, design: .monospaced)).textSelection(.enabled)
                    .padding(10).frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Color.primary.opacity(0.06)))
                note("This page changes by itself when Peekaboo is there.")
            case .noModel:
                note("The permissions are on. In Settings, pick the model that answers you, then come back to this window.")
            case .typingOnly:
                note(model.flow.grants.microphone == .on
                     ? "To say your tasks out loud, pick a speech model in Settings."
                     : "To say your tasks out loud, turn on the Microphone step above.")
                example("Try typing in the bubble")
            case .ready:
                if let shortcut = model.shortcut {
                    note("Press these keys together, then say what you want done.")
                    KeyCaps(shortcut: shortcut)
                } else {
                    note("Choose Start listening in the menu bar, then say what you want done.")
                }
                example("Try saying")
                if model.shortcut != nil { note("Press the same keys again to stop listening.") }
            }
        }
        .fixedSize(horizontal: false, vertical: true)
    }

    private func note(_ text: String) -> some View {
        Text(text).font(.system(size: 13)).foregroundStyle(Color.quiet)
    }

    private func example(_ lead: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            note(lead)
            Text("“Open Notes and write a shopping list with milk and eggs.”").font(.system(size: 15))
        }
    }
}

private struct KeyCaps: View {
    let shortcut: String

    var body: some View {
        HStack(spacing: 6) {
            ForEach(shortcut.components(separatedBy: " + "), id: \.self) { key in
                Text(key).font(.system(size: 15, weight: .medium)).padding(.horizontal, 12).frame(minWidth: 34, minHeight: 34)
                    .background(RoundedRectangle(cornerRadius: 7).fill(Color(nsColor: .controlBackgroundColor))
                        .shadow(color: .black.opacity(0.25), radius: 0.5, y: 1))
                    .overlay(RoundedRectangle(cornerRadius: 7).strokeBorder(Color.primary.opacity(0.18)))
            }
        }
        .accessibilityElement(children: .ignore).accessibilityLabel(shortcut)
    }
}

private struct ToolList: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("What \(model.app) works with").font(.system(size: 13, weight: .semibold))
            VStack(spacing: 0) {
                if let tools = model.tools {
                    line("Answers you", tools.answering)
                    Divider().padding(.leading, 40)
                    line("Turns speech into words", tools.speech)
                    Divider().padding(.leading, 40)
                    line("Reads the screen, clicks and types", tools.screenTool)
                } else {
                    Text("\(model.app) is still starting. This list fills in by itself.")
                        .font(.system(size: 13)).foregroundStyle(Color.quiet)
                        .frame(maxWidth: .infinity, alignment: .leading).padding(14)
                }
            }
            .background(RoundedRectangle(cornerRadius: 10).fill(Color.primary.opacity(0.05)))
            if let tools = model.tools, !(tools.answering.ok && tools.speech.ok), model.readiness != .noModel {
                Button("Open Settings", action: model.onSettings).buttonStyle(.link).font(.system(size: 13))
            }
            Spacer()
        }
        .padding(.top, 4)
    }

    private func line(_ name: String, _ value: ToolReport.Line) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Image(systemName: value.ok ? "checkmark.circle.fill" : "exclamationmark.circle.fill")
                .foregroundStyle(value.ok ? .green : .orange).frame(width: 16)
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(.system(size: 13, weight: .medium))
                Text(value.text).font(.system(size: 13)).foregroundStyle(Color.quiet)
                    .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 14).padding(.vertical, 11)
        .accessibilityElement(children: .combine)
    }
}

/// The app's icon with sound going out from it, on the app's own dark colour.
private struct HeaderArt: View {
    let icon: NSImage

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12).fill(Brand.ink)
            ForEach(0..<4) { ring in
                Circle().strokeBorder(Brand.signal.opacity(0.5 - Double(ring) * 0.12), lineWidth: 1.5)
                    .frame(width: 170 + CGFloat(ring) * 62, height: 170 + CGFloat(ring) * 62)
            }
            Image(nsImage: icon).resizable().interpolation(.high).frame(width: 128, height: 128)
        }
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Color.primary.opacity(0.12)))
        .accessibilityHidden(true)
    }
}
