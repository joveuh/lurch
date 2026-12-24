// The checks that need no screen. It shows no window, menu bar item or alert, asks macOS for no permission, and
// starts the server in practice mode only, in the folder LURCH_HOME names. SetupSelfTest.swift holds the
// checks of the setup window.
import Darwin
import Foundation

enum SelfTest {
    private static var failures = 0

    static func say(_ word: String, _ text: String) {
        print("\(word) \(text)")
        fflush(stdout)
    }

    @discardableResult
    static func check(_ good: Bool, _ text: String, _ detail: @autoclosure () -> String = "") -> Bool {
        if !good { failures += 1 }
        let more = good ? "" : detail()
        say(good ? "PASS" : "FAIL", more.isEmpty ? text : "\(text): \(more)")
        return good
    }

    static func run(port: Int?) -> Never {
        guard let home = Identity.chosenHome else {
            fail("The self-test needs LURCH_HOME set to an empty test folder, so it can't touch the real settings.")
        }
        guard let port = port, port != 51236 else {
            fail("The self-test needs --port with a free port other than 51236, the one the real server uses.")
        }
        let identity: Identity
        do {
            identity = try Identity.load()
        } catch {
            fail("FAIL identity.json could not be read from the bundle: \(error)")
        }
        guard home.resolvingSymlinksInPath().path != identity.defaultHome.resolvingSymlinksInPath().path else {
            fail("LURCH_HOME is the real settings folder. Name an empty test folder instead.")
        }

        let info = Bundle.main.infoDictionary ?? [:]
        check(!identity.name.isEmpty && info["CFBundleName"] as? String == identity.name
              && Bundle.main.bundleIdentifier == identity.bundleID
              && info["CFBundleExecutable"] as? String == identity.executable,
              "identity.json is read from the bundle (\(identity.name)) and Info.plist agrees with it",
              "Info.plist says \(info["CFBundleName"] ?? "nothing")")
        spelling()
        systemShortcuts()
        hotKeys()
        BubbleChecks.run(in: home) { check($0, $1, $2) }
        setup(identity, home)
        python()
        server(identity, port)
        say(failures == 0 ? "PASS" : "FAIL", "self-test done, \(failures) failed")
        exit(failures == 0 ? 0 : 1)
    }

    // -- shortcuts

    private static func spelling() {
        let good = [
            ("ctrl+shift+space", "ctrl+shift+space"), ("Control+Option+Space", "ctrl+option+space"),
            ("shift+cmd+k", "cmd+shift+k"), ("command+opt+5", "option+cmd+5"), ("alt + f12", "option+f12"),
            ("shift+f1", "shift+f1"), ("ctrl+a", "ctrl+a"), ("shift+cmd+option+ctrl+0", "ctrl+option+cmd+shift+0"),
        ]
        for (text, wanted) in good {
            let got = Shortcut(text)?.text
            check(got == wanted, "the shortcut \"\(text)\" is read as \"\(wanted)\"", "got \(got ?? "nothing")")
        }
        for text in ["", "space", "ctrl", "ctrl+f13", "hyper+a", "ctrl+return"] {
            check(Shortcut(text) == nil, "the shortcut \"\(text)\" is refused")
        }
        let shown = Shortcut("ctrl+shift+space")?.shown
        check(shown == "Control + Shift + Space", "\"ctrl+shift+space\" is shown as \"Control + Shift + Space\"",
              shown ?? "nothing")
        check(ShortcutKeeper.objection(to: Shortcut("shift+a")!) != nil, "Shift + A is refused, because it is normal typing")
    }

    private static func systemShortcuts() {
        guard let list = SystemShortcuts.switchedOn() else {
            check(false, "the list of macOS shortcuts can be read")
            return
        }
        check(true, "the list of macOS shortcuts is read: \(list.count) are switched on")
        for text in ["cmd+space", "ctrl+option+space", "ctrl+shift+space"] {
            let keys = Shortcut(text)!
            let found = ShortcutKeeper.objection(to: keys) ?? "macOS does not use \(keys.shown)."
            say("PASS", "information only: \(found)")
        }
    }

    private static func hotKeys() {
        let text = "ctrl+option+cmd+shift+f12"
        func ask(_ keeper: ShortcutKeeper, server refusal: String? = nil) -> ShortcutKeeper.Outcome {
            var result = ShortcutKeeper.Outcome.refused("no answer")
            keeper.change(to: text, save: { $1(refusal) }, done: { result = $0 })
            return result
        }
        let wanted = ShortcutKeeper.Outcome.accepted(Shortcut(text)!)
        let first = ShortcutKeeper(), second = ShortcutKeeper()
        check(ask(first) == wanted, "macOS gives the app Control + Option + Command + Shift + F12")
        let taken = "Another program already uses Control + Option + Command + Shift + F12. Pick other keys."
        let again = ask(second)
        check(again == .refused(taken), "the same keys are refused a second time: \"\(taken)\"", "\(again)")
        first.setSuspended(true)
        check(ask(second) == wanted, "the keys are free while the settings page waits for a shortcut")
        second.release()
        first.setSuspended(false)
        check(first.problem == nil && ask(second) == .refused(taken), "the app holds its keys again afterwards")

        let other = Shortcut("ctrl+option+cmd+shift+f11")!
        first.release()
        second.start(with: other)
        let refused = ask(second, server: "The server said no.")
        check(refused == .refused("The server said no.") && second.current == other && second.problem == nil,
              "the old keys come back when the server refuses the new ones")
        second.release()
        check(ask(first) == wanted, "the keys can be taken again after they were let go")
        first.release()
    }

