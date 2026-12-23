// Draws Lurch's mark: 2 bars of a voice that grow into a mouse pointer.
//   swift make_icon.swift <folder that ends in .iconset>   the app icon at every size (macapp/build.sh runs this)
//   swift make_icon.swift --menu-bar                       MenuBarIcon.pdf and alternates/*.pdf beside this file
import Cocoa
import SwiftUI

// Every mark is drawn on an 18 by 18 grid with y pointing down, the size of a menu bar icon in points.
struct Mark {
    let voice: CGPath
    let pointer: CGPath
}

func point(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x, y: y) }

func bar(x: CGFloat, y: CGFloat, width: CGFloat, height: CGFloat) -> CGPath {
    CGPath(roundedRect: CGRect(x: x, y: y, width: width, height: height),
           cornerWidth: width / 2, cornerHeight: width / 2, transform: nil)
}

func stroke(_ path: CGPath, _ width: CGFloat) -> CGPath {
    path.copy(strokingWithWidth: width, lineCap: .round, lineJoin: .round, miterLimit: 1)
}

// The corners are rounded by `radius`, which also pushes every edge out by `radius`.
func polygon(_ corners: [CGPoint], radius: CGFloat) -> CGPath {
    let path = CGMutablePath()
    path.addLines(between: corners)
    path.closeSubpath()
    return path.union(stroke(path, radius * 2))
}

func arc(center: CGPoint, radius: CGFloat, from: CGFloat, to: CGFloat) -> CGPath {
    let path = CGMutablePath()
    path.addArc(center: center, radius: radius, startAngle: from * .pi / 180, endAngle: to * .pi / 180, clockwise: false)
    return path
}

// The bars are 5 and 9 points tall and the pointer's left edge is 13, so the pointer is the next bar.
let barsGrowIntoPointer = Mark(
    voice: bar(x: 1, y: 5, width: 2, height: 5).union(bar(x: 4, y: 3, width: 2, height: 9)),
    pointer: polygon([point(7.75, 1.75), point(7.75, 13.25), point(10.45, 10.9), point(12.5, 15.9),
                      point(14.4, 15.1), point(12.4, 10.25), point(16.25, 10.25)], radius: 0.75))

let soundArcsPushPointer = Mark(
    voice: stroke(arc(center: point(6, 6), radius: 6.4, from: 6, to: 84), 2)
        .union(stroke(arc(center: point(6, 6), radius: 10, from: 8, to: 82), 2)),
    pointer: polygon([point(1.75, 1.75), point(10.6, 5), point(6.6, 6.6), point(5, 10.6)], radius: 0.75))

let waveRunsThroughPointer: Mark = {
    let wave = CGMutablePath()
    wave.move(to: point(1, 11.2))
    wave.addCurve(to: point(7.4, 7.8), control1: point(4.2, 11.6), control2: point(4.6, 7.4))
    wave.addCurve(to: point(14, 4.6), control1: point(10, 8.2), control2: point(10.4, 5))
    let whole = polygon([point(3.75, 1.75), point(3.75, 15.75), point(7.8, 11.9), point(14.25, 11.6)], radius: 0.75)
    return Mark(voice: CGMutablePath(), pointer: whole.subtracting(stroke(wave, 1.4)))
}()

let alternates = [
    "sound-arcs-push-the-pointer": soundArcsPushPointer,
    "voice-wave-runs-through-the-pointer": waveRunsThroughPointer,
]

// The mark in use. To swap in an alternate, change `chosen` to its name above and set `chosenAt16Pixels` to nil.
let chosen = barsGrowIntoPointer
// At 16 pixels the bars are 1 pixel wide and the pointer has no tail, drawn on a 16 by 16 grid.
let chosenAt16Pixels: Mark? = Mark(
    voice: bar(x: 3, y: 6, width: 1, height: 3).union(bar(x: 5, y: 5, width: 1, height: 5)),
    pointer: polygon([point(7.5, 3.5), point(7.5, 11.5), point(9.5, 9.4), point(12.7, 9.1)], radius: 0.5))

