// Finds Python, starts the server inside the bundle, talks to it and stops it.
import Darwin
import Foundation

/// 1 answer from the server on this Mac.
struct LocalAnswer {
    let status: Int
    let data: Data
    var json: [String: Any] { (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:] }
}

struct LocalClient {
    let port: Int
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral       // writes nothing to disk
        config.connectionProxyDictionary = [:]
        return URLSession(configuration: config)
    }()

    /// Waits for the answer, so call it off the main thread. nil when nothing answered.
    func call(_ method: String, _ path: String, headers: [String: String] = [:], body: [String: Any]? = nil,
              timeout: TimeInterval = 4) -> LocalAnswer? {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)\(path)")!, timeoutInterval: timeout)
        request.httpMethod = method
        headers.forEach { request.setValue($1, forHTTPHeaderField: $0) }
        if let body = body {
            request.httpBody = try? JSONSerialization.data(withJSONObject: body)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        var answer: LocalAnswer?
        let finished = DispatchSemaphore(value: 0)
        LocalClient.session.dataTask(with: request) { data, response, _ in
            if let response = response as? HTTPURLResponse {
                answer = LocalAnswer(status: response.statusCode, data: data ?? Data())
            }
            finished.signal()
        }.resume()
        finished.wait()
        return answer
    }

    /// The health answer, when the program on the port is a copy of this server.
    func health() -> [String: Any]? {
        guard let answer = call("GET", "/voice/health", timeout: 2), answer.status == 200,
              answer.json["ok"] as? Bool == true, answer.json["backend"] != nil else { return nil }
        return answer.json
    }

    /// Whether any program accepts a connection on the port.
    func portIsTaken() -> Bool {
        let handle = socket(AF_INET, SOCK_STREAM, 0)
        guard handle >= 0 else { return false }
        defer { close(handle) }
        var address = sockaddr_in()
        address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        address.sin_family = sa_family_t(AF_INET)
        address.sin_port = in_port_t(port).bigEndian
        address.sin_addr.s_addr = inet_addr("127.0.0.1")
        return withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(handle, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) == 0
            }
        }
    }
}

struct Python {
    let path: String
    let version: String

    /// The app's PATH plus the folders Homebrew and user tools live in, which an app opened from Finder lacks.
    static var searchPath: String {
        let extra = ["/opt/homebrew/bin", "/usr/local/bin", NSHomeDirectory() + "/.local/bin"]
        let now = (ProcessInfo.processInfo.environment["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin")
            .split(separator: ":").map(String.init)
        return (now + extra.filter { !now.contains($0) }).joined(separator: ":")
    }

    /// The first Python that is 3.10 or newer, and the versions of the ones that were too old.
    static func find() -> (found: Python?, tooOld: [String]) {
        var seen = Set<String>(), tooOld: [String] = []
        let usual = ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]
        for path in usual + searchPath.split(separator: ":").map({ $0 + "/python3" }) {
            guard seen.insert(path).inserted, FileManager.default.isExecutableFile(atPath: path) else { continue }
            // Without Apple's command line tools, /usr/bin/python3 only opens an installer window.
            if path == "/usr/bin/python3", output(of: "/usr/bin/xcode-select", ["-p"]) == nil { continue }
            guard let version = output(of: path, ["-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"]) else { continue }
            let numbers = version.split(separator: ".").compactMap { Int($0) }
            guard numbers.count == 3 else { continue }
            if (numbers[0], numbers[1]) >= (3, 10) { return (Python(path: path, version: version), tooOld) }
            tooOld.append(version)
        }
        return (nil, tooOld)
    }

    private static func output(of program: String, _ arguments: [String]) -> String? {
        let process = Process(), pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: program)
        process.arguments = arguments
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        guard (try? process.run()) != nil else { return nil }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { return nil }
        return String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

/// What went wrong, in the words the alert shows.
struct StartFailure: Error {
    let title: String
    let advice: String
    var log = ""
}

struct StartAnswer {
    let token: String
    let shortcut: String
    let answering: [String: Any]
}

/// What the setup window's last step says about the programs and models the app works with.
struct ToolReport: Equatable {
    struct Line: Equatable {
        let ok: Bool
        let text: String
    }
    let answering: Line
    let speech: Line
    let screenTool: Line