    // -- the server

    private static func python() {
        let search = Python.find()
        check(search.found != nil, "Python \(search.found?.version ?? "3.10 or newer") is found at \(search.found?.path ?? "no path")",
              search.tooOld.isEmpty ? "none on this Mac" : "only \(search.tooOld.joined(separator: ", "))")
    }

    private static func server(_ identity: Identity, _ port: Int) {
        let server = Server(identity: identity, port: port, practice: true)
        setenv("LURCH_DOCK_CHECK", "1", 1)          // it asks macOS what can put "Python" in the Dock, as it starts
        guard check(!server.client.portIsTaken(), "port \(port) is free") else { return }
        let failure = server.launchAndWait()
        let id = server.processID
        guard check(failure == nil && id != nil, "the server starts in practice mode on port \(port)",
                    [failure?.title, failure?.log].compactMap { $0 }.joined(separator: " ")), let id = id else {
            server.close(token: nil)
            return
        }
        let health = server.client.health()
        check(health?["backend"] as? String == "dry-run", "/voice/health answers and says practice mode",
              "it says \(health?["backend"] ?? "nothing")")
        routes(server, identity)
        dock(id)

        let taken = Server(identity: identity, port: port, practice: true).launchAndWait()
        check(taken?.title == "Another program is using port \(port).", "a port in use is reported in a plain sentence",
              taken?.title ?? "it started")

        let began = Date()
        server.close(token: nil)
        while kill(id, 0) == 0, Date().timeIntervalSince(began) < 5 { Thread.sleep(forTimeInterval: 0.05) }
        check(kill(id, 0) != 0, "the server is gone within 5 seconds of being told to stop (process \(id))")
        check(!server.client.portIsTaken(), "port \(port) is free again")
    }

    /// Homebrew's and Apple's Python are apps of their own, so the server can sign up as 1 and get an icon beside
    /// Lurch's. macOS calls an app with a Dock icon "Foreground". A process that never signed up isn't listed at all.
    private static func dock(_ id: pid_t) {
        let list = Process(), pipe = Pipe()
        list.executableURL = URL(fileURLWithPath: "/usr/bin/lsappinfo")
        list.arguments = ["info", "-app", String(id)]
        list.standardOutput = pipe
        do {
            try list.run()
        } catch {
            check(false, "the server has no icon in the Dock", "lsappinfo did not start: \(error.localizedDescription)")
            return
        }
        let said = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        list.waitUntilExit()
        // Only what it prints counts: macOS 27 ends it with 0 for a process that isn't listed, older ones may not.
        check(!said.contains("type=\"Foreground\""), "the server has no icon in the Dock",
              "lsappinfo lists process \(id) as a Foreground app")
    }

    private static func routes(_ server: Server, _ identity: Identity) {
        let start = server.appCall("GET", "/app/start")
        if start?.status == 404 {
            say("SKIP", "/app/start and /app/shortcut: the server in this bundle has no such routes yet (it answered 404)")
            return
        }
        let answering = start?.json["answering"] as? [String: Any]
        check(start?.status == 200 && start?.json["name"] as? String == identity.name
              && (start?.json["token"] as? String)?.isEmpty == false
              && Shortcut(start?.json["shortcut"] as? String ?? "") != nil
              && start?.json["dry_run"] as? Bool == true && answering?["label"] is String,
              "/app/start gives the name, the page token, the shortcut and the answering model",
              "answer \(start?.status ?? 0) with \(start?.json.keys.sorted().joined(separator: ", ") ?? "nothing")")
        let wrong = server.appCall("GET", "/app/start", wrongKey: true)
        check(wrong?.status == 403, "/app/start refuses a wrong key", "answer \(wrong?.status ?? 0)")

        let keys = Shortcut("ctrl+shift+space")!
        let refusal = server.save(keys)
        check(refusal == nil && server.appCall("GET", "/app/start")?.json["shortcut"] as? String == keys.text,
              "/app/shortcut saves Control + Shift + Space", refusal ?? "it was not saved")
        let bad = server.appCall("POST", "/app/shortcut", body: ["shortcut": "space"])
        check(bad?.status == 400 && bad?.json["error"] is String, "/app/shortcut refuses keys with no Control, Option, Command or Shift",
              "answer \(bad?.status ?? 0)")
        let locked = server.appCall("POST", "/app/shortcut", body: ["shortcut": "ctrl+a"], wrongKey: true)
        check(locked?.status == 403, "/app/shortcut refuses a wrong key", "answer \(locked?.status ?? 0)")

        let token = start?.json["token"] as? String ?? ""
        for path in ["/voice/settings", "/voice/state"] {
            let answer = server.client.call("GET", path, headers: ["X-Lurch-Token": token])
            check((answer?.json["answering"] as? [String: Any])?["label"] is String, "\(path) says which model answers")
        }
        let health = server.client.health()
        check(health?["managed"] as? Bool == true && health?["app"] as? String == identity.name,
              "/voice/health says the app started this server")
    }
}
