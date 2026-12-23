// The checks of the setup window, the small card, the menus and the restart. Every permission state here is made up,
// except the 1 line that says what macOS answers this process. Nothing is asked for, reset or opened.
import SwiftUI

extension SelfTest {
    static func setup(_ identity: Identity, _ home: URL) {
        NSApplication.shared.setActivationPolicy(.prohibited)        // menus and views need it. No Dock icon, no menu bar.
        everyMix()
        movingOn()
        firstClicks()
        words(identity)
        lastStep()
        remembering(home.appendingPathComponent("setup-check", isDirectory: true))
        logFile(home.appendingPathComponent("setup-log-check", isDirectory: true))
        wholeWindow(identity)
        clicks(identity, home.appendingPathComponent("setup-copies-check", isDirectory: true))
        cardPlaces()
        cardPresses(identity)
        systemPages()
        commands(identity)
        menus(identity)
    }

    // -- the rules

    private static let states: [Access] = [.off, .on, .afterRestart]

    /// All 24 mixes that can happen: Screen Recording has 3 states, the other 3 permissions have 2.
    private static var mixes: [Grants] {
        states.flatMap { screen in
            [Access.off, .on].flatMap { control in
                [Access.off, .on].flatMap { keys in
                    [Access.off, .on].map { Grants(screen: screen, control: control, keys: keys, microphone: $0) }
                }
            }
        }
    }

    private static func everyMix() {
        var wrong: [String] = []
        let finished = SetupRecord(finished: true)
        for mix in mixes {
            let needed: [SetupStep] = (mix.screen == .on ? [] : [.screen]) + (mix.control == .on ? [] : [.control])
            let keys: [SetupStep] = mix.control == .on && mix.keys == .off ? [.keys] : []
            let voice: [SetupStep] = mix.microphone == .on ? [] : [.microphone]

            if SetupFlow.opening(SetupRecord(), mix, asked: false) != .welcome { wrong.append("first launch with \(mix)") }
            if SetupFlow.opening(finished, mix, asked: false) != needed.first { wrong.append("later launch with \(mix)") }
            let asked = SetupFlow.opening(finished, mix, asked: true)
            let expected = needed.first ?? (mix.keys == .off ? .keys : voice.first ?? .ready)
            if asked != expected { wrong.append("menu item with \(mix)") }

            var flow = SetupFlow(step: .welcome, grants: mix, record: SetupRecord(), build: "a"), walked: [SetupStep] = []
            while flow.step != .ready, walked.count < 9 {
                flow.goOn()
                walked.append(flow.step)
            }
            if walked != needed + keys + voice + [.ready] { wrong.append("steps \(walked) with \(mix)") }
            if flow.record.finished != needed.isEmpty { wrong.append("finished is \(flow.record.finished) with \(mix)") }
        }
        check(wrong.isEmpty, "the setup window opens at the right step and shows only the steps still needed, in all \(mixes.count) mixes "
              + "of permissions", wrong.joined(separator: "; "))
    }

    private static func movingOn() {
        let start = Date()
        func after(_ seconds: Double) -> Date { start.addingTimeInterval(seconds) }
        let seen = Grants(screen: .on), all = Grants(screen: .on, control: .on, keys: .on)

        var flow = SetupFlow(step: .screen, grants: Grants(), record: SetupRecord(), build: "a")
        let waits = !flow.take(Grants(), at: after(1)) && flow.step == .screen
        let told = flow.take(seen, at: after(2)), stays = flow.step == .screen
        flow.take(seen, at: after(2.5))
        let staysStill = flow.step == .screen
        flow.take(seen, at: after(3))
        check(waits && told && stays && staysStill && flow.step == .control,
              "the window moves on by itself 1 second after a permission turns on, and not before")

        flow = SetupFlow(step: .screen, grants: Grants(), record: SetupRecord(), build: "a")
        for second in 1...30 { flow.take(Grants(screen: .afterRestart), at: after(Double(second))) }
        let held = flow.step == .screen && flow.record.step == .screen
        let back = SetupFlow.opening(flow.record, seen, asked: false)
        flow = SetupFlow(step: back ?? .ready, grants: seen, record: flow.record, build: "a")
        let toldAgain = flow.take(seen, at: after(40))
        flow.take(seen, at: after(41))
        check(held && back == .screen && toldAgain && flow.step == .control,
              "Screen Recording waits for the restart, and the app comes back to that step and moves on from it")

        flow = SetupFlow(step: .control, grants: seen, record: SetupRecord(), build: "a")
        for second in 1...3 { flow.take(Grants(screen: .on, control: .on), at: after(Double(second))) }
        let asksForKeys = flow.step == .keys && flow.steps.count == 6
        for second in 4...6 { flow.take(all, at: after(Double(second))) }
        check(asksForKeys && flow.step == .microphone && flow.steps.count == 5,
              "a step for key presses shows only when clicks are allowed and keys are not")

        flow = SetupFlow(step: .microphone, grants: all, record: SetupRecord(), build: "a")
        flow.show(.screen)
        for second in 1...30 { flow.take(all, at: after(Double(second))) }
        let stayed = flow.step == .screen
        flow.goOn()
        check(stayed && flow.step == .microphone, "a step opened by hand stays until Continue is clicked")

        let lost = Grants.joined(here: Grants(), fresh: Grants(screen: .on, control: .on, keys: .on, microphone: .on))
        let kept = Grants.joined(here: all, fresh: nil)
        check(lost == Grants(screen: .afterRestart, control: .on, keys: .on, microphone: .afterRestart) && kept == all,
              "a permission that only a newly started program has asks for a restart where 1 is needed")
    }

