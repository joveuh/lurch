// Shortcuts: their spelling, the ones macOS keeps for itself, and the 1 this app holds.
import Carbon.HIToolbox
import Cocoa

struct Shortcut: Equatable {
    let modifiers: [String]        // in the order ctrl, option, cmd, shift
    let key: String

    static let modifierOrder = ["ctrl", "option", "cmd", "shift"]
    private static let modifierNames = [
        "ctrl": "ctrl", "control": "ctrl", "option": "option", "opt": "option", "alt": "option",
        "cmd": "cmd", "command": "cmd", "shift": "shift",
    ]
    private static let carbonMasks = ["ctrl": controlKey, "option": optionKey, "cmd": cmdKey, "shift": shiftKey]
    private static let shownNames = ["ctrl": "Control", "option": "Option", "cmd": "Command", "shift": "Shift"]
    private static let keyCodes: [String: Int] = [
        "space": kVK_Space,
        "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D, "e": kVK_ANSI_E, "f": kVK_ANSI_F,
        "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J, "k": kVK_ANSI_K, "l": kVK_ANSI_L,
        "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O, "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R,
        "s": kVK_ANSI_S, "t": kVK_ANSI_T, "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X,
        "y": kVK_ANSI_Y, "z": kVK_ANSI_Z,
        "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3, "4": kVK_ANSI_4,
        "5": kVK_ANSI_5, "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9,
        "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3, "f4": kVK_F4, "f5": kVK_F5, "f6": kVK_F6,
        "f7": kVK_F7, "f8": kVK_F8, "f9": kVK_F9, "f10": kVK_F10, "f11": kVK_F11, "f12": kVK_F12,
    ]

    /// Accepts what the server's canon_shortcut accepts, or gives nil.
    init?(_ text: String) {
        let parts = text.lowercased().split(separator: "+")
            .map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        guard parts.count >= 2, let last = parts.last, Shortcut.keyCodes[last] != nil else { return nil }
        var found = Set<String>()
        for part in parts.dropLast() {
            guard let name = Shortcut.modifierNames[part] else { return nil }
            found.insert(name)
        }
        modifiers = Shortcut.modifierOrder.filter(found.contains)
        key = last
    }

    var text: String { (modifiers + [key]).joined(separator: "+") }
    var keyCode: UInt32 { UInt32(Shortcut.keyCodes[key]!) }
    var carbonMask: UInt32 { modifiers.reduce(0) { $0 | UInt32(Shortcut.carbonMasks[$1]!) } }
    var shown: String {
        (modifiers.map { Shortcut.shownNames[$0]! } + [key == "space" ? "Space" : key.uppercased()])
            .joined(separator: " + ")
    }
    var isFunctionKey: Bool { key.count > 1 && key.hasPrefix("f") }

    /// The same keys, as a menu item shows them.
    var menuKey: (String, NSEvent.ModifierFlags) {
        let flags: [String: NSEvent.ModifierFlags] = ["ctrl": .control, "option": .option, "cmd": .command, "shift": .shift]
        let mask = modifiers.reduce(into: NSEvent.ModifierFlags()) { $0.insert(flags[$1]!) }
        if key == "space" { return (" ", mask) }
        if isFunctionKey, let number = Int(key.dropFirst()), let scalar = UnicodeScalar(NSF1FunctionKey + number - 1) {
            return (String(Character(scalar)), mask)
        }
        return (key, mask)
    }
}

/// The shortcuts macOS keeps for itself (System Settings > Keyboard > Keyboard Shortcuts).
enum SystemShortcuts {
    private static let anyModifier = UInt32(controlKey | optionKey | cmdKey | shiftKey)

