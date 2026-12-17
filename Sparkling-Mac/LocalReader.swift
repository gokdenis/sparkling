import Cocoa
import WebKit

// Exports require a native folder selection. Never accept a path from the web layer.
final class LocalReader: NSObject, WKScriptMessageHandlerWithReply {
    private let queue = DispatchQueue(label: "sparkling.history", qos: .userInitiated)
    private(set) var exporting = false
    private let index: URL

    override init() {
        index = Bundle.main.url(forResource: "index", withExtension: "html")!
        super.init()
    }

    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame,
              message.frameInfo.request.url?.standardizedFileURL == index.standardizedFileURL,
              let request = message.body as? [String:String],
              let action = request["action"], ["list", "inspect", "reveal", "export", "progress"].contains(action),
              request["destination"] == nil,
              !(action == "reveal" && request["library"] != nil),
              let input = try? JSONSerialization.data(withJSONObject: request),
              input.count < 32768 else {
            replyHandler(nil, "Unavailable request")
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

    static let worker = Bundle.main.executableURL!.deletingLastPathComponent().appendingPathComponent("SparklingWorker")
    static func pythonReady() -> Bool {
        #if TEST
        if CommandLine.arguments.contains("--no-tools") { return false }
        #endif
        return FileManager.default.isExecutableFile(atPath: worker.path)
    }

    private func query(_ input: Data) -> String {
        guard LocalReader.pythonReady() else { return #"{"error":"tools"}"# }
        let process = Process()
        process.executableURL = LocalReader.worker
        process.arguments = ["reader"]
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
