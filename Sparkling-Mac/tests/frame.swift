import AppKit
// Places a WKWebView capture of Sparkling inside its macOS 26+ window for the
// documentation images: the dark window surface, the inset sidebar pane, window
// controls and shadow. The interface pixels are the app's own rendering.
// Usage: frame.swift capture.png output.png [hero]
let args = CommandLine.arguments
let capture = NSBitmapImageRep(data: try! Data(contentsOf: URL(fileURLWithPath: args[1])))!.cgImage!
let hero = args.count > 3
let space = CGColorSpace(name: CGColorSpace.sRGB)!
func color(_ hex: UInt32, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: alpha)
}
let scale: CGFloat = 2
let w = CGFloat(capture.width), h = CGFloat(capture.height)
let margin: CGFloat = hero ? 150 * scale : 40 * scale
let canvas = CGSize(width: w + margin * 2, height: h + margin * 2)
let ctx = CGContext(data: nil, width: Int(canvas.width), height: Int(canvas.height), bitsPerComponent: 8, bytesPerRow: 0,
                    space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
if hero {
    // Backdrop: deep graphite with two soft green light sources.
    ctx.setFillColor(color(0x0b0c0d)); ctx.fill(CGRect(origin: .zero, size: canvas))
    for (x, y, r, a) in [(0.18, 0.85, 0.75, 0.30), (0.92, 0.12, 0.65, 0.18)] as [(CGFloat, CGFloat, CGFloat, CGFloat)] {
        let g = CGGradient(colorsSpace: space, colors: [color(0x5fbf82, a), color(0x5fbf82, 0)] as CFArray, locations: [0, 1])!
        let c = CGPoint(x: canvas.width * x, y: canvas.height * y)
        ctx.drawRadialGradient(g, startCenter: c, startRadius: 0, endCenter: c, endRadius: canvas.width * r, options: [])
    }
}
let window = CGRect(x: margin, y: margin, width: w, height: h)
let corner: CGFloat = 24 * scale  // macOS 26+ window with a unified toolbar
let outline = CGPath(roundedRect: window, cornerWidth: corner, cornerHeight: corner, transform: nil)
ctx.saveGState()
ctx.setShadow(offset: CGSize(width: 0, height: -22 * scale), blur: 60 * scale, color: color(0x000000, hero ? 0.7 : 0.45))
ctx.addPath(outline); ctx.setFillColor(color(0x18191b)); ctx.fillPath()
ctx.restoreGState()
ctx.saveGState()
ctx.addPath(outline); ctx.clip()
// Sidebar pane, matching main.swift: inset 8 pt, 252 pt rail (212 below 980 pt), radius 16 pt.
let rail: CGFloat = (w / scale < 980 ? 212 : 252) * scale, inset = 8 * scale
let pane = CGRect(x: window.minX + inset, y: window.minY + inset, width: rail - inset * 2, height: h - inset * 2)
let panePath = CGPath(roundedRect: pane, cornerWidth: 16 * scale, cornerHeight: 16 * scale, transform: nil)
ctx.saveGState()
ctx.setShadow(offset: CGSize(width: 0, height: -2 * scale), blur: 12 * scale, color: color(0x000000, 0.45))
ctx.addPath(panePath); ctx.setFillColor(color(0x36373c)); ctx.fillPath()  // measured tinted glass, --glass in index.html
ctx.restoreGState()
ctx.saveGState()
ctx.addPath(panePath); ctx.setLineWidth(1.5 * scale); ctx.replacePathWithStrokedPath(); ctx.clip()
let rim = CGGradient(colorsSpace: space, colors: [color(0xffffff, 0.22), color(0xffffff, 0.05), color(0xffffff, 0.09)] as CFArray, locations: nil)!
ctx.drawLinearGradient(rim, start: CGPoint(x: 0, y: pane.maxY), end: CGPoint(x: 0, y: pane.minY), options: [])
ctx.restoreGState()
ctx.draw(capture, in: window)
// Window controls: 14 pt buttons 19 pt from the top and left, 23 pt apart (measured with the unified toolbar).
for (i, hex) in [0xff5f57, 0xfebc2e, 0x28c840].enumerated() {
    let c = CGPoint(x: window.minX + (26 + CGFloat(i) * 23) * scale, y: window.maxY - 26 * scale)
    ctx.setFillColor(color(UInt32(hex)))
    ctx.fillEllipse(in: CGRect(x: c.x - 7 * scale, y: c.y - 7 * scale, width: 14 * scale, height: 14 * scale))
}
ctx.restoreGState()
// Window edge.
ctx.addPath(outline); ctx.setLineWidth(1 * scale); ctx.setStrokeColor(color(0xffffff, 0.12)); ctx.strokePath()
let out = NSBitmapImageRep(cgImage: ctx.makeImage()!)
try! out.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: args[2]))