    /// nil when the list could not be read.
    static func switchedOn() -> [(code: UInt32, mask: UInt32)]? {
        var list: Unmanaged<CFArray>?
        guard CopySymbolicHotKeys(&list) == noErr,
              let entries = list?.takeRetainedValue() as? [[String: Any]] else { return nil }
        return entries.compactMap { entry in
            guard (entry[kHISymbolicHotKeyEnabled as String] as? NSNumber)?.boolValue == true,
                  let code = entry[kHISymbolicHotKeyCode as String] as? NSNumber,
                  let mask = entry[kHISymbolicHotKeyModifiers as String] as? NSNumber else { return nil }
            return (code.uint32Value, mask.uint32Value & anyModifier)
        }
    }

    static func uses(_ shortcut: Shortcut) -> Bool {
        (switchedOn() ?? []).contains { $0.code == shortcut.keyCode && $0.mask == shortcut.carbonMask }
    }

    /// What macOS uses the keys for, when that can be told. The list above carries no names, so the owner's
    /// own keyboard settings are looked at first, then the keys macOS ships with.
    static func purpose(of shortcut: Shortcut) -> String? {
        let saved = CFPreferencesCopyAppValue("AppleSymbolicHotKeys" as CFString,
                                              "com.apple.symbolichotkeys" as CFString) as? [String: Any]
        for (id, entry) in saved ?? [:] {
            guard let entry = entry as? [String: Any], (entry["enabled"] as? NSNumber)?.boolValue == true,
                  let value = entry["value"] as? [String: Any],
                  let numbers = value["parameters"] as? [NSNumber], numbers.count >= 3,
                  numbers[1].uint32Value == shortcut.keyCode,
                  carbonMask(numbers[2].uintValue) == shortcut.carbonMask,
                  let number = Int(id), let name = names[number] else { continue }
            return name
        }
        return factoryKeys[shortcut.text]
    }

    private static func carbonMask(_ raw: UInt) -> UInt32 {
        let flags = NSEvent.ModifierFlags(rawValue: raw)
        var mask = 0
        if flags.contains(.control) { mask |= controlKey }
        if flags.contains(.option) { mask |= optionKey }
        if flags.contains(.command) { mask |= cmdKey }
        if flags.contains(.shift) { mask |= shiftKey }
        return UInt32(mask)
    }

    private static let names: [Int: String] = {
        var all: [Int: String] = [
            7: "moving to the menu bar", 8: "moving to the Dock", 27: "moving to the next window",
            28: "screenshots", 29: "screenshots", 30: "screenshots", 31: "screenshots", 184: "screenshots",
            32: "Mission Control", 33: "showing an app's windows", 36: "showing the desktop",
            52: "hiding the Dock", 60: "switching the input source", 61: "switching the input source",
            64: "Spotlight", 65: "the Finder search window", 98: "the Help menu",
            79: "Mission Control", 80: "Mission Control", 81: "Mission Control", 82: "Mission Control",
            163: "Notification Center", 175: "Do Not Disturb",
        ]
        for id in 118...133 { all[id] = "Mission Control" }      // "Switch to Desktop 1" and on
        return all
    }()

    private static let factoryKeys: [String: String] = [
        "cmd+space": "Spotlight", "option+cmd+space": "the Finder search window",
        "ctrl+space": "switching the input source", "ctrl+option+space": "switching the input source",
        "cmd+shift+3": "screenshots", "cmd+shift+4": "screenshots", "cmd+shift+5": "screenshots",
        "ctrl+cmd+shift+3": "screenshots", "ctrl+cmd+shift+4": "screenshots",
        "ctrl+f2": "moving to the menu bar", "ctrl+f3": "moving to the Dock", "option+cmd+d": "hiding the Dock",
    ]
}

/// Holds the app's 1 shortcut. Carbon's hot keys need no permission and work while the app runs.
/// The keys are asked for exclusively: that is the only way macOS refuses keys another program holds
/// exclusively, and it keeps a press from reaching 2 programs at once.
final class ShortcutKeeper {
    enum Outcome: Equatable {
        case accepted(Shortcut)
        case refused(String)
    }

    private(set) var current: Shortcut?
    /// Why the current keys don't work, for the menu. nil when they do.
    private(set) var problem: String?
    private var held: EventHotKeyRef?
    private var suspended = false
    private var changing = false