    /// From the answers of /voice/settings and /voice/speech-models, and whether the screen tool was found.
    init(settings: [String: Any], speech models: [String: Any], screenTool found: Bool) {
        let answers = settings["answering"] as? [String: Any] ?? [:]
        let label = answers["label"] as? String ?? "", place = answers["where"] as? String ?? ""
        let picked = !label.isEmpty && !place.isEmpty        // the server leaves the place empty until a model is picked
        answering = Line(ok: picked, text: picked ? "\(label), \(place)" : "No model is picked yet.")

        let chosen = models["chosen"] as? String ?? ""
        let ready = (models["models"] as? [[String: Any]] ?? []).contains {
            $0["id"] as? String == chosen && $0["downloaded"] as? Bool == true
        }
        let command = (settings["transcribe_cmd"] as? [Any] ?? []).isEmpty == false
        let served = (settings["transcribe_model"] as? String ?? "").isEmpty == false
        self.speech = Line(ok: chosen.isEmpty ? command || served : ready,
                           text: models["now"] as? String ?? "The server did not say what turns speech into words.")
        screenTool = Line(ok: found, text: found ? "Peekaboo is installed."
            : "Peekaboo is missing.")
    }
}

final class Server {
    let identity: Identity
    let client: LocalClient
    let practice: Bool
    private let key: String
    private let lock = NSLock()
    private var process: Process?
    private var ready = false
    private var stopping = false
    private var closed = false
    private var logStart: UInt64 = 0
    private var logFile: URL?

    /// Called on the main thread when the server ends without the app having asked, after a good start.
    var onUnexpectedStop: (() -> Void)?

    init(identity: Identity, port: Int, practice: Bool) {
        self.identity = identity
        client = LocalClient(port: port)
        self.practice = practice
        var bytes = [UInt8](repeating: 0, count: 32)
        precondition(SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess,
                     "macOS gave no random bytes")
        key = Data(bytes).base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }

    private static let script = Identity.serverFolder.appendingPathComponent("lurch.py").path
    var processID: pid_t? { lock.withLock { process?.processIdentifier } }

    // -- the /app/ routes

    func appCall(_ method: String, _ path: String, body: [String: Any]? = nil, wrongKey: Bool = false) -> LocalAnswer? {
        client.call(method, path, headers: ["X-Lurch-App-Key": wrongKey ? "not-the-key" : key], body: body)
    }

    /// nil when the server saved the shortcut, else why it didn't.
    func save(_ shortcut: Shortcut) -> String? {
        guard let answer = appCall("POST", "/app/shortcut", body: ["shortcut": shortcut.text]) else {
            return "The shortcut could not be saved, because the server did not answer."
        }
        if answer.status == 200 { return nil }
        return answer.json["error"] as? String ?? "The server refused the shortcut (answer \(answer.status))."
    }

    /// Waits, so call it off the main thread. nil when the server gave no answer.
    func tools(token: String) -> ToolReport? {
        let headers = ["X-Lurch-Token": token]
        guard let settings = client.call("GET", "/voice/settings", headers: headers), settings.status == 200 else { return nil }
        let speech = client.call("GET", "/voice/speech-models", headers: headers, timeout: 20)
        let program = settings.json["peekaboo_bin"] as? String ?? "peekaboo"
        let places = program.contains("/") ? [program] : Python.searchPath.split(separator: ":").map { "\($0)/\(program)" }
        return ToolReport(settings: settings.json, speech: speech?.json ?? [:],
                          screenTool: places.contains { FileManager.default.isExecutableFile(atPath: $0) })
    }

    // -- start and stop (each waits, so call them off the main thread, except at quit)

    /// Starts the server and waits until it answers. nil when it does.
    func launchAndWait() -> StartFailure? {
        let port = client.port
        if client.portIsTaken() {
            return StartFailure(
                title: "Another program is using port \(port).",
                advice: "\(identity.name) needs that port on this Mac. Quit the other program, then choose "
                    + "\"Start again\" in the menu bar.")
        }
        let search = Python.find()
        guard let python = search.found else {
            return StartFailure(
                title: search.tooOld.isEmpty ? "Python was not found on this Mac."
                    : "Python on this Mac is too old (\(search.tooOld.joined(separator: ", "))).",
                advice: "\(identity.name) needs Python 3.10 or newer. Install it from python.org, then choose "
                    + "\"Start again\" in the menu bar.")
        }
        let child: Process
        do {
            child = try launch(python)
        } catch {
            return StartFailure(title: "The server could not be started.", advice: error.localizedDescription)
        }
        let began = Date()
        while Date().timeIntervalSince(began) < 20 {
            if !child.isRunning { return stoppedEarly() }
            if client.health() != nil { return nil }
            Thread.sleep(forTimeInterval: 0.1)
        }
        let failure = StartFailure(title: "The server started but did not answer within 20 seconds.",
                                   advice: "Choose \"Start again\" in the menu bar.", log: logTail())
        stop()
        return failure
    }

