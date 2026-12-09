import AppKit

let size = NSSize(width: 1024, height: 1024)
let image = NSImage(size: size, flipped: false) { _ in
    let tile = NSBezierPath(roundedRect: NSRect(x: 86, y: 86, width: 852, height: 852),
                            xRadius: 185, yRadius: 185)
    let dark = NSColor(srgbRed: 0.044, green: 0.068, blue: 0.102, alpha: 1)
    let teal = NSColor(srgbRed: 0.077, green: 0.22, blue: 0.25, alpha: 1)
    NSGradient(starting: dark, ending: teal)?.draw(in: tile, angle: 54)
    NSColor(srgbRed: 0.34, green: 0.84, blue: 0.82, alpha: 0.32).setStroke()
    tile.lineWidth = 7
    tile.stroke()

    let mint = NSColor(srgbRed: 0.36, green: 0.94, blue: 0.84, alpha: 1)
    let points: [NSPoint] = [
        .init(x: 300, y: 638), .init(x: 640, y: 638), .init(x: 577, y: 574),
        .init(x: 411, y: 574), .init(x: 370, y: 528), .init(x: 625, y: 528),
        .init(x: 737, y: 638), .init(x: 789, y: 638), .init(x: 602, y: 407),
        .init(x: 500, y: 407), .init(x: 547, y: 464), .init(x: 307, y: 464),
        .init(x: 235, y: 383), .init(x: 235, y: 536),
    ]
    let emblem = NSBezierPath()
    emblem.move(to: points[0])
    for point in points.dropFirst() { emblem.line(to: point) }
    emblem.close()
    mint.setFill()
    emblem.fill()
    NSColor(srgbRed: 0.98, green: 0.71, blue: 0.28, alpha: 1).setFill()
    NSBezierPath(roundedRect: NSRect(x: 650, y: 328, width: 132, height: 17),
                 xRadius: 8, yRadius: 8).fill()
    return true
}
let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