    static var onPress: (() -> Void)?
    private static var handlerInstalled = false
    private static var lastID: UInt32 = 0

    // -- keys

    private static func hold(_ shortcut: Shortcut) -> (EventHotKeyRef?, OSStatus) {
        if !handlerInstalled {
            var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
            InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
                ShortcutKeeper.onPress?()
                return noErr
            }, 1, &spec, nil, nil)
            handlerInstalled = true
        }
        lastID += 1
        var ref: EventHotKeyRef?
        let status = RegisterEventHotKey(shortcut.keyCode, shortcut.carbonMask,
                                         EventHotKeyID(signature: OSType(0x564F4943), id: lastID),     // "VOIC"
                                         GetApplicationEventTarget(), OptionBits(kEventHotKeyExclusive), &ref)
        return (status == noErr ? ref : nil, status)
    }

    private static func refusal(_ shortcut: Shortcut, _ status: OSStatus) -> String {
        status == OSStatus(eventHotKeyExistsErr)
            ? "Another program already uses \(shortcut.shown). Pick other keys."
            : "macOS refused \(shortcut.shown) (error \(status)). Pick other keys."
    }

    private func letGo() {
        if let held = held { UnregisterEventHotKey(held) }
        held = nil
    }

    private func holdCurrent() {
        guard !suspended, held == nil, let current = current else { return }
        let (ref, status) = ShortcutKeeper.hold(current)
        held = ref
        problem = ref == nil ? ShortcutKeeper.refusal(current, status) : nil
    }

    // -- what the app uses

    /// Takes the keys the server has saved.
    func start(with shortcut: Shortcut) {
        letGo()
        current = shortcut
        holdCurrent()
    }

    func release() {
        letGo()
        current = nil
        problem = nil
    }

    /// While the settings page waits for keys, they must reach the page and not the app.
    func setSuspended(_ on: Bool) {
        suspended = on
        if on { letGo() } else { holdCurrent() }
    }

    /// Why these keys can't be used, before macOS is asked for them.
    static func objection(to shortcut: Shortcut) -> String? {
        if shortcut.modifiers == ["shift"], !shortcut.isFunctionKey {
            return "\(shortcut.shown) is used for normal typing. Add Control, Option or Command."
        }
        if SystemShortcuts.uses(shortcut) {
            let purpose = SystemShortcuts.purpose(of: shortcut).map { " for \($0)" } ?? ""
            return "macOS already uses \(shortcut.shown)\(purpose). Pick other keys."
        }
        return nil
    }

    /// Moves to new keys. `save` hands them to the server and calls back with nil, or with why it said no.
    /// The old keys stay in force unless both macOS and the server accept the new ones.
    func change(to text: String, save: (Shortcut, @escaping (String?) -> Void) -> Void,
                done: @escaping (Outcome) -> Void) {
        guard !changing else { return done(.refused("The last shortcut is still being saved. Try again in a moment.")) }
        guard let wanted = Shortcut(text) else {
            return done(.refused("Those keys can't be a shortcut. Use Control, Option, Command or Shift "
                                 + "together with a letter, a digit, Space or F1 to F12."))
        }
        if let objection = ShortcutKeeper.objection(to: wanted) { return done(.refused(objection)) }

        let old = current
        if wanted == old { letGo() }               // the same keys can't be held twice
        let (ref, status) = ShortcutKeeper.hold(wanted)
        guard let ref = ref else {
            holdCurrent()
            return done(.refused(ShortcutKeeper.refusal(wanted, status)))
        }
        letGo()
        held = ref
        current = wanted
        problem = nil
        if suspended { letGo() }
        changing = true
        save(wanted) { [self] refusal in
            changing = false
            guard let refusal = refusal else { return done(.accepted(wanted)) }
            letGo()
            current = old
            holdCurrent()
            done(.refused(refusal))
        }
    }
}