func color(_ hex: Int) -> CGColor {
    CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: 1)
}
let ink = color(0x0E1014), inkLit = color(0x23272F), signalGreen = color(0x9BF25C), white = color(0xFFFFFF)

func fill(_ path: CGPath, _ color: CGColor, in context: CGContext) {
    context.addPath(path)
    context.setFillColor(color)
    context.fillPath()
}

func appIcon(_ pixels: Int) -> Data {
    let size = CGFloat(pixels), space = CGColorSpace(name: CGColorSpace.sRGB)!
    let context = CGContext(data: nil, width: pixels, height: pixels, bitsPerComponent: 8, bytesPerRow: 0,
                            space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!

    // Apple's grid: an 824 pixel rounded square on a 1024 pixel canvas. Small sizes use a whole-pixel margin.
    let margin = pixels <= 16 ? 1 : pixels <= 64 ? size / 16 : (size * 100 / 1024).rounded()
    let square = CGRect(x: 0, y: 0, width: size, height: size).insetBy(dx: margin, dy: margin)
    let plate = RoundedRectangle(cornerRadius: square.width * 0.225, style: .continuous).path(in: square).cgPath

    context.saveGState()
    context.setShadow(offset: CGSize(width: 0, height: -size * 0.01), blur: size * 0.025,
                      color: CGColor(srgbRed: 0, green: 0, blue: 0, alpha: 0.35))
    fill(plate, ink, in: context)
    context.restoreGState()

    context.saveGState()
    context.addPath(plate)
    context.clip()
    context.drawLinearGradient(CGGradient(colorsSpace: space, colors: [inkLit, ink] as CFArray, locations: [0, 1])!,
                               start: point(0, square.maxY), end: point(0, square.minY), options: [])
    context.restoreGState()

    // 1 unit of the mark is 1/32 of the icon, so its straight edges land on whole pixels from 32 pixels up.
    let small = pixels <= 16 ? chosenAt16Pixels : nil
    let mark = small ?? chosen
    let grid: CGFloat = small == nil ? 18 : 16
    let unit = small == nil ? size / 32 : size / 16
    context.translateBy(x: (size - grid * unit) / 2, y: (size + grid * unit) / 2)
    context.scaleBy(x: unit, y: -unit)
    fill(mark.voice, signalGreen, in: context)
    fill(mark.pointer, white, in: context)

    return NSBitmapImageRep(cgImage: context.makeImage()!).representation(using: .png, properties: [:])!
}

func writeMenuBarPDF(_ mark: Mark, to file: URL) {
    var page = CGRect(x: 0, y: 0, width: 18, height: 18)
    let context = CGContext(file as CFURL, mediaBox: &page, nil)!
    context.beginPDFPage(nil)
    context.translateBy(x: 0, y: 18)
    context.scaleBy(x: 1, y: -1)
    let black = CGColor(gray: 0, alpha: 1)
    fill(mark.voice, black, in: context)
    fill(mark.pointer, black, in: context)
    context.endPDFPage()
    context.closePDF()
}

guard CommandLine.arguments.count == 2 else {
    FileHandle.standardError.write(Data("Give a folder that ends in .iconset, or --menu-bar.\n".utf8))
    exit(1)
}
if CommandLine.arguments[1] == "--menu-bar" {
    let here = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
    try FileManager.default.createDirectory(at: here.appendingPathComponent("alternates"), withIntermediateDirectories: true)
    writeMenuBarPDF(chosen, to: here.appendingPathComponent("MenuBarIcon.pdf"))
    for (name, mark) in alternates {
        writeMenuBarPDF(mark, to: here.appendingPathComponent("alternates/\(name).pdf"))
    }
} else {
    let folder = CommandLine.arguments[1]
    for points in [16, 32, 128, 256, 512] {
        try appIcon(points).write(to: URL(fileURLWithPath: "\(folder)/icon_\(points)x\(points).png"))
        try appIcon(points * 2).write(to: URL(fileURLWithPath: "\(folder)/icon_\(points)x\(points)@2x.png"))
    }
}
