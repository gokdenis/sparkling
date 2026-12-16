import Cocoa
import WebKit

// Exports require a native folder selection. Never accept a path from the web layer.
final class LocalReader: NSObject, WKScriptMessageHandlerWithReply {
    private let queue = DispatchQueue(label: "sparkling.history", qos: .userInitiated)
    private(set) var exporting = false
    private let index: URL
    private let reader: URL

    override init() {
        index = Bundle.main.url(forResource: "index", withExtension: "html")!
        reader = Bundle.main.resourceURL!.appendingPathComponent("core/reader.py")
        super.init()
    }

    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame,
              message.frameInfo.request.url?.standardizedFileURL == index.standardizedFileURL,
              let request = message.body as? [String:String],
              let action = request["action"], ["list", "inspect", "reveal", "export", "tools"].contains(action),
              request["destination"] == nil,
              !(action == "reveal" && request["library"] != nil),
              let input = try? JSONSerialization.data(withJSONObject: request),
              input.count < 32768 else {
            replyHandler(nil, "Unavailable request")
            return
        }
        if action == "tools" {
            // Opens Apple's own installer window. No terminal and no administrator prompt from Sparkling.
            if LocalReader.pythonReady() { replyHandler(#"{"ready":true}"#, nil); return }
            #if !TEST
            let install = Process()
            install.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select")
            install.arguments = ["--install"]
            install.standardOutput = FileHandle.nullDevice
            install.standardError = FileHandle.nullDevice
            try? install.run()
            #endif
            replyHandler(#"{"ready":false,"started":true}"#, nil)
            return
        }
        if action == "export" {
            guard !exporting else { replyHandler(nil, "Copy in progress"); return }
            let destination: URL
            #if TEST
            guard let n = CommandLine.arguments.firstIndex(of:"--fixture") else {
                replyHandler(nil,"Missing fixture"); return
            }
            destination = URL(fileURLWithPath:CommandLine.arguments[n+1]).appendingPathComponent("Exports")
            #else
            let panel = NSOpenPanel()
            panel.title = "Copy backup to this Mac"
            panel.message = "Choose where to create a new folder. Existing files will stay in place."
            panel.prompt = "Copy here"
            panel.canChooseDirectories = true
            panel.canChooseFiles = false
            panel.canCreateDirectories = true
            panel.allowsMultipleSelection = false
            guard panel.runModal() == .OK, let url = panel.url else {
                replyHandler(#"{"cancelled":true}"#,nil); return
            }
            destination = url
            #endif
            var fields = request
            fields["destination"] = destination.path
            guard let payload = try? JSONSerialization.data(withJSONObject:fields) else {
                replyHandler(nil,"Invalid folder"); return
            }
            exporting = true
            queue.async {
                let output = self.query(payload)
                DispatchQueue.main.async {
                    self.exporting = false
                    #if !TEST
                    if let obj = try? JSONSerialization.jsonObject(with: Data(output.utf8)) as? [String:Any],
                       let folder = obj["folder"] as? String, !folder.contains("/"), !folder.hasPrefix(".") {
                        NSWorkspace.shared.activateFileViewerSelecting([destination.appendingPathComponent(folder)])
                    }
                    #endif
                    replyHandler(output,nil)
                }
            }
            return
        }
        if action == "reveal" {
            // Validate again in the reader before selecting a directory in Finder.
            guard let project = request["project"], let stamp = request["stamp"],
                  !project.contains("/"), !stamp.contains("/"),
                  let inspect = try? JSONSerialization.data(withJSONObject:
                    ["action":"inspect", "project":project, "stamp":stamp]) else {
                replyHandler(nil, "Invalid selection")
                return
            }
            queue.async {
                let output = self.query(inspect)
                DispatchQueue.main.async {
                    guard let obj = try? JSONSerialization.jsonObject(with: Data(output.utf8)) as? [String:Any],
                          obj["files"] != nil else { replyHandler(output,nil); return }
                    let directory = FileManager.default.homeDirectoryForCurrentUser
                        .appendingPathComponent(".labport/snapshots")
                        .appendingPathComponent(project).appendingPathComponent(stamp)
                        .appendingPathComponent("files")
                    NSWorkspace.shared.activateFileViewerSelecting([directory])
                    replyHandler("{}", nil)
                }
            }
            return
        }
        queue.async {
            let output = self.query(input)
            DispatchQueue.main.async { replyHandler(output, nil) }
        }
    }

    private static var pythonFound = false

    // On a new Mac /usr/bin/python3 is only a placeholder until Apple's
    // Command Line Tools or Xcode are installed.
    static func pythonReady() -> Bool {
        #if TEST
        if CommandLine.arguments.contains("--no-tools") { return false }
        #endif
        if pythonFound { return true }
        let select = Process(), output = Pipe()
        select.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select")
        select.arguments = ["-p"]
        select.standardOutput = output
        select.standardError = FileHandle.nullDevice
        guard (try? select.run()) != nil else { return false }
        let data = output.fileHandleForReading.readDataToEndOfFile()
        select.waitUntilExit()
        guard select.terminationStatus == 0,
              let folder = String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
        else { return false }
        pythonFound = FileManager.default.isExecutableFile(atPath: folder + "/usr/bin/python3")
        return pythonFound
    }

    private func query(_ input: Data) -> String {
        guard LocalReader.pythonReady() else { return #"{"error":"tools"}"# }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = ["-I", "-B", "-S", reader.path]
        let stdin = Pipe(), stdout = Pipe()
        process.standardInput = stdin
        process.standardOutput = stdout
        process.standardError = FileHandle.nullDevice
        #if TEST
        if let n = CommandLine.arguments.firstIndex(of:"--fixture") {
            var env = ProcessInfo.processInfo.environment
            env["HOME"] = CommandLine.arguments[n+1]
            process.environment = env
        }
        #endif
        let failure = #"{"error":"runtime"}"#
        do {
            try process.run()
            try stdin.fileHandleForWriting.write(contentsOf: input)
            try stdin.fileHandleForWriting.close()
            let data = stdout.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            guard process.terminationStatus == 0 else { return failure }
            return String(data: data, encoding: .utf8) ?? failure
        } catch { return failure }
    }
}
