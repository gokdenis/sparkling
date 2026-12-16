import Cocoa
import WebKit
import UniformTypeIdentifiers

final class SessionBridge: NSObject, WKScriptMessageHandlerWithReply {
    private let queue = DispatchQueue(label: "sparkling.session", qos: .userInitiated)
    private var worker: Process?
    private var requestPipe: Pipe?
    private var responsePipe: Pipe?
    private(set) var active = false
    private(set) var busy = false
    private var activity: NSObjectProtocol?
    private var noticeLevel = 0
    private var hadFailure = false

    private func sessionChanged(_ session: [String:Any], state: String) {
        active = ["connected","uncertain"].contains(state)
        if active, activity == nil {
            activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated],
                reason: "Monitor scheduled project backups")
        }
        if !active {
            if let activity = activity { ProcessInfo.processInfo.endActivity(activity) }
            activity = nil
            noticeLevel = 0
            hadFailure = false
            return
        }
        let left = (session["end"] as? Double ?? 0) - Date().timeIntervalSince1970
        let level = left <= 30 ? 2 : left <= 120 ? 1 : 0
        let failed = state == "uncertain"
        if !NSApp.isActive && (level > noticeLevel || (failed && !hadFailure)) {
            NSApp.requestUserAttention(.informationalRequest)
        }
        noticeLevel = level
        hadFailure = failed
    }

    private var selectedKey: String?
    private let commands = ["defaults","connect","status","new","restore","resume","check",
                            "save","course","import","upload","example","packages","setPackages","sizes","setScope","gpuTest","lab","prepare","disconnect"]

    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame,
              message.frameInfo.request.url?.standardizedFileURL == Bundle.main.url(forResource:"index",withExtension:"html")?.standardizedFileURL,
              var request = message.body as? [String:String], let action = request["action"] else {
            replyHandler(nil, "Invalid request")
            return
        }
        if action == "upload" {
            guard active, !busy, request["source"] == nil, let project = request["project"] else {
                replyHandler(nil,"Unavailable upload"); return
            }
            #if TEST
            guard let n = CommandLine.arguments.firstIndex(of:"--fixture") else {
                replyHandler(nil,"Missing fixture"); return
            }
            request["source"] = URL(fileURLWithPath: CommandLine.arguments[n+1])
                .appendingPathComponent("local-course.py").path
            #else
            let panel = NSOpenPanel()
            panel.title = "Add a file to " + project
            panel.message = "Choose a .py or .ipynb file up to 12 MiB. Sparkling will send a copy to the active DGX project and back it up."
            panel.prompt = "Upload copy"
            panel.allowedContentTypes = ["py","ipynb"].compactMap { UTType(filenameExtension:$0) }
            panel.allowsMultipleSelection = false
            panel.resolvesAliases = false
            guard panel.runModal() == .OK, let url = panel.url else {
                replyHandler(["cancelled":true],nil); return
            }
            request["source"] = url.path
            #endif
        }
        if action == "chooseKey" {
            let panel = NSOpenPanel()
            panel.title = "Select SSH identity"
            panel.directoryURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".ssh")
            panel.showsHiddenFiles = true
            panel.allowsMultipleSelection = false
            if panel.runModal() == .OK, let url = panel.url {
                selectedKey = url.path
                replyHandler(["selected":true],nil)
            } else { replyHandler(["selected":false],nil) }
            return
        }
        if action == "connect" {
            if request["key"] == "picked", let selectedKey = selectedKey { request["key"] = selectedKey }
            else if request["key"] != "saved" { request["key"] = "" }
        }
        guard commands.contains(action), var data = try? JSONSerialization.data(withJSONObject:request),
              data.count <= 32768 else { replyHandler(nil,"Unsupported operation"); return }
        data.append(10)
        if busy { replyHandler(["busy":true],nil); return }
        busy = true
        let payload = data
        queue.async {
            let response = self.query(payload)
            DispatchQueue.main.async {
                self.busy = false
                var answer = response
                if let session = answer["session"] as? [String:Any], let state = session["state"] as? String {
                    self.sessionChanged(session, state: state)
                }
                if let browser = answer.removeValue(forKey:"browser") as? [String:Any],
                   let port = browser["port"] as? Int, (1...65535).contains(port),
                   let token = browser["token"] as? String,
                   token.range(of:"^[0-9a-f]{64}$",options:.regularExpression) != nil,
                   let url = URL(string:"http://127.0.0.1:\(port)/lab?token=\(token)") {
                    #if TEST
                    answer["opened"] = true
                    #else
                    if !NSWorkspace.shared.open(url) { answer["message"] = "Could not open the default browser. Try again." }
                    #endif
                }
                replyHandler(answer,nil)
            }
        }
    }

    private func start() throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath:"/usr/bin/python3")
        process.arguments = ["-I","-B","-S",Bundle.main.resourceURL!.appendingPathComponent("core/desktop.py").path]
        let stdin = Pipe(), stdout = Pipe()
        process.standardInput = stdin
        process.standardOutput = stdout
        process.standardError = FileHandle.nullDevice
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
        #if TEST
        if let n = CommandLine.arguments.firstIndex(of:"--fixture") {
            let path = CommandLine.arguments[n+1]
            env["HOME"] = path
            env["PATH"] = path+"/bin:"+env["PATH"]!
        }
        #endif
        process.environment = env
        try process.run()
        worker = process
        requestPipe = stdin
        responsePipe = stdout
    }

    private func query(_ payload: Data) -> [String:Any] {
        do {
            if worker?.isRunning != true { try start() }
            try requestPipe!.fileHandleForWriting.write(contentsOf:payload)
            var reply = Data()
            while reply.last != 10 && reply.count < 4*1024*1024 {
                let part = responsePipe!.fileHandleForReading.availableData
                if part.isEmpty { break }
                reply.append(part)
            }
            if let obj = try JSONSerialization.jsonObject(with:reply) as? [String:Any] { return obj }
        } catch { }
        close()
        return ["message":"Session worker unavailable. Check Python 3 and reconnect.","session":["state":"offline"]]
    }

    func close() {
        try? requestPipe?.fileHandleForWriting.close()
    }
}