    private static func firstClicks() {
        var flow = SetupFlow(step: .screen, grants: Grants(), record: SetupRecord(), build: "a")
        let before = flow.asksNext(.screen) && flow.asksNext(.control) && !flow.asksNext(.microphone) && !flow.offersChecks
        flow.showChecks(true)
        let shut = !flow.showsChecks
        flow.did(.askedMacOS, for: .screen)
        let after = !flow.asksNext(.screen) && flow.asksNext(.control)
        let again = SetupFlow(step: .screen, grants: Grants(), record: flow.record, done: flow.done, build: "a")
        check(before && after && !again.asksNext(.screen), "the main button may ask macOS 1 time for each permission in a launch, "
              + "also when the window is closed and opened again")
        let offered = flow.offersChecks && !flow.showsChecks
        flow.showChecks(true)
        let open = flow.showsChecks
        flow.take(Grants(screen: .on), at: Date())
        check(shut && offered && open && !flow.showsChecks && !flow.offersChecks,
              "the link \"It still says Off\" shows after the first click, opens only by a click, and goes when the permission is on")

        flow = SetupFlow(step: .keys, grants: Grants(screen: .on, control: .on), record: SetupRecord(), build: "a")
        let keys = flow.asksNext(.keys)
        flow.did(.openedPage, for: .control)
        check(keys && !flow.asksNext(.keys), "macOS is not asked for key presses over the page this app opened for Accessibility")

        let older = SetupRecord(finished: true, builds: ["control": "older"])
        flow = SetupFlow(step: .control, grants: Grants(screen: .on), record: older, build: "newer")
        let same = SetupFlow(step: .control, grants: Grants(screen: .on), record: older, build: "older")
        check(flow.wasOnForAnotherBuild(.control) && !same.wasOnForAnotherBuild(.control) && flow.stateText(.control) == "Off",
              "a permission that another build had is told apart from one that was never on")
    }

    /// Every sentence the window and the card show for a state.
    private static func shown(_ model: SetupModel) -> [String] {
        [model.title, model.reason, model.mainButton, model.newBuildNote ?? "", model.onNote ?? "", model.checksTitle, PointerCardView.title(model)]
            + model.instructions + model.checks.map(\.text) + (model.flow.step.permission.map { [model.flow.stateText($0)] } ?? [])
    }

