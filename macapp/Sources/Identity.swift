// The app's name and settings folder, read from the copy of identity.json inside the bundle.
import Foundation

struct Identity: Decodable {
    let name: String
    let bundleID: String
    let executable: String
    let homeFolder: String
    let legacyHomeFolders: [String]
    let homepage: String?               // the project's address, once it has one

    enum CodingKeys: String, CodingKey {
        case name, executable, homepage
        case bundleID = "bundle_id"
        case homeFolder = "home_folder"
        case legacyHomeFolders = "legacy_home_folders"
    }

    static var serverFolder: URL {
        Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/server", isDirectory: true)
    }

    static func load() throws -> Identity {
        let data = try Data(contentsOf: serverFolder.appendingPathComponent("identity.json"))
        return try JSONDecoder().decode(Identity.self, from: data)
    }

    var defaultHome: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(homeFolder, isDirectory: true)
    }

    /// The folder named by LURCH_HOME, or by TARS_VOICE_HOME, which is what it was called until 2026-12-21.
    static var chosenHome: URL? {
        let variables = ProcessInfo.processInfo.environment
        let set = ["LURCH_HOME", "TARS_VOICE_HOME"].compactMap { variables[$0] }.first { !$0.isEmpty }
        guard let set = set else { return nil }
        return URL(fileURLWithPath: set, isDirectory: true)
    }

    /// The settings folder, chosen the way the server chooses it.
    var home: URL { Identity.chosenHome ?? defaultHome }

    /// Where server.log is opened. While only an older settings folder exists, the log goes there, so the
    /// server still finds the new folder missing and can move the old one. An open file follows the move.
    var logFolder: URL {
        let files = FileManager.default
        if Identity.chosenHome == nil, !files.fileExists(atPath: defaultHome.path) {
            for old in legacyHomeFolders {
                let folder = files.homeDirectoryForCurrentUser.appendingPathComponent(old, isDirectory: true)
                if files.fileExists(atPath: folder.path) { return folder }
            }
        }
        return home
    }
}