    func start() -> Result<StartAnswer, StartFailure> {
        if let failure = launchAndWait() { return .failure(failure) }
        guard let answer = appCall("GET", "/app/start"), answer.status == 200,
              let token = answer.json["token"] as? String, !token.isEmpty,
              let shortcut = answer.json["shortcut"] as? String else {
            let failure = StartFailure(
                title: "The server started but did not accept the app.",
                advice: "The server inside this app may be an older copy. Build the app again, then open it.",
                log: logTail())
            stop()
            return .failure(failure)
        }
        let isReady: Bool = lock.withLock {
            ready = process?.isRunning == true && !stopping
            return ready
        }
        guard isReady else { return .failure(stoppedEarly()) }
        return .success(StartAnswer(token: token, shortcut: shortcut,
                                    answering: answer.json["answering"] as? [String: Any] ?? [:]))
    }

    private func stoppedEarly() -> StartFailure {
        StartFailure(title: "The server stopped right after it started.",
                     advice: "The last lines of \(logPath) are below. When that is fixed, choose \"Start again\" "
                         + "in the menu bar.", log: logTail())
    }

    private func launch(_ python: Python) throws -> Process {
        let folder = identity.logFolder
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
        let file = folder.appendingPathComponent("server.log")
        let descriptor = open(file.path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0o600)
        guard descriptor >= 0 else {
            throw CocoaError(.fileWriteNoPermission, userInfo: [NSFilePathErrorKey: file.path])
        }
        let log = FileHandle(fileDescriptor: descriptor, closeOnDealloc: true)
        logStart = log.seekToEndOfFile()
        logFile = file

        let child = Process()
        child.executableURL = URL(fileURLWithPath: python.path)
        child.arguments = ["-u", Server.script, "serve", "--port", String(client.port)] + (practice ? ["--dry-run"] : [])
        var variables = ProcessInfo.processInfo.environment
        variables["PATH"] = Python.searchPath
        variables["LURCH_APP_KEY"] = key
        child.environment = variables
        child.currentDirectoryURL = FileManager.default.homeDirectoryForCurrentUser
        child.standardInput = FileHandle.nullDevice
        child.standardOutput = log
        child.standardError = log
        child.terminationHandler = { [weak self] ended in self?.ended(ended) }
        try lock.withLock {
            if closed { throw CancellationError() }
            stopping = false
            ready = false
            try child.run()
            process = child
        }
        return child
    }

    private func ended(_ child: Process) {
        let unexpected: Bool = lock.withLock {
            guard process === child else { return false }
            process = nil
            defer { ready = false }
            return ready && !stopping
        }
        if unexpected { DispatchQueue.main.async { self.onUnexpectedStop?() } }
    }

    /// Ends the server this app started: SIGTERM, then SIGKILL after 3 seconds.
    func stop() {
        let child: Process? = lock.withLock {
            stopping = true
            return process
        }
        guard let child = child, child.isRunning else { return }
        let id = child.processIdentifier
        kill(id, SIGTERM)
        for step in 0..<40 where child.isRunning {
            if step == 30 { kill(id, SIGKILL) }
            Thread.sleep(forTimeInterval: 0.1)
        }
    }

    /// At quit. A command under way is stopped first, so the model it runs doesn't outlive the server.
    func close(token: String?) {
        lock.withLock {
            closed = true
            stopping = true
        }
        if let token = token, processID != nil {
            _ = client.call("POST", "/voice/stop", headers: ["X-Lurch-Token": token],
                            body: ["listening": false], timeout: 1)
        }
        stop()
    }

    /// Asks a copy that was started outside the app to quit. True when the port is free afterwards.
    func stopOutsideCopy() -> Bool {
        guard let python = Python.find().found else { return false }
        let quit = Process()
        quit.executableURL = URL(fileURLWithPath: python.path)
        quit.arguments = [Server.script, "quit", "--port", String(client.port)]
        quit.standardInput = FileHandle.nullDevice
        quit.standardOutput = FileHandle.nullDevice
        quit.standardError = FileHandle.nullDevice
        guard (try? quit.run()) != nil else { return false }
        quit.waitUntilExit()
        guard quit.terminationStatus == 0 else { return false }
        for _ in 0..<100 {
            if !client.portIsTaken() { return true }
            Thread.sleep(forTimeInterval: 0.1)
        }
        return false
    }

    // -- server.log

    private var logPath: String { (logFile ?? identity.logFolder.appendingPathComponent("server.log")).path }

    /// The last lines written since this start.
    func logTail(lines: Int = 8) -> String {
        guard let file = logFile, let handle = try? FileHandle(forReadingFrom: file) else { return "" }
        defer { try? handle.close() }
        try? handle.seek(toOffset: logStart)
        let text = String(decoding: handle.readDataToEndOfFile(), as: UTF8.self)
        return text.split(separator: "\n").suffix(lines).joined(separator: "\n")
    }
}