    private static func words(_ identity: Identity) {
        let icon = NSImage(size: NSSize(width: 1, height: 1)), start = Date()
        func model(_ step: SetupStep, _ grants: Grants, _ record: SetupRecord = SetupRecord(), certificate: Bool = false,
                   done: SetupFlow.Done? = nil) -> SetupModel {
            var flow = SetupFlow(step: step, grants: grants, record: record, build: "this")
            if let done = done, let permission = step.permission { flow.did(done, for: permission) }
            return SetupModel(app: identity.name, icon: icon, flow: flow, hasCertificate: certificate)
        }
        let seen = Grants(screen: .on), clicks = Grants(screen: .on, control: .on)
        let dones: [SetupFlow.Done?] = [nil, .askedMacOS, .openedPage]
        let every = [(SetupStep.screen, Grants()), (.screen, Grants(screen: .afterRestart)), (.control, seen), (.keys, clicks)].flatMap { step, grants in
            dones.map { model(step, grants, done: $0) }
        }

        var changed: [String] = []
        for model in every {
            let first = shown(model)
            for hour in 0...24 { model.flow.take(model.flow.grants, at: start.addingTimeInterval(Double(hour) * 3600)) }
            if shown(model) != first || model.flow.showsChecks { changed.append("\(model.flow.step)") }
        }
        check(changed.isEmpty, "no sentence changes in 24 hours while macOS's answer stays the same, in \(every.count) states",
              changed.joined(separator: ", "))

        let everything = every.flatMap(shown).joined(separator: " ")
        let banned = ["at the top", "Already switched on", "new to macOS", "Reset", "is switched on"].filter { everything.contains($0) }
        check(banned.isEmpty, "no sentence says where the switch stands, offers a reset or says \"at the top\"", banned.joined(separator: ", "))

        let screen = model(.screen, Grants()), control = model(.control, seen)
        let list = "Switch on \(identity.name) " + (Permission.screen.listHeading.map { "in the first list, under “\($0)”." }
            ?? "in the list on the page “\(Permission.screen.pageName)”.")
        check(screen.instructions[1] == list && PointerCardView.title(screen) == list,
              "the window and the card name the list by its heading: \"\(list)\"", screen.instructions[1])
        let page = "Switch on \(identity.name) in the list on the page “\(Permission.control.pageName)”."
        check(control.instructions[1].hasPrefix(page) && PointerCardView.title(control) == page
              && control.instructions[1].contains("new name for Accessibility") == (Permission.control.pageName != "Accessibility"),
              "the Accessibility step names its page, and says that it is the new name where macOS renamed it")

        let own = "“\(SystemText.openSettingsButton)”"
        let asked = model(.control, seen, done: .askedMacOS), opened = model(.control, seen, done: .openedPage)
        check(control.mainButton == "Allow Accessibility" && control.instructions[0].contains(own)
              && asked.mainButton == "Open System Settings" && asked.instructions[0].contains(own)
              && asked.instructions[0].contains("If no message comes, click Open System Settings below.")
              && opened.mainButton == "Open System Settings" && !opened.instructions[0].contains("message"),
              "before and after the click the first step names macOS's own button \(own), and then what to click if no message comes",
              asked.instructions[0])

        let older = SetupRecord(builds: ["control": "another"])
        let adHoc = model(.control, seen, older).newBuildNote ?? "", signed = model(.control, seen, older, certificate: true).newBuildNote ?? ""
        check(adHoc.contains("without a signing certificate as a new app") && !signed.isEmpty && !signed.contains("without")
              && control.newBuildNote == nil && model(.control, clicks, older).newBuildNote == nil,
              "a permission that another build had gets 1 sentence about it, and the sentence about certificates only in a build without one", signed)

        let restart = model(.screen, Grants(screen: .afterRestart))
        let one = model(.screen, Grants(screen: .afterRestart))
        one.copies = [URL(fileURLWithPath: "/a/An App.app")]
        check(restart.mainButton == "Restart \(identity.name)" && restart.instructions[1].contains(restart.quitButton)
              && one.mainButton == restart.mainButton && !one.instructions.joined().contains(one.quitButton) && one.instructions[0].contains(one.laterButton),
              "after Screen Recording is on the window has its own Restart button, and with another copy it sends nobody to \(restart.quitButton)")

        let on = model(.screen, seen)
        check(on.onNote != nil && screen.onNote == nil && restart.onNote == nil && on.mainButton == "Continue",
              "a step whose permission is on says so and shows no steps")

        let home = "/Users/someone"
        one.copies = (1...5).map { URL(fileURLWithPath: "\(home)/\($0)/An App.app") }
        check(one.copyPaths(home: home) == ["~/1/An App.app", "~/2/An App.app", "~/3/An App.app", "and 2 more"]
              && one.copiesTitle == "5 other copies of \(identity.name) are on this Mac." && one.trashButton == "Move the 5 Other Copies to the Trash"
              && one.showsCopies && !restart.showsCopies && one.checks[1].text.contains("5 other copies"),
              "other copies are counted, 3 of their paths are shown, and the Trash button says how many it moves")
    }

    private static func lastStep() {
        let all = Grants(screen: .on, control: .on, keys: .on, microphone: .on)
        let quiet = Grants(screen: .on, control: .on, keys: .on)
        let claude: [String: Any] = ["answering": ["label": "Claude Opus", "where": "Anthropic"]]
        let unpicked: [String: Any] = ["answering": ["label": "No local model picked", "where": ""]]
        let speech: [String: Any] = ["chosen": "m", "now": "It works.", "models": [["id": "m", "downloaded": true]]]
        let absent: [String: Any] = ["chosen": "m", "now": "It is gone.", "models": [["id": "m", "downloaded": false]]]
        let good = ToolReport(settings: claude, speech: speech, screenTool: true)
        let cases: [(Readiness, Grants, ToolReport?)] = [
            (.ready, all, good), (.notChecked, all, nil), (.typingOnly, quiet, good),
            (.typingOnly, all, ToolReport(settings: claude, speech: absent, screenTool: true)),
            (.ready, all, ToolReport(settings: claude.merging(["transcribe_cmd": ["whisper"]]) { $1 }, speech: [:], screenTool: true)),
            (.noModel, all, ToolReport(settings: unpicked, speech: speech, screenTool: true)),
            (.screenToolMissing, all, ToolReport(settings: unpicked, speech: speech, screenTool: false)),
            (.permissionOff(.screen), Grants(control: .on), good), (.permissionOff(.control), Grants(screen: .on), good),
            (.permissionOff(.screen), Grants(screen: .afterRestart, control: .on), good),
        ]
        let wrong = cases.filter { Readiness($0.1, $0.2) != $0.0 }.map { "\($0.0)" }
        check(wrong.isEmpty, "the last step says ready only when the permissions, the model, the speech model and Peekaboo are there",
              wrong.joined(separator: ", "))
    }

