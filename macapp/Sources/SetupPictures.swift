// The drawings beside each permission step: the page in System Settings and the messages macOS shows.
// Grey bars stand for other apps, so the only words are the ones to look for.
import SwiftUI

private let line = Color.primary.opacity(0.12)
private let bar = Color.primary.opacity(0.14)

/// The page in System Settings, with this app's row and the switch to click.
struct PagePicture: View {
    @ObservedObject var model: SetupModel

    private var permission: Permission { model.flow.step.permission ?? .screen }
    private var access: Access { model.flow.grants[permission] }
    private var isOn: Bool { permission == .keys || access != .off }
    /// macOS's message comes first, until this app has opened the page itself.
    private var showsMessage: Bool {
        permission != .microphone && access == .off && !model.flow.showsChecks
            && (model.flow.asksNext(permission) || model.flow.done[permission] == .askedMacOS)
    }
    private var showsQuit: Bool {
        (permission == .screen || permission == .microphone) && access != .on && !showsMessage && !model.flow.showsChecks
    }
    private var showsIcon: Bool { permission.listTakesApps && access == .off && !showsMessage && !showsQuit }

    var body: some View {
        VStack(spacing: 14) {
            if showsMessage {
                MessagePicture(icon: SystemPicture.lock ?? model.icon, text: model.askMessage(permission),
                               buttons: [SystemText.openSettingsButton, SystemText.denyButton], marked: 0, number: 1)
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("A drawing of macOS’s message with the button \(SystemText.openSettingsButton).")
            }
            page.accessibilityElement(children: .ignore)
                .accessibilityLabel("A drawing of the page \(permission.pageName) with the switch beside \(model.app).")
            if showsQuit {
                MessagePicture(icon: model.icon, text: model.quitMessage, buttons: [model.laterButton, model.quitButton],
                               marked: model.copies.isEmpty ? 1 : 0, number: access == .off ? 3 : model.copies.isEmpty ? 2 : 1)
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel("A drawing of macOS’s message with the button \(model.copies.isEmpty ? model.quitButton : model.laterButton).")
            }
            if showsIcon {
                HStack(spacing: 12) {
                    DragIcon(icon: model.icon).frame(width: 40, height: 40)
                        .accessibilityLabel("\(model.app)’s icon. Drag it into the list.")
                    Text("\(model.app) isn’t in the list? Drag this icon into the list in System Settings.")
                        .font(.system(size: 13)).foregroundStyle(Color.quiet).fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                }
                .padding(14).pictureFrame()
            }
            Spacer(minLength: 0)
        }
    }

    private var page: some View {
        VStack(spacing: 0) {
            HStack(spacing: 6) {
                ForEach(0..<3) { _ in Circle().fill(bar).frame(width: 9, height: 9) }
                Image(systemName: "chevron.left").font(.system(size: 11, weight: .semibold)).foregroundStyle(Color.quiet)
                    .padding(.leading, 10)
                Text(permission.pageName).font(.system(size: 13, weight: .semibold)).lineLimit(1)
                Spacer()
            }
            .padding(.horizontal, 12).padding(.vertical, 10)
            Divider()
            if let heading = permission.listHeading {
                Text(heading).font(.system(size: 12, weight: .semibold)).frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 12).padding(.top, 10)
            }
            VStack(spacing: 0) {
                other(92)
                Divider().padding(.leading, 44)
                HStack(spacing: 10) {
                    Image(nsImage: model.icon).resizable().interpolation(.high).frame(width: 26, height: 26)
                    Text(model.app).font(.system(size: 13, weight: .semibold))
                    Spacer()
                    if access == .off, !model.flow.showsChecks { NumberMark(number: 2) }
                    SwitchPicture(on: isOn, marked: access == .off)
                }
                .padding(.horizontal, 12).padding(.vertical, 9)
                .background(Color.accentColor.opacity(0.13))
                Divider().padding(.leading, 44)
                other(124)
                if permission.listTakesApps {
                    Divider()
                    HStack(spacing: 12) {
                        Image(systemName: "plus")
                        Image(systemName: "minus")
                        Spacer()
                    }
                    .font(.system(size: 11, weight: .medium)).foregroundStyle(Color.quiet)
                    .padding(.horizontal, 12).padding(.vertical, 8)
                }
            }
            .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
            .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(line))
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .padding(12)
        }
        .pictureFrame()
    }

    private func other(_ width: CGFloat) -> some View {
        HStack(spacing: 10) {
            RoundedRectangle(cornerRadius: 6).fill(bar).frame(width: 26, height: 26)
            Capsule().fill(bar).frame(width: width, height: 8)
            Spacer()
            SwitchPicture(on: false, marked: false)
        }
        .padding(.horizontal, 12).padding(.vertical, 9)
    }
}

