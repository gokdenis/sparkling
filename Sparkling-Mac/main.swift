import Cocoa
import WebKit

// Keep in step with --rail in index.html: the sidebar is 252 points wide, 212 below 980.
let paneInset: CGFloat = 8
func railWidth(_ width: CGFloat) -> CGFloat { width < 980 ? 212 : 252 }

/// Lets the top of the sidebar move the window, as the title bar did.
final class DragStrip: NSView {
    override var mouseDownCanMoveWindow: Bool { true }
    override func mouseDown(with event: NSEvent) {
        if event.clickCount == 2 { window?.performZoom(nil) } else { window?.performDrag(with: event) }
    }
}

/// System material behind the interface. Liquid Glass on macOS 26 and later,
/// the translucent sidebar material before that. Content stays on a solid layer.
final class Chrome: NSView {
    let pane: NSView
    let web: WKWebView
    let strip = DragStrip()
    // The header buttons start 17 pt below the top edge (68 pt header, 34 pt controls), so this band stays clear of them.
    let band = DragStrip()
    init(web: WKWebView) {
        self.web = web
        if #available(macOS 26.0, *) {
            let glass = NSGlassEffectView()
            glass.style = .regular
            glass.cornerRadius = 16
            // A dark tint keeps sidebar text readable over bright wallpapers.
            glass.tintColor = NSColor(calibratedRed: 0.11, green: 0.114, blue: 0.125, alpha: 0.86)
            pane = glass
        } else {
            let material = NSVisualEffectView()
            material.material = .sidebar
            material.blendingMode = .behindWindow
            material.state = .followsWindowActiveState
            material.wantsLayer = true
            material.layer?.cornerRadius = 12
            material.layer?.masksToBounds = true
            pane = material
        }
        super.init(frame: .zero)
        addSubview(pane)
        addSubview(web)
        addSubview(strip)
        addSubview(band)
    }
    required init?(coder: NSCoder) { nil }
    override var isFlipped: Bool { true }
    override func layout() {
        super.layout()
        web.frame = bounds
        let rail = railWidth(bounds.width)
        pane.frame = NSRect(x: paneInset, y: paneInset, width: rail - 2 * paneInset, height: bounds.height - 2 * paneInset)
        strip.frame = NSRect(x: 0, y: 0, width: rail, height: 52)
        band.frame = NSRect(x: rail, y: 0, width: bounds.width - rail, height: 14)
    }
}