    private static func remembering(_ folder: URL) {
        defer { try? FileManager.default.removeItem(at: folder) }
        let fresh = SetupRecord.load(from: folder)
        let record = SetupRecord(finished: true, step: .control, builds: ["screen": "abc"], paths: ["screen": "/a/An App.app"])
        record.save(in: folder)
        let back = SetupRecord.load(from: folder)
        try? Data(#"{"finished":true,"builds":{"screen":"abc"}}"#.utf8).write(to: folder.appendingPathComponent("setup.json"))
        let old = SetupRecord.load(from: folder)
        var flow = SetupFlow(step: .screen, grants: Grants(), record: old, build: "new", path: "/b/An App.app")
        flow.take(Grants(screen: .on), at: Date())
        check(old == SetupRecord(finished: true, builds: ["screen": "abc"]) && flow.record.builds == ["screen": "new"]
              && flow.record.paths == ["screen": "/b/An App.app"],
              "setup.json from an older build is still read, and it then gets this copy's path beside its code hash")
        try? Data("not json".utf8).write(to: folder.appendingPathComponent("setup.json"))
        check(fresh == SetupRecord() && back == record && SetupRecord.load(from: folder) == SetupRecord(),
              "setup.json keeps the step, the builds and their paths, and a damaged file counts as a first launch")
        check(SetupRecord.thisBuild.count == 40, "the app knows its own build (\(SetupRecord.thisBuild.prefix(8)))", SetupRecord.thisBuild)
    }

    private static func logFile(_ folder: URL) {
        defer { try? FileManager.default.removeItem(at: folder) }
        let log = SetupLog(folder)
        log.add(.screen, "a line\nin 2 parts", at: Date(timeIntervalSince1970: 0))
        let first = (try? String(contentsOf: log.file, encoding: .utf8)) ?? ""
        let parts = first.components(separatedBy: "\t")
        check(parts.count == 3 && ISO8601DateFormatter().date(from: parts[0]) == Date(timeIntervalSince1970: 0) && parts[1] == "screen"
              && parts[2] == "a line in 2 parts\n", "setup.log gets 1 line per event with the time, the permission and the event", first)
        try? Data(String(repeating: "an older line\n", count: SetupLog.limit / 14).utf8).write(to: log.file)
        log.add(nil, "the newest line")
        let text = (try? String(contentsOf: log.file, encoding: .utf8)) ?? ""
        check(text.utf8.count < SetupLog.limit && text.utf8.count > SetupLog.limit / 3 && text.hasPrefix("an older line\n")
              && text.hasSuffix("\tapp\tthe newest line\n"), "setup.log stays under \(SetupLog.limit / 1000) KB and keeps its newest lines",
              "\(text.utf8.count) bytes")
    }

    // -- the window itself, never shown, with stand-ins for everything it would do to macOS

    /// What macOS would tell this copy, or a newly started one, about a made-up state.
    private static func answer(_ state: Grants, newCopy: Bool) -> Grants {
        var grants = state
        if state.screen == .afterRestart { grants.screen = newCopy ? .on : .off }
        return grants
    }

    /// Waits until the window has carried out a click.
    private static func settle(_ model: SetupModel) {
        let limit = Date().addingTimeInterval(4)
        repeat { RunLoop.main.run(until: Date().addingTimeInterval(0.05)) } while model.working && Date() < limit
        RunLoop.main.run(until: Date().addingTimeInterval(0.1))
    }

    /// Stand-ins that do nothing, on made-up permissions.
    private static func standIns(_ here: @escaping () -> Grants, _ fresh: @escaping () -> Grants?) -> SetupActions {
        var actions = SetupActions()
        actions.here = here
        actions.fresh = fresh
        actions.ask = { _ in }
        actions.openPage = { _ in true }
        actions.askForMicrophone = { _ in }
        actions.reset = { _, _ in nil }
        actions.copies = { _ in [] }
        actions.trash = { _ in "the self-test moves nothing" }
        actions.reveal = { _ in }
        actions.copy = { _ in }
        actions.onScreen = false
        return actions
    }

    private static func clicks(_ identity: Identity, _ folder: URL) {
        let record = identity.logFolder.appendingPathComponent("setup.json"), logFile = SetupLog(identity.logFolder).file
        defer { for file in [record, logFile, folder] { try? FileManager.default.removeItem(at: file) } }
        func window(_ actions: SetupActions, at step: SetupStep) -> SetupWindow {
            try? FileManager.default.removeItem(at: record)
            let window = SetupWindow(identity: identity, actions: actions)
            window.open(asked: false)
            window.model.onShow(step)
            return window
        }
        func lines() -> [String] { ((try? String(contentsOf: logFile, encoding: .utf8)) ?? "").components(separatedBy: "\n") }
        func wait(_ seconds: Double = 4, _ done: () -> Bool) -> Bool {
            let limit = Date().addingTimeInterval(seconds)
            while !done(), Date() < limit { RunLoop.main.run(until: Date().addingTimeInterval(0.02)) }
            return done()
        }

        // -- a first click that can't end in a question
        for (name, step, fresh, problem, wanted) in [
            ("a failed reset opens the page and asks nothing", SetupStep.control, Grants(), "tccutil ended with 1: no", ["reset", "page"]),
            ("a newly started copy that gives no answer means no reset and no question, and the page opens", .control, nil, nil, ["page"]),
            ("nothing is reset, asked or opened when macOS already says yes to a newly started copy", .screen, Grants(screen: .on), nil, []),
            ("the key presses step asks macOS and resets nothing", .keys, Grants(), nil, ["ask"]),
        ] as [(String, SetupStep, Grants?, String?, [String])] {
            var done: [String] = []
            var actions = standIns({ Grants() }, { fresh })
            actions.interval = 30           // the click asks for a fresh answer itself
            actions.reset = { _, _ in DispatchQueue.main.sync { done.append("reset") }; return problem }
            actions.ask = { _ in done.append("ask") }
            actions.openPage = { _ in done.append("page"); return true }
            let window = window(actions, at: step)
            window.model.onMain()
            settle(window.model)
            check(done == wanted, name, "\(done)")
            window.close()
        }

        // -- the 2 ways an answer can change, at the speed the real window reads
        for newCopy in [false, true] {
            var now = Grants()
            let window = window(standIns({ newCopy ? Grants() : now }, { DispatchQueue.main.sync { now } }), at: .control)
            _ = wait(1.3) { false }
            let began = Date()
            now.control = .on
            let on = wait { window.model.flow.stateText(.control) == "On" }
            let took = Date().timeIntervalSince(began)
            check(on && took < 1.5, "the state turns to On \(String(format: "%.1f", took)) seconds after macOS "
                  + (newCopy ? "says yes to a newly started copy" : "says yes to this copy"))
            window.close()
        }
        let began = Date()
        for _ in 0..<3 { _ = Grants.fresh() }
        say("PASS", "information only: asking a newly started copy takes \(String(format: "%.2f", Date().timeIntervalSince(began) / 3)) seconds here")

        // -- the other copies
        let files = FileManager.default
        let apps = (1...4).map { folder.appendingPathComponent("\($0)/An App.app", isDirectory: true) }
        for app in apps { try? files.createDirectory(at: app, withIntermediateDirectories: true) }
        let link = folder.appendingPathComponent("this copy by another name.app"), mine = Bundle.main.bundleURL
        try? files.createSymbolicLink(at: link, withDestinationURL: mine)
        let trashed = folder.appendingPathComponent(".Trash/An App.app", isDirectory: true)
        try? files.createDirectory(at: trashed, withIntermediateDirectories: true)
        let gone = folder.appendingPathComponent("gone/An App.app"), all = apps + [link, mine, trashed, gone, apps[0]]
        check(OtherCopies.among(all).map(\.lastPathComponent).count == 4 && !OtherCopies.among(all).contains { OtherCopies.isMine($0) }
              && OtherCopies.isMine(link) && OtherCopies.isMine(mine.deletingLastPathComponent()),
              "the other copies leave out this copy by any name, folders that are gone, what is in the Trash and doubles",
              "\(OtherCopies.among(all).map(\.path))")

        var moved: [URL] = [], shown: [URL] = [], refuses = true
        var actions = standIns({ Grants() }, { Grants() })
        actions.copies = { _ in all }
        actions.reveal = { shown = $0 }
        actions.trash = { app in
            DispatchQueue.main.sync { moved.append(app) }
            if refuses, app.path.contains("/4/") { return "not allowed" }
            try? files.removeItem(at: app)
            return nil
        }
        let window = window(actions, at: .screen), model = window.model
        let found = wait { model.copies.count == 4 }
        let untouched = moved.isEmpty
        let grown = wait { window.height > SetupView.size.height + 100 }
        model.onReveal()
        model.copies.append(mine)               // even if this copy got into the list, the button leaves it alone
        model.onTrash()
        settle(model)
        let left = wait { model.copies.count == 1 } && model.copiesProblem != nil
        refuses = false
        model.onTrash()
        settle(model)
        check(found && untouched && shown.count == 4 && moved.count == 5 && !moved.contains { OtherCopies.isMine($0) }
              && left && wait { model.copies.isEmpty } && model.copiesProblem == nil && files.fileExists(atPath: mine.path),
              "the Trash button moves the other copies only after a click, never this copy, and says so when macOS refuses 1",
              "\(moved.map(\.path)), \(model.copies.count) left")

        check(grown && wait { window.height == SetupView.size.height },
              "the window grows for the note about other copies and goes back to its own height without it", "\(window.height)")

        // -- what the log says about all of this
        model.onMain()
        settle(model)
        model.onMain()
        window.close()
        let log = lines()
        let wanted = ["\tapp\tlaunch: \(Bundle.main.bundlePath), build \(SetupRecord.thisBuild)", "\tapp\tother copies on this Mac: 4: ",
                      "\tapp\tother copies on this Mac: 0", "\tapp\tmoved to the Trash: ", "it failed, not allowed",
                      "\tscreen\tclicked the button Allow Screen Recording", "\tscreen\treset ScreenCapture for \(identity.bundleID): it worked",
                      "\tscreen\tasked macOS", "\tscreen\tclicked the button Open System Settings",
                      "\tscreen\topened the page Privacy_ScreenCapture", "\tcontrol\treset Accessibility for \(identity.bundleID): it failed, tccutil",
                      "\tcontrol\tmacOS answers this copy off, and a newly started copy off", "\tcontrol\tmacOS answers this copy on",
                      "\tcontrol\tmacOS answers this copy off, and a newly started copy on"]
        let missing = wanted.filter { text in !log.contains { $0.contains(text) } }
        check(missing.isEmpty, "setup.log has the launch, the other copies, each click with what it did, and each change in macOS's answers",
              missing.joined(separator: " | "))
        say("PASS", "information only: the last lines of that log are\n" + log.suffix(8).map { "     " + $0 }.joined(separator: "\n"))
    }

    private static func wholeWindow(_ identity: Identity) {
        let file = identity.logFolder.appendingPathComponent("setup.json")
        try? FileManager.default.removeItem(at: file)
        defer { try? FileManager.default.removeItem(at: file) }
        var now = Grants(), log: [String] = []
        var actions = SetupActions()
        actions.here = { answer(now, newCopy: false) }
        actions.fresh = { DispatchQueue.main.sync { answer(now, newCopy: true) } }
        actions.copies = { _ in [] }
        actions.trash = { _ in "the self-test moves nothing" }
        actions.reveal = { _ in }
        actions.ask = { log.append("ask \($0.rawValue)") }
        // the part after the "?", cut out by hand: on macOS 15, URL.query gives nothing for an address without "//"
        actions.openPage = { log.append($0.absoluteString.components(separatedBy: "?").last ?? ""); return true }
        actions.askForMicrophone = { done in log.append("ask microphone"); now.microphone = .on; done() }
        actions.reset = { permission, bundleID in DispatchQueue.main.sync { log.append("reset \(permission.rawValue) \(bundleID)") }; return nil }
        actions.copy = { log.append($0) }
        actions.onScreen = false
        actions.interval = 0.05
        let window = SetupWindow(identity: identity, actions: actions), model = window.model
        var closed = 0, restarts = 0
        window.onClose = { closed += 1 }
        window.onRestart = { restarts += 1 }
        window.readTools = { $0(ToolReport(settings: ["answering": ["label": "Claude", "where": "Anthropic"]],
                                           speech: ["chosen": "m", "models": [["id": "m", "downloaded": true]]], screenTool: true)) }
        func wait(_ step: SetupStep) -> Bool {
            let limit = Date().addingTimeInterval(4)
            while model.flow.step != step, Date() < limit { RunLoop.main.run(until: Date().addingTimeInterval(0.02)) }
            return model.flow.step == step
        }

        window.open(asked: false)
        let opened = window.isOpen && model.flow.step == .welcome
        model.onMain()
        model.onMain()
        settle(model)
        check(opened && log == ["reset screen \(identity.bundleID)", "ask screen"],
              "a first launch opens the window; the first click resets only \(identity.bundleID), asks macOS and opens no page", "\(log)")
        model.onMain()
        model.onMain()
        settle(model)
        check(log.dropFirst(2) == ["Privacy_ScreenCapture", "Privacy_ScreenCapture"], "every later click only opens the page", "\(log)")

        now.screen = .afterRestart
        RunLoop.main.run(until: Date().addingTimeInterval(0.2))
        let offered = model.mainButton == "Restart \(identity.name)"
        model.onMain()
        now.screen = .on
        let toControl = wait(.control)
        now.control = .on
        now.keys = .on
        let toMicrophone = wait(.microphone)
        model.onMain()
        let toReady = wait(.ready)
        RunLoop.main.run(until: Date().addingTimeInterval(0.2))
        let ready = model.readiness == .ready && model.mainButton == "Start Using \(identity.name)"
        model.onMain()
        check(offered && restarts == 1 && toControl && toMicrophone && toReady && ready && log.last == "ask microphone"
              && closed == 1 && !window.isOpen,
              "the window goes through all 5 steps by itself as the permissions turn on, and its last button closes it",
              "\(model.flow.step), closed \(closed) times, \(log)")

        window.open(asked: false)
        let staysShut = !window.isOpen
        now.screen = .off
        window.open(asked: false)
        check(staysShut && window.isOpen && model.flow.step == .screen,
              "a later launch opens the window only when Screen Recording or Accessibility is off")
        now = Grants(screen: .on, control: .on, keys: .on, microphone: .on)
        window.close()
        window.open(asked: true)
        check(window.isOpen && model.flow.step == .ready, "the menu item opens the window even when everything is on")
        window.close()
    }

    // -- the small card

    private static func cardPlaces() {
        let screen = CGRect(x: 0, y: 0, width: 1440, height: 870), second = CGRect(x: 1440, y: 200, width: 1920, height: 1050)
        let card = CGSize(width: 268, height: 120)
        func place(_ window: CGRect) -> (frame: CGRect, side: CardPlace.Side) {
            CardPlace.frame(card: card, beside: window, on: [screen, second])
        }
        let middle = CGRect(x: 300, y: 100, width: 720, height: 700)
        let right = place(middle), left = place(middle.offsetBy(dx: 420, dy: 0))
        let wide = place(CGRect(x: 100, y: 50, width: 1240, height: 780)), other = place(middle.offsetBy(dx: 1500, dy: 200))
        check(right.side == .right && right.frame.minX == middle.maxX + 10 && left.side == .left && left.frame.maxX == 710
              && wide.side == .inside && other.side == .right && second.contains(other.frame),
              "the card goes right of System Settings, else left of it, else over its corner, on the same screen")
        let places = stride(from: -400, through: 3200, by: 40).flatMap { x in
            stride(from: -300, through: 1200, by: 60).map { place(CGRect(x: x, y: $0, width: 720, height: 600)).frame }
        }
        check(places.allSatisfy { screen.contains($0) || second.contains($0) },
              "the card is wholly on a screen for \(places.count) positions of the System Settings window")
        check(CardPlace.flipped(CGRect(x: 10, y: 30, width: 5, height: 100), mainHeight: 900) == CGRect(x: 10, y: 770, width: 5, height: 100),
              "a window's place is turned from macOS's top-down count into AppKit's bottom-up one")

        func entry(_ process: Int, _ layer: Int, _ frame: CGRect) -> [String: Any] {
            [kCGWindowOwnerPID as String: process, kCGWindowLayer as String: layer,
             kCGWindowBounds as String: frame.dictionaryRepresentation]
        }
        let list = [entry(7, 0, CGRect(x: 0, y: 0, width: 260, height: 90)), entry(7, 0, middle), entry(7, 25, screen), entry(8, 0, screen)]
        check(CardPlace.settingsWindow(in: list, process: 7) == middle && CardPlace.settingsWindow(in: list, process: 9) == nil,
              "the System Settings window is found among the windows of other programs")
    }

    /// What a press on 3 spots of the card reaches: its words, the icon and the close button.
    private static func cardPresses(_ identity: Identity) {
        let model = SetupModel(app: identity.name, icon: NSWorkspace.shared.icon(forFile: Bundle.main.bundlePath),
                               flow: SetupFlow(step: .control, grants: Grants(), record: SetupRecord()))
        let view = NSHostingView(rootView: PointerCardView(model: model, side: .right, onClose: {}))
        let window = NSPanel(contentRect: NSRect(origin: .zero, size: view.fittingSize), styleMask: [.borderless, .nonactivatingPanel],
                             backing: .buffered, defer: true)
        window.isReleasedWhenClosed = false
        window.contentView = view
        view.layoutSubtreeIfNeeded()
        RunLoop.main.run(until: Date().addingTimeInterval(0.1))
        func pressed(_ x: CGFloat, fromTop y: CGFloat) -> String {
            view.hitTest(NSPoint(x: x, y: view.bounds.height - y)).map { String(describing: type(of: $0)) } ?? "nothing"
        }
        let words = pressed(110, fromTop: 24), icon = pressed(38, fromTop: view.bounds.height - 38)
        let more = pressed(150, fromTop: view.bounds.height - 44)
        let close = pressed(PointerCardView.width - 24, fromTop: 24)
        check(words == "Area" && more == "Area" && icon == "Icon" && close != "Area" && close != "Icon",
              "pressing the card's words moves it, pressing the icon drags the app, and the X is a button", "\(words), \(icon), \(close)")
    }

    // -- what macOS calls things

    private static func systemPages() {
        let program = "/System/Library/ExtensionKit/Extensions/SecurityPrivacyExtension.appex/Contents/MacOS/SecurityPrivacyExtension"
        if let code = try? Data(contentsOf: URL(fileURLWithPath: program), options: .alwaysMapped) {
            let missing = Permission.allCases.map(\.anchor).filter { code.range(of: Data($0.utf8)) == nil }
            check(missing.isEmpty, "the System Settings pages the window opens are named in macOS's own privacy page", missing.joined(separator: ", "))
        } else {
            say("SKIP", "the System Settings addresses: this macOS keeps its privacy page in another place")
        }
        let names = [Permission.screen, .control, .microphone].map(\.pageName)
        check(names.allSatisfy { !$0.isEmpty }, "the pages are called \(names.map { "\"\($0)\"" }.joined(separator: ", ")) on this Mac")
        let answer = Grants.fresh()
        check(answer != nil, "a newly started copy of the app can say what macOS allows it")
        say("PASS", "information only: macOS answers this process \(answer.map { "\($0)" } ?? "nothing")")
    }