/// The lock that macOS puts on its message about System Settings.
private enum SystemPicture {
    static let lock = NSImage(contentsOfFile: "/System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/LockedIcon.icns")
}

/// The message macOS shows when the app asks for the microphone.
struct MicrophonePicture: View {
    @ObservedObject var model: SetupModel

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12).fill(Color.primary.opacity(0.05))        // the desktop behind the message
            MessagePicture(icon: model.icon, text: model.microphoneMessage, detail: model.microphoneReason,
                           buttons: [model.refuseButton, model.allowButton], marked: 1, number: 2, pointer: true)
                .background(RoundedRectangle(cornerRadius: 11).fill(Color(nsColor: .windowBackgroundColor))
                    .shadow(color: .black.opacity(0.18), radius: 14, y: 5))
                .padding(.horizontal, 20)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("A drawing of the message macOS shows, with the button \(model.allowButton).")
    }
}

private struct MessagePicture: View {
    let icon: NSImage
    let text: String
    var detail = ""             // the sentence under the question, where macOS shows one
    let buttons: [String]
    let marked: Int             // which button is the one to click
    let number: Int
    var pointer = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 12) {
                Image(nsImage: icon).resizable().interpolation(.high).frame(width: 36, height: 36)
                VStack(alignment: .leading, spacing: 6) {
                    Text(text).font(.system(size: 13, weight: .semibold))
                    if !detail.isEmpty { Text(detail).font(.system(size: 12)).foregroundStyle(Color.quiet) }
                }
                .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 8) {
                Spacer()
                ForEach(Array(buttons.enumerated()), id: \.offset) { index, name in
                    if index != marked {
                        Text(name).foregroundStyle(Color.quiet).buttonPicture(Color.primary.opacity(0.08))
                    } else {
                        NumberMark(number: number).padding(.leading, 4)
                        // Tinted and not filled: the only filled button is the one that works, on the left.
                        Text(name).fontWeight(.medium).buttonPicture(Color.accentColor.opacity(0.16))
                            .overlay(RoundedRectangle(cornerRadius: 9, style: .circular).stroke(Color.accentColor, lineWidth: 2).padding(-3))
                            .overlay {
                                if pointer {
                                    GeometryReader { PointerPicture(tip: CGPoint(x: $0.size.width - 9, y: $0.size.height - 7)) }
                                }
                            }
                            .padding(.trailing, index < buttons.count - 1 ? 4 : 0)
                    }
                }
            }
            .font(.system(size: 13))
        }
        .padding(14)
        .pictureFrame()
    }
}

/// A switch with a ring around it when it is the one to click.
private struct SwitchPicture: View {
    let on: Bool
    let marked: Bool

    var body: some View {
        Capsule().fill(on ? Color.accentColor : bar)
            .frame(width: 38, height: 22)
            .overlay(alignment: on ? .trailing : .leading) {
                Circle().fill(.white).shadow(color: .black.opacity(0.25), radius: 1, y: 0.5).padding(2)
            }
            .overlay {
                if marked { Capsule(style: .circular).stroke(Color.accentColor, lineWidth: 2).frame(width: 46, height: 30) }
            }
            .overlay(alignment: .topLeading) {
                if marked { PointerPicture(tip: CGPoint(x: 27, y: 15)) }
            }
    }
}

/// The Mac's own pointer, with its tip on a point of the view it lies over.
private struct PointerPicture: View {
    let tip: CGPoint

    var body: some View {
        let cursor = NSCursor.arrow
        Image(nsImage: cursor.image).fixedSize().offset(x: tip.x - cursor.hotSpot.x, y: tip.y - cursor.hotSpot.y)
    }
}

private extension View {
    func pictureFrame() -> some View {
        background(RoundedRectangle(cornerRadius: 11).fill(Color(nsColor: .underPageBackgroundColor).opacity(0.35)))
            .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(line))
    }

    func buttonPicture(_ fill: Color) -> some View {
        padding(.horizontal, 12).padding(.vertical, 5).background(RoundedRectangle(cornerRadius: 6).fill(fill))
    }
}
