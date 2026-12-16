import AppKit
// Sparkling app icon: three rising backup bars on a dark graphite squircle.
// Follows the macOS icon grid (824 pt body on a 1024 pt canvas) with layered
// light: a soft top sheen on the body and a glass highlight on each bar.
let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let space = CGColorSpace(name: CGColorSpace.sRGB)!

func color(_ hex: UInt32, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: alpha)
}

/// Continuous-corner squircle (superellipse, n = 5), the shape macOS uses for app icons.
func squircle(_ rect: CGRect) -> CGPath {
    let path = CGMutablePath()
    let a = rect.width / 2, b = rect.height / 2, n: CGFloat = 5
    for i in 0...360 {
        let t = CGFloat(i) * .pi / 180
        let c = cos(t), s = sin(t)
        let x = rect.midX + a * (c < 0 ? -1 : 1) * pow(abs(c), 2 / n)
        let y = rect.midY + b * (s < 0 ? -1 : 1) * pow(abs(s), 2 / n)
        i == 0 ? path.move(to: CGPoint(x: x, y: y)) : path.addLine(to: CGPoint(x: x, y: y))
    }
    path.closeSubpath()
    return path
}

func gradient(_ ctx: CGContext, _ colors: [CGColor], from: CGPoint, to: CGPoint) {
    let g = CGGradient(colorsSpace: space, colors: colors as CFArray, locations: nil)!
    ctx.drawLinearGradient(g, start: from, end: to, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
}

func draw(_ ctx: CGContext) {
    let body = CGRect(x: 100, y: 100, width: 824, height: 824)
    let shape = squircle(body)
    // Drop shadow under the body.
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -14), blur: 34, color: color(0x000000, 0.45))
    ctx.addPath(shape); ctx.setFillColor(color(0x141517)); ctx.fillPath()
    ctx.restoreGState()
    // Body: graphite, lighter at the top.
    ctx.saveGState()
    ctx.addPath(shape); ctx.clip()
    gradient(ctx, [color(0x2c3033), color(0x17191b), color(0x0e0f10)], from: CGPoint(x: 512, y: 924), to: CGPoint(x: 512, y: 100))
    // A faint green glow behind the bars.
    let glow = CGGradient(colorsSpace: space, colors: [color(0x99dfaf, 0.22), color(0x99dfaf, 0)] as CFArray, locations: [0, 1])!
    ctx.drawRadialGradient(glow, startCenter: CGPoint(x: 540, y: 470), startRadius: 0, endCenter: CGPoint(x: 540, y: 470), endRadius: 430, options: [])
    ctx.restoreGState()
    // Rim: light catching the top edge of the material.
    ctx.saveGState()
    ctx.addPath(shape); ctx.setLineWidth(5)
    ctx.replacePathWithStrokedPath(); ctx.clip()
    gradient(ctx, [color(0xffffff, 0.30), color(0xffffff, 0.04), color(0xffffff, 0.10)], from: CGPoint(x: 512, y: 924), to: CGPoint(x: 512, y: 100))
    ctx.restoreGState()
    // Three rising bars: each backup builds on the one before.
    for i in 0..<3 {
        let x = CGFloat(262 + i * 172), y = CGFloat(262 + i * 70)
        let bar = CGMutablePath()
        bar.move(to: CGPoint(x: x, y: y))
        bar.addLine(to: CGPoint(x: x + 132, y: y + 64))
        bar.addLine(to: CGPoint(x: x + 132, y: y + 432))
        bar.addLine(to: CGPoint(x: x, y: y + 368))
        bar.closeSubpath()
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -10), blur: 22, color: color(0x000000, 0.5))
        ctx.addPath(bar); ctx.setFillColor(color(0x8fdba6)); ctx.fillPath()
        ctx.restoreGState()
        ctx.saveGState()
        ctx.addPath(bar); ctx.clip()
        let strength = 0.55 + 0.15 * CGFloat(i)
        gradient(ctx, [color(0xd4f7df), color(0x9fe5b6), color(0x5fbf82, strength)],
                 from: CGPoint(x: x, y: y + 432), to: CGPoint(x: x + 132, y: y))
        // Glass highlight along the top edge of each bar.
        gradient(ctx, [color(0xffffff, 0.55), color(0xffffff, 0)], from: CGPoint(x: x, y: y + 432), to: CGPoint(x: x, y: y + 330))
        ctx.restoreGState()
    }
}

for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let n = size * scale
        let ctx = CGContext(data: nil, width: n, height: n, bitsPerComponent: 8, bytesPerRow: 0, space: space,
                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        ctx.interpolationQuality = .high
        ctx.scaleBy(x: CGFloat(n) / 1024, y: CGFloat(n) / 1024)
        draw(ctx)
        let image = NSBitmapImageRep(cgImage: ctx.makeImage()!)
        let suffix = scale == 1 ? "" : "@2x"
        try image.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
func chunk(_ code: String, _ data: Data) -> Data {
    var length = UInt32(data.count + 8).bigEndian
    return Data(code.utf8) + withUnsafeBytes(of: &length) { Data($0) } + data
}
var payload = Data()
for (code, name) in [("icp4", "16x16"), ("icp5", "32x32"), ("icp6", "32x32@2x"), ("ic07", "128x128"), ("ic08", "256x256"), ("ic09", "512x512"), ("ic10", "512x512@2x")] {
    payload += chunk(code, try Data(contentsOf: folder.appendingPathComponent("icon_\(name).png")))
}
try chunk("icns", payload).write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