    // -- what is run after a click

    private static func commands(_ identity: Identity) {
        let id = identity.bundleID
        check(PermissionActions.resetArguments(.screen, bundleID: id) == ["reset", "ScreenCapture", id]
              && PermissionActions.resetArguments(.control, bundleID: id) == ["reset", "Accessibility", id]
              && PermissionActions.resetArguments(.microphone, bundleID: id) == nil
              && PermissionActions.resetArguments(.keys, bundleID: id) == nil
              && PermissionActions.resetArguments(.screen, bundleID: "") == nil,
              "Reset names 1 permission and this app's own bundle ID, and never runs without one")

        let app = URL(fileURLWithPath: "/Applications/An App.app"), home = URL(fileURLWithPath: "/tmp/a folder")
        check(Relaunch.opener(app: app, options: [], home: nil) == ["/usr/bin/open", "-n", "/Applications/An App.app"]
              && Relaunch.opener(app: app, options: ["--port", "36620"], home: home)
              == ["/usr/bin/open", "-n", "/Applications/An App.app", "--env", "LURCH_HOME=/tmp/a folder", "--args", "--port", "36620"],
              "a restart opens the same app with the same options")

        let old = Process(), shell = Process()
        old.executableURL = URL(fileURLWithPath: "/bin/sleep")
        old.arguments = ["0.6"]
        let mark = FileManager.default.temporaryDirectory.appendingPathComponent("relaunch check \(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: mark) }
        guard (try? old.run()) != nil else { return _ = check(false, "a restart waits for the old copy to end") }
        shell.executableURL = URL(fileURLWithPath: "/bin/sh")
        shell.arguments = Relaunch.arguments(waitingFor: old.processIdentifier, opener: ["/usr/bin/touch", mark.path])
        guard (try? shell.run()) != nil else { return _ = check(false, "a restart waits for the old copy to end") }
        Thread.sleep(forTimeInterval: 0.3)
        let early = FileManager.default.fileExists(atPath: mark.path)
        old.waitUntilExit()
        shell.waitUntilExit()
        check(!early && FileManager.default.fileExists(atPath: mark.path), "a restart waits for the old copy to end")
    }

    // -- the menus

    private static func menus(_ identity: Identity) {
        let name = identity.name
        let delegate = AppDelegate(identity: identity, port: 1, practice: true, options: [])
        let shared = ["About \(name)", "", "Settings…", "Set Up Permissions…", "Move the Bubble Back to the Top", "",
                      "Restart \(name)", "Quit \(name)"]
        delegate.buildMainMenu()
        let app = NSApp.mainMenu?.items.first?.submenu
        let bar = NSMenu()
        delegate.menuNeedsUpdate(bar)
        check(app?.items.map(\.title) == shared && bar.items.map(\.title).suffix(shared.count) == shared[...],
              "the app's menu and the menu bar menu both end with About, Settings, Set Up Permissions, Move the Bubble, Restart and Quit",
              "\(bar.items.map(\.title))")
        check(bar.items.first?.title == "Starting…" && bar.items.contains { $0.title == "Start listening" },
              "the menu bar menu starts with the line about the model that answers, or what stands in for it")

        var posted = 0
        let watch = NotificationCenter.default.addObserver(forName: Notification.Name("LurchResetBubblePosition"), object: nil, queue: nil) { _ in
            posted += 1
        }
        if let menu = app, let at = menu.items.firstIndex(where: { $0.title == "Move the Bubble Back to the Top" }) {
            menu.performActionForItem(at: at)
        }
        NotificationCenter.default.removeObserver(watch)
        check(posted == 1, "Move the Bubble Back to the Top tells the bubble once")

        let restart = [app?.items, bar.items].compactMap { $0?.first { $0.title == "Restart \(name)" } }
        check(restart.count == 2 && restart.allSatisfy { $0.isEnabled && $0.target === delegate && $0.action != nil },
              "Restart \(name) can be clicked in both menus")

        let window = AboutWindow.make(identity, icon: NSImage(size: NSSize(width: 1, height: 1)))
        let license = AboutWindow.text("NSHumanReadableCopyright"), version = AboutWindow.text("CFBundleShortVersionString")
        check(window.title == "About \(name)" && !window.isVisible && license.contains("\(name) contributors")
              && license.hasSuffix("MIT License.") && version.first?.isNumber == true,
              "the About window gives version \(version) and the license line \"\(license)\"",
              "the version is \(version) and the license line is \(license)")

        let icon = AppDelegate.menuBarIcon(name: name)
        let own = Bundle.main.url(forResource: "MenuBarIcon", withExtension: "pdf") != nil
        check(icon?.isTemplate == true, "the menu bar shows \(own ? "the app's own mark" : "the stock symbol, because this build has no mark")")
    }
}