final class Desktop: NSObject, NSApplicationDelegate, WKNavigationDelegate, NSWindowDelegate {
    let bridge = SessionBridge()
    let history = LocalReader()
    var window: NSWindow!
    var view: WKWebView!
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.appearance = NSAppearance(named: .darkAqua)
        let bar = NSMenu()
        let appMenu = NSMenu()
        bar.addItem(withTitle: "Sparkling", action: nil, keyEquivalent: "").submenu = appMenu
        appMenu.addItem(withTitle: "Quit Sparkling", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = NSMenu(title: "Edit")
        for (name,key) in [("Undo","z"),("Cut","x"),("Copy","c"),("Paste","v"),("Select All","a")] {
            edit.addItem(withTitle: name, action: NSSelectorFromString(name == "Select All" ? "selectAll:" : name.lowercased()+":"), keyEquivalent:key)
        }
        bar.addItem(withTitle:"Edit",action:nil,keyEquivalent:"").submenu = edit
        NSApp.mainMenu = bar
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        // Tells the page that a system material sits behind the sidebar.
        config.userContentController.addUserScript(WKUserScript(
            source: "document.documentElement.classList.add('material')",
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        config.userContentController.addScriptMessageHandler(history, contentWorld: .page, name: "historyReader")
        config.userContentController.addScriptMessageHandler(bridge, contentWorld: .page, name: "sessionBridge")
        view = WKWebView(frame:.zero,configuration:config)
        view.setValue(false, forKey: "drawsBackground")
        view.underPageBackgroundColor = .clear
        view.navigationDelegate = self
        var bounds = NSRect(x:0,y:0,width:1160,height:790)
        #if TEST
        if CommandLine.arguments.contains("--compact") {
            bounds.size = NSSize(width:840,height:600)
        }
        #endif
        window = NSWindow(contentRect:bounds,styleMask:[.titled,.closable,.miniaturizable,.resizable,.fullSizeContentView],
                          backing:.buffered,defer:false)
        window.title = "Sparkling"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        // An empty unified toolbar gives the macOS 26+ window metrics: the window controls sit
        // 19 pt from the top and left, inside the sidebar pane (8 pt inset) instead of on its edge,
        // and the window corner matches the pane. Clicks below still reach the interface.
        window.toolbar = NSToolbar(identifier: "Sparkling")
        window.toolbarStyle = .unified
        // The sidebar glass floats over the app's own dark surface, not over the desktop.
        window.backgroundColor = NSColor(calibratedRed:0.094,green:0.098,blue:0.106,alpha:1)
        window.delegate = self
        window.contentView = Chrome(web: view)
        window.contentMinSize = NSSize(width:840,height:600)
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        guard let file = Bundle.main.url(forResource:"index",withExtension:"html") else { fatalError("Missing interface") }
        view.loadFileURL(file,allowingReadAccessTo:file)
    }
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if history.exporting {
            let alert = NSAlert()
            alert.messageText = "A copy is still being verified"
            alert.informativeText = "Wait for the copy to finish, then quit Sparkling."
            alert.runModal()
            return .terminateCancel
        }
        if bridge.active || bridge.busy {
            let alert = NSAlert()
            alert.messageText = "Close the DGX session?"
            alert.informativeText = "JupyterLab and automatic backups will stop. Save open editors and use Back up now before leaving. The reservation itself will not change."
            alert.addButton(withTitle: "Keep working")
            alert.addButton(withTitle: "Quit Sparkling")
            if alert.runModal() != .alertSecondButtonReturn { return .terminateCancel }
        }
        bridge.close()
        return .terminateNow
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication) -> Bool {true}
    func webView(_ view: WKWebView, decidePolicyFor navigation: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let index = Bundle.main.url(forResource: "index", withExtension: "html")!
        decisionHandler(navigation.request.url?.standardizedFileURL == index.standardizedFileURL ? .allow : .cancel)
    }
    #if TEST
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        let example = CommandLine.arguments.contains("--sample")
        if example {
            webView.evaluateJavaScript("void switchLibrary()")
        }
        // --after runs the script first, then captures the state it leaves (used for documentation images).
        let after = CommandLine.arguments.contains("--after")
        func shoot(_ done: @escaping () -> Void) {
            self.view.takeSnapshot(with:nil) { image,error in
                guard let data=image?.tiffRepresentation,let png=NSBitmapImageRep(data:data)?.representation(using:.png,properties:[:]) else { exit(2) }
                try! png.write(to:URL(fileURLWithPath:CommandLine.arguments[1]))
                done()
            }
        }
        func script(_ done: @escaping (Int32) -> Void) {
            let script=try! String(contentsOfFile:CommandLine.arguments[2], encoding:.utf8)
            self.view.callAsyncJavaScript(script, arguments: [:], in: nil, in: .page) { result in
                switch result {
                case .success(let value):
                    print(value)
                    done((value as? String) == "PASS" ? 0 : 1)
                case .failure(let error):
                    print(error)
                    done(1)
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline:.now()+(example ? 1.2 : 0.6)) {
            if after {
                script { code in DispatchQueue.main.asyncAfter(deadline:.now()+0.5) { shoot { exit(code) } } }
            } else {
                shoot { script { exit($0) } }
            }
        }
    }
    #endif
}
let app=NSApplication.shared
let delegate=Desktop()
app.delegate=delegate
app.setActivationPolicy(.regular)
app.run()
