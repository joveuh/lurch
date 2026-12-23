// Starts the app, or its self-test.
//   --port N       use another port than 51236
//   --practice     start the server in practice mode, where nothing on screen is touched
//   --self-test    check the parts that need no screen, print 1 line per check, and end. Shows nothing.
//   --snapshot F   draw the setup window, the card, the About window and the menu bar icon as pictures in the
//                  folder F, and end. Shows nothing and asks macOS for nothing.
//   --permission-state    print what macOS tells a new process about its permissions, and end. The app asks this.
import Cocoa

let arguments = Array(CommandLine.arguments.dropFirst())

func fail(_ text: String) -> Never {
    FileHandle.standardError.write(Data((text + "\n").utf8))
    exit(2)
}

if arguments.contains("--permission-state") {
    print(String(decoding: try! JSONEncoder().encode(Grants.here()), as: UTF8.self))
    exit(0)
}

var port: Int?
if let at = arguments.firstIndex(of: "--port") {
    guard at + 1 < arguments.count, let number = Int(arguments[at + 1]), (1024...65535).contains(number) else {
        fail("--port needs a number from 1024 to 65535.")
    }
    port = number
}

if arguments.contains("--self-test") {
    SelfTest.run(port: port)
}

let identity: Identity
do {
    identity = try Identity.load()
} catch {
    fail("identity.json could not be read from the app: \(error.localizedDescription)")
}
if let at = arguments.firstIndex(of: "--snapshot") {
    guard at + 1 < arguments.count else { fail("--snapshot needs a folder.") }
    Snapshot.run(identity: identity, folder: URL(fileURLWithPath: arguments[at + 1], isDirectory: true))
}
let practice = arguments.contains("--practice")
let delegate = AppDelegate(identity: identity, port: port ?? 51236, practice: practice,
                           options: (port.map { ["--port", String($0)] } ?? []) + (practice ? ["--practice"] : []))
NSApplication.shared.delegate = delegate
NSApplication.shared.setActivationPolicy(.regular)           // its own menu at the top of the screen, and a Dock icon
NSApplication.shared.run()
