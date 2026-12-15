import AppKit
import SwiftUI
import UniformTypeIdentifiers

private func preferredLanguage() -> String {
    UserDefaults.standard.string(forKey: "uiLanguage")
        ?? ((Locale.preferredLanguages.first ?? "en").hasPrefix("zh") ? "zh" : "en")
}

private func tr(_ chinese: String, _ english: String) -> String {
    preferredLanguage() == "zh" ? chinese : english
}

/// Lines in an analysis/compatibility report that need the user's attention.
private func reportLineNeedsAttention(_ line: String) -> Bool {
    let markers = ["✗", "结论", "Result", "Verdict", "注意", "Note",
                   "新增", "Added", "移除", "Removed", "变化", "Changed"]
    return markers.contains { line.contains($0) }
}

private var appVersionLabel: String {
    let version = Bundle.main.object(forInfoDictionaryKey: "NightCityReleaseVersion") as? String
        ?? Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    return "Cyberpunk 2077 · \(version)"
}

private func listSeparator() -> String { tr("、", ", ") }
private func errorSeparator() -> String { tr("；", "; ") }

private let appName = "Night City Mod Manager"
private let accent = Color(red: 0.61, green: 0.94, blue: 0.80)
private let windowBackground = Color(red: 0.066, green: 0.083, blue: 0.104)
private let sidebar = Color(red: 0.092, green: 0.111, blue: 0.138)
private let panel = Color.white.opacity(0.05)
private let divider = Color.white.opacity(0.10)

enum Profile: String, CaseIterable, Identifiable {
    case crossover, native
    var id: String { rawValue }
    var title: String { self == .crossover ? "CrossOver" : tr("Steam Mac 原生版", "Steam for Mac") }
}

enum Detail: String, CaseIterable, Identifiable {
    case preview = "安装预览"
    case doctor = "游戏检查"
    case status = "更新状态"
    case port = "Mac 移植"
    case history = "安装记录"
    var title: String {
        switch self {
        case .preview: tr("安装预览", "Preview")
        case .doctor: tr("游戏检查", "Game check")
        case .status: tr("更新状态", "Updates")
        case .port: tr("Mac 移植", "Mac ports")
        case .history: tr("安装记录", "History")
        }
    }
    var id: String { rawValue }
}

struct PortReport: Decodable {
    var complete: Bool? = nil
    let action: String?
    let code: Int?
    let zip: String?
    let output: String?
    let lines: [String]?
}

struct Report: Decodable {
    let profile: String?
    let gameVersion: String?
    let gameUuid: String?
    let red4extVersion: String?
    let supportedVersion: String?
    let verdict: String?
    let verdictNote: String?
    let drift: String?
    let error: String?
    var verdictLabel: String {
        switch verdict {
        case "ok": tr("版本匹配", "Version matches")
        case "mismatch": tr("版本不匹配", "Version mismatch")
        case "missing": tr("未安装 RED4ext", "RED4ext missing")
        default: error ?? tr("未知", "Unknown")
        }
    }
    var verdictColor: Color {
        switch verdict {
        case "ok": accent
        case "mismatch": Color.orange
        case "missing": Color.orange
        default: Color.secondary
        }
    }
}

struct Package: Decodable, Identifiable {
    let path, title, group: String
    let errors, needs: [String]
    let framework: String?
    let state: String?
    var id: String { path }
    var isFramework: Bool { group == "framework" }
}

struct Change: Codable, Identifiable {
    let path: String
    let replace: Bool
    let oldHash, newHash, source: String?
    var id: String { path }
}

struct FrameworkState: Decodable {
    let installed: [String]
    let missing: [String]
    let tracked: Bool
}

struct Record: Decodable, Identifiable {
    let id, status, date: String
    let count: Int
    var files: [Change] = []
    let sources: [String]?
    let kind, rolledBackAt: String?
    var unfinished: Bool { status == "pending" || status == "rolling-back" }
    var title: String {
        if kind == "frameworks" { return tr("Mac 前置", "Mac frameworks") }
        if let sources, !sources.isEmpty { return sources.joined(separator: listSeparator()) }
        return tr("记录 ", "Record ") + String(id.prefix(8))
    }
    var label: String {
        switch status {
        case "installed": tr("已安装", "Installed")
        case "pending": tr("安装中断", "Installation interrupted")
        case "rolling-back": tr("回退中断", "Rollback interrupted")
        case "rolled-back": tr("已回退", "Rolled back")
        default: status
        }
    }
}

struct AIDraft: Codable {
    let fingerprint: String
    let files: [String: String]
}

struct FileCollision: Decodable, Identifiable {
    let path: String
    let packages: [String]
    var id: String { path }
}

struct TaskProgress: Decodable, Sendable {
    let phase: String
    let completed, total: Int
    var label: String {
        switch phase {
        case "scan": tr("扫描安装包", "Scanning packages")
        case "preview": tr("校验预览文件", "Verifying files")
        case "stage": tr("暂存与备份", "Staging and backing up")
        case "commit": tr("写入文件", "Writing files")
        case "restore": tr("恢复文件", "Restoring files")
        case "frameworks": tr("准备前置包", "Preparing frameworks")
        default: tr("处理中", "Working")
        }
    }
}

struct StorageUsage: Decodable {
    let cache: Int64
    let backups: Int64?
}

struct Reply: Decodable {
    var storage: StorageUsage? = nil
    var releaseTag: String? = nil
    var collisions: [FileCollision]? = nil
    var models: [String]? = nil
    var repositories: [String]? = nil
    var aiDraft: AIDraft? = nil
    var diagnostics: String? = nil
    let ok: Bool
    let message: String
    var path: String? = nil
    var portProject: String? = nil
    var blockers: [String]? = nil
    var packages: [Package]? = nil
    var order: [String]? = nil
    var changes: [Change]? = nil
    var details: [String]? = nil
    var history: [Record]? = nil
    var report: Report? = nil
    var status: [String]? = nil
    var warnings: [String]? = nil
    var port: PortReport? = nil
    var frameworks: FrameworkState? = nil
    var conflict: Bool? = nil
}

struct Request: Encodable {
    let command, profile, source: String
    let game: String?
    var files: [String] = []
    var required: [String] = []
    var replace = false
    var expected: [Change]? = nil
    var transaction: String? = nil
    var portKit: String? = nil
    var macZip: String? = nil
    var aiDraft: AIDraft? = nil
    var aiModel: String? = nil
    var reviewNote: String? = nil
    var sourceFolder: String? = nil
    var provider: String? = nil
    var apiKey: String? = nil
    var diagnostics: String? = nil
    var exportPartial = false
    var portAction: String? = nil
    var zip: String? = nil
    var output: String? = nil
    var project: String? = nil
    var plugin: String? = nil
    var endpoint: String? = nil
    var trustManifest: Bool? = nil
    var takeover: Bool? = nil
    var currentVersion: String? = nil
    var includeBeta: Bool? = nil
}

final class Cancellation: @unchecked Sendable {
    private let lock = NSLock()
    private var process: Process?
    private var isCancelled = false

    func attach(_ running: Process) {
        lock.lock()
        process = running
        let cancelled = isCancelled
        lock.unlock()
        if cancelled && running.isRunning { running.terminate() }
    }

    func cancel() {
        lock.lock()
        isCancelled = true
        let running = process
        lock.unlock()
        if let running, running.isRunning { running.terminate() }
    }

    func reset() {
        lock.lock()
        process = nil
        isCancelled = false
        lock.unlock()
    }

    var cancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return isCancelled
    }
}

enum Backend {
    // Drain stderr concurrently. A verbose subprocess must never block the JSON response.
    private static func readEvents(_ handle: FileHandle, report: @Sendable (TaskProgress) -> Void) -> String {
        var buffer = Data()
        var tail = Data()
        while true {
            let chunk = handle.availableData
            guard !chunk.isEmpty else { break }
            buffer.append(chunk)
            while let end = buffer.firstIndex(of: 10) {
                let line = buffer[..<end]
                if let event = try? JSONDecoder().decode(TaskProgress.self, from: line),
                   event.total > 0, (0...event.total).contains(event.completed) {
                    report(event)
                } else {
                    tail.append(line)
                    tail.append(10)
                    tail = Data(tail.suffix(4096))
                }
                buffer.removeSubrange(...end)
            }
            if buffer.count > 16384 { buffer = Data(buffer.suffix(4096)) }
        }
        tail.append(buffer)
        return String(decoding: tail.suffix(4096), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func call(_ request: Request, cancellation: Cancellation? = nil,
                     report: @escaping @Sendable (TaskProgress) -> Void = { _ in }) async -> Reply {
        do {
            guard let resources = Bundle.main.resourceURL else {
                return Reply(ok: false, message: tr("应用资源缺失，请重新解压 App。", "App resources are missing. Extract the release archive again."))
            }
            let runtime = resources.appendingPathComponent("Runtime")
            let process = Process()
            process.executableURL = runtime.appendingPathComponent("bin/python3.14")
            process.arguments = ["-B", "-s", "-S", resources.appendingPathComponent("bridge.py").path]
            var env = ProcessInfo.processInfo.environment
            for name in env.keys.filter({ $0.hasPrefix("PYTHON") || $0.hasPrefix("DYLD_") }) {
                env.removeValue(forKey: name)
            }
            env["NIGHTCITY_PORT_KIT"] = request.portKit
            env["NIGHTCITY_LANG"] = preferredLanguage()
            env["PYTHONHOME"] = runtime.path
            env["NIGHTCITY_PROGRESS"] = "1"
            process.environment = env
            let input = Pipe()
            let output = Pipe()
            let errors = Pipe()
            process.standardInput = input
            process.standardOutput = output
            process.standardError = errors  // keep stderr away from the JSON stream
            let payload = try JSONEncoder().encode(request)
            try process.run()
            cancellation?.attach(process)
            let stream = errors.fileHandleForReading
            let reader = Task.detached { readEvents(stream, report: report) }
            do {
                try input.fileHandleForWriting.write(contentsOf: payload)
                try input.fileHandleForWriting.close()
            } catch {
                try? input.fileHandleForWriting.close()
                if process.isRunning { process.terminate() }
                throw error
            }
            let data = output.fileHandleForReading.readDataToEndOfFile()
            let errorText = await reader.value
            process.waitUntilExit()
            if cancellation?.cancelled == true && process.terminationReason == .uncaughtSignal {
                return Reply(ok: false, message: tr("已取消操作", "Operation cancelled"))
            }
            guard process.terminationStatus == 0 else {
                let detail = errorText.isEmpty ? String(decoding: data, as: UTF8.self) : errorText
                return Reply(ok: false, message: String(detail.suffix(800))
                    .trimmingCharacters(in: .whitespacesAndNewlines))
            }
            return try JSONDecoder().decode(Reply.self, from: data)
        } catch {
            return Reply(ok: false, message: tr("无法运行安装操作。\(error.localizedDescription)", "Could not run the operation. \(error.localizedDescription)"))
        }
    }
}

private let frameworks: [(String, String)] = [
    ("redscript", "redscript"), ("red4ext", "RED4ext"), ("cet", "Cyber Engine Tweaks"),
    ("archivexl", "ArchiveXL"), ("tweakxl", "TweakXL"), ("codeware", "Codeware"),
    ("input-loader", "Input Loader"), ("mod-settings", "Mod Settings"),
    ("native-settings-ui", "Native Settings UI"), ("virtual-atelier", "Virtual Atelier"),
]

@MainActor
final class Model: ObservableObject {
    @Published var profile: Profile {
        didSet { UserDefaults.standard.set(profile.rawValue, forKey: "profile") }
    }
    @Published var source: String {
        didSet { UserDefaults.standard.set(source, forKey: "source") }
    }
    @Published var game: String? {
        didSet { UserDefaults.standard.set(game, forKey: "game-\(profile.rawValue)") }
    }
    @Published var detail = Detail.doctor
    @Published var packages: [Package] = []
    @Published var selected: Set<String> = []
    @Published var required: Set<String> = []
    @Published var imported: [String] = []
    @Published var doctor: Reply? = nil
    @Published var preview: Reply? = nil
    @Published var records: [Record] = []
    @Published var historySearch = ""
    @Published var historyFilter = "all"
    var needsRecovery: Bool { records.contains(where: \.unfinished) }
    var filteredRecords: [Record] {
        let query = historySearch.trimmingCharacters(in: .whitespacesAndNewlines)
        return records.filter { record in
            guard historyFilter == "all" || record.status == historyFilter ||
                    (historyFilter == "unfinished" && record.unfinished) else { return false }
            return query.isEmpty || [record.title, record.id, record.date, record.label].contains {
                $0.localizedCaseInsensitiveContains(query)
            } || record.files.contains { $0.path.localizedCaseInsensitiveContains(query) }
        }
    }
    func showRecovery() {
        historyFilter = "unfinished"
        historySearch = ""
        detail = .history
    }
    @Published var progress: TaskProgress?
    private var operationID: UUID?
    @Published var maintenanceReply: Reply?
    @Published var updateReply: Reply?
    @Published var busy: String? = nil
    @Published var feedback: Reply? = nil
    @Published var frameworkState: FrameworkState? = nil
    @Published var setupConflict: Reply? = nil
    @Published var cancelEnabled = false
    @Published var pendingAIConsent: String? = nil
    let cancellation = Cancellation()
    @Published var showRequirements = false
    @Published var showFrameworkPackages = false
    @Published var confirmInstall = false
    private(set) var retryTrustedManifest = false
    @Published var confirmSetup = false
    @Published var showTools = false
    @Published var showError = false
    @Published var confirmClear = false
    @Published var confirmPlay = false
    @Published var confirmReset = false
    @Published var pendingRollback: Record? = nil
    @Published var language = preferredLanguage() {
        didSet { UserDefaults.standard.set(language, forKey: "uiLanguage") }
    }
    @Published var filter = ""
    @Published var packageState = "all"
    @Published var replacementsOnly = false
    @Published var customKit: String? {
        didSet { portReply = nil }
    }
    @Published var aiProvider = "LM Studio"
    @Published var aiModel = ""
    @Published var aiKey = ""
    @Published var aiEndpoint = ""
    @Published var aiModels: [String] = []
    @Published var portOutput: String? = nil {
        didSet { UserDefaults.standard.set(portOutput, forKey: "port-output") }
    }
    @Published var lastPortProject: String? = nil {
        didSet { UserDefaults.standard.set(lastPortProject, forKey: "last-port-project") }
    }
    @Published var portActionReply: Reply?
    static let customProvider = "自定义（OpenAI 兼容）"

    var setupIsReconfigure: Bool {
        guard let state = frameworkState else { return false }
        return state.missing.isEmpty && !state.installed.isEmpty
    }

    var endpointValid: Bool {
        let address = aiEndpoint.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !address.contains(where: { $0.isWhitespace || "\\?#{}".contains($0) }),
              let url = URLComponents(string: address), let host = url.host?.lowercased(), !host.isEmpty,
              url.user == nil, url.password == nil, url.url != nil,
              (1...65535).contains(url.port ?? 443) else { return false }
        let local = ["localhost", "127.0.0.1", "[::1]", "::1"].contains(host)
        return url.scheme?.lowercased() == "https" || (local && url.scheme?.lowercased() == "http")
    }

    var aiConsentMessage: String {
        let destination = switch aiProvider {
        case "LM Studio": "LM Studio · 127.0.0.1:1234"
        case "DeepSeek": "DeepSeek · api.deepseek.com"
        default: URL(string: aiEndpoint.trimmingCharacters(in: .whitespacesAndNewlines))?.host ?? ""
        }
        let material = pendingAIConsent == "generate"
            ? tr("脚本或片段、接口声明、文件布局、SDK 头文件列表、示例和生成的代码",
                 "scripts or excerpts, declarations, file layout, SDK header names, examples and generated code")
            : tr("所选项目源码、脚本或片段及修改草稿", "selected source files, scripts or excerpts and proposed edits")
        return tr("接收方 \(destination) · \(aiModel)\n\n将发送\(material)，以及插件名、游戏版本、审阅意见和编译错误。本次任务可能发起多轮请求。云端费用及数据保留由服务商决定。仅发送你有权分享的内容。",
                  "Destination \(destination) · \(aiModel)\n\nThis task can send \(material), plugin name, game version, review notes and compiler errors over several requests. Provider fees and retention policies may apply. Only send material you have permission to share.")
    }

    var customEndpointReady: Bool {
        aiProvider != Self.customProvider || endpointValid
    }

    func choosePortOutput() {
        let picker = NSOpenPanel()
        picker.canChooseDirectories = true
        picker.canChooseFiles = false
        picker.canCreateDirectories = true
        picker.message = tr("选择移植项目与 Mac 安装包的保存位置。", "Choose where port projects and Mac packages are saved.")
        if picker.runModal() == .OK, let url = picker.url { portOutput = url.path }
    }

    func importPort(_ path: String) async {
        guard busy == nil else { return }
        busy = tr("正在导入移植项目", "Importing port project")
        var input = request("port")
        input.portAction = "import"
        input.zip = path
        let answer = await perform(input)
        portActionReply = answer
        if answer.ok, let project = answer.path, !project.isEmpty {
            lastPortProject = project
        }
        busy = nil
    }

    func exportPort() async {
        guard busy == nil, let project = lastPortProject else { return }
        busy = tr("正在导出移植项目", "Exporting port project")
        var input = request("port")
        input.portAction = "export"
        input.project = project
        input.output = portOutput
        portActionReply = await perform(input)
        busy = nil
    }

    func fetchModels() async {
        guard busy == nil else { return }
        busy = tr("正在获取模型列表", "Fetching models")
        var input = request("ai-models")
        input.provider = aiProvider
        input.apiKey = aiProvider == "DeepSeek" || aiProvider == Self.customProvider ? aiKey : nil
        input.endpoint = aiProvider == Self.customProvider
            ? aiEndpoint.trimmingCharacters(in: .whitespacesAndNewlines) : nil
        let answer = await perform(input)
        if let models = answer.models, !models.isEmpty {
            aiModels = models
            if !models.contains(aiModel) { aiModel = models[0] }
            proposalError = nil
        } else {
            proposalError = answer.message
        }
        busy = nil
    }
    @Published var aiReview = ""
    @Published var aiSource: String? { didSet { clearAI() } }
    @Published var searchReply: Reply?
    func searchSource() async {
        guard busy == nil, let zip = portZip else { return }
        busy = tr("正在查询 GitHub", "Searching GitHub")
        var input = request("ai-search")
        input.zip = zip
        searchReply = await perform(input)
        busy = nil
    }
    @Published var draftReply: Reply?
    @Published var buildReply: Reply?
    @Published var generateReply: Reply?
    @Published var proposalError: String?
    @Published var portZip: String? = nil { didSet { clearAI() } }
    func clearAI() {
        proposalError = nil
        searchReply = nil
        draftReply = nil
        buildReply = nil
        generateReply = nil
    }
    func requestAI(_ action: String) {
        guard busy == nil, customEndpointReady else { return }
        pendingAIConsent = action
    }

    func grantAIConsent() {
        guard let action = pendingAIConsent, busy == nil, customEndpointReady else { return }
        pendingAIConsent = nil
        dispatchAI(action)
    }

    private func dispatchAI(_ action: String) {
        switch action {
        case "draft": Task { await runAI(build: false) }
        case "generate": Task { await runGenerate() }
        default: break
        }
    }

    func saveEndpoint() {
        aiKey = ""
        aiModels = []
        aiModel = ""
        aiReview = ""
        pendingAIConsent = nil
        clearAI()
        let store = UserDefaults.standard
        // Custom URLs can contain credentials embedded in nonstandard paths.
        if endpointValid, URL(string: aiEndpoint)?.path == "/v1/chat/completions" {
            store.set(aiEndpoint, forKey: "ai-endpoint")
        } else {
            store.removeObject(forKey: "ai-endpoint")
        }
    }

    func runGenerate() async {
        guard busy == nil, let zip = portZip else { return }
        busy = tr("正在生成移植并编译（可能需要几分钟）", "Generating the port and compiling (may take minutes)")
        var input = request("ai-generate")
        input.zip = zip
        input.provider = aiProvider
        input.aiModel = aiModel
        input.apiKey = aiProvider == "DeepSeek" ? aiKey : (aiProvider == Self.customProvider ? aiKey : nil)
        input.endpoint = aiProvider == Self.customProvider
            ? aiEndpoint.trimmingCharacters(in: .whitespacesAndNewlines) : nil
        input.reviewNote = aiReview
        input.output = portOutput
        let answer = await perform(input)
        generateReply = answer
        if answer.ok {
            lastPortProject = answer.portProject
            proposalError = nil
        } else {
            proposalError = answer.message
        }
        busy = nil
    }
    func runAI(build: Bool) async {
        guard busy == nil, let zip = portZip, let folder = aiSource else { return }
        var input = request(build ? "ai-build" : "ai-propose")
        input.zip = zip
        input.sourceFolder = folder
        input.aiDraft = draftReply?.aiDraft
        if build {
            busy = tr("正在编译并检查插件", "Compiling and checking plugin")
            buildReply = await perform(input)
        } else {
            busy = tr("正在生成源码修改草稿", "Preparing source changes")
            input.reviewNote = aiReview
            input.provider = aiProvider
            input.aiModel = aiModel
            input.apiKey = aiProvider == "DeepSeek" ? aiKey : (aiProvider == Self.customProvider ? aiKey : nil)
            input.endpoint = aiProvider == Self.customProvider
            ? aiEndpoint.trimmingCharacters(in: .whitespacesAndNewlines) : nil
            input.diagnostics = buildReply?.diagnostics
            let answer = await perform(input)
            if answer.ok {
                draftReply = answer
                buildReply = nil
                proposalError = nil
            } else {
                proposalError = answer.message
            }
        }
        busy = nil
    }
    @Published var portReply: Reply? = nil
    private var started = false

    init() {
        let store = UserDefaults.standard
        let savedProfile = Profile(rawValue: store.string(forKey: "profile") ?? "") ?? .crossover
        profile = savedProfile
        game = store.string(forKey: "game-\(savedProfile.rawValue)")
        source = store.string(forKey: "source")
            ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Documents/CyberpunkMods").path
        portOutput = store.string(forKey: "port-output")
        aiEndpoint = store.string(forKey: "ai-endpoint") ?? ""
        lastPortProject = store.string(forKey: "last-port-project")
        store.removeObject(forKey: "ai-consent")
        if !endpointValid || URL(string: aiEndpoint)?.path != "/v1/chat/completions" {
            aiEndpoint = ""
            store.removeObject(forKey: "ai-endpoint")
        }
    }

    var activeChanges: [Change] { preview?.changes ?? [] }

    func perform(_ request: Request, cancellable: Bool = true) async -> Reply {
        cancellation.reset()
        cancelEnabled = cancellable
        let id = UUID()
        operationID = id
        progress = nil
        let reply = await Backend.call(request, cancellation: cancellation) { [weak self] event in
            Task { @MainActor [weak self] in
                guard let self, self.operationID == id else { return }
                self.progress = event
                if event.phase == "commit" || event.phase == "restore" { self.cancelEnabled = false }
            }
        }
        operationID = nil
        if !NSApp.isActive && UserDefaults.standard.bool(forKey: "notify-in-dock")
            && ["install", "setup-native", "rollback", "reset", "port", "ai-generate", "ai-build"].contains(request.command) {
            NSApp.requestUserAttention(.informationalRequest)
        }
        progress = nil
        cancelEnabled = false
        if !reply.ok && ["install", "rollback", "reset", "setup-native"].contains(request.command) {
            let refresh = self.request("history")
            let history = await Backend.call(refresh)
            records = history.history ?? records
            if needsRecovery { showRecovery() }
        }
        return reply
    }

    func refreshStorage(clear: Bool = false) async {
        guard busy == nil else { return }
        busy = tr("正在核对缓存和备份", "Checking downloads and backups")
        maintenanceReply = await perform(request(clear ? "clear-cache" : "storage"), cancellable: !clear)
        busy = nil
    }

    func checkAppUpdate(includeBeta: Bool) async {
        guard busy == nil else { return }
        busy = tr("正在检查应用更新", "Checking for app updates")
        var input = request("app-update")
        input.includeBeta = includeBeta
        input.currentVersion = Bundle.main.object(forInfoDictionaryKey: "NightCityReleaseVersion") as? String
        updateReply = await perform(input)
        busy = nil
    }

    func cancelCurrent() {
        cancelEnabled = false
        cancellation.cancel()
    }

    func request(_ command: String) -> Request {
        let kitCommands = ["port", "ai-generate", "ai-propose", "ai-build"]
        return Request(command: command, profile: profile.rawValue, source: source, game: game,
                       portKit: kitCommands.contains(command) ? customKit : nil)
    }

    func start() async {
        guard !started else { return }
        started = true
        await checkGame()
    }

    func refreshForLanguage() async {
        clearReplies()
        await checkGame(preserveUI: true)
    }

    func clearReplies() {
        draftReply = nil
        buildReply = nil
        generateReply = nil
        searchReply = nil
        portReply = nil
        portActionReply = nil
        proposalError = nil
    }

    func resetPreview() {
        replacementsOnly = false
        preview = nil
        feedback = nil
    }

    func setProfile(_ value: Profile) async {
        guard profile != value else { return }
        clearAI()
        profile = value
        game = UserDefaults.standard.string(forKey: "game-\(value.rawValue)")
        required.removeAll()
        await checkGame()
    }

    func setGame(_ value: String?) async {
        clearAI()
        game = value
        await checkGame()
    }

    func checkGame(preserveUI: Bool = false) async {
        guard busy == nil else { return }
        if !preserveUI {
            resetPreview()
            detail = .doctor
        }
        busy = tr("正在检查游戏", "Checking game files")
        let answer = await perform(request("doctor"))
        doctor = answer
        records = answer.history ?? []
        if needsRecovery { showRecovery() }
        frameworkState = answer.frameworks ?? frameworkState
        busy = nil
        await scan(switchToPreview: false, keepFeedback: true)
    }

    func refreshStatus() async {
        guard busy == nil else { return }
        busy = tr("正在刷新更新状态", "Checking update status")
        let answer = await perform(request("status"))
        frameworkState = answer.frameworks ?? frameworkState
        feedback = answer
        if let lines = answer.status { doctor?.status = lines }
        if let report = answer.report { doctor?.report = report }
        records = answer.history ?? records
        busy = nil
    }

    func setupNative(takeover: Bool = false, trustManifest: Bool = false) async {
        guard busy == nil, !needsRecovery else { return }
        resetPreview()
        busy = tr("正在配置 Mac 前置（首次会下载前置包，网络慢时可稍后重试或离线放置前置 ZIP）",
                  "Installing Mac frameworks (first time downloads the packages; slow networks can retry later or use offline ZIPs)")
        var input = request("setup-native")
        retryTrustedManifest = trustManifest
        input.trustManifest = trustManifest
        if takeover { input.takeover = true }
        let answer = await perform(input)
        busy = nil
        if answer.ok { await checkGame() }
        if answer.conflict == true { setupConflict = answer }
        feedback = answer
    }

    func resetAll() async {
        guard busy == nil, !needsRecovery else { return }
        busy = tr("正在回退全部安装", "Rolling back all installations")
        let answer = await perform(request("reset"), cancellable: false)
        resetPreview()
        feedback = answer
        records = answer.history ?? records
        frameworkState = answer.frameworks ?? frameworkState
        busy = nil
        if answer.ok {
            await checkGame()
            if feedback == nil { feedback = answer }
        }
    }

    func analyzePort() async {
        guard busy == nil, let zip = portZip else { return }
        portReply = nil
        portActionReply = nil
        busy = tr("正在分析接口差异", "Comparing native interfaces")
        var input = request("port")
        input.portAction = "analyze"
        input.zip = zip
        portReply = await perform(input)
        busy = nil
    }

    func classifyPort() async {
        guard busy == nil, let zip = portZip else { return }
        portReply = nil
        portActionReply = nil
        busy = tr("正在识别 Mod 类型", "Classifying mod")
        var input = request("port")
        input.portAction = "classify"
        input.zip = zip
        portReply = await perform(input)
        busy = nil
    }

    func registerPort(_ macZip: String) async {
        guard busy == nil, let zip = portZip else { return }
        busy = tr("正在核对配套发行包", "Checking the paired release")
        var input = request("port")
        input.portAction = "register"
        input.zip = zip
        input.macZip = macZip
        portReply = await perform(input)
        busy = nil
    }

    func packagePort(exportPartial: Bool = false) async {
        guard busy == nil, let zip = portZip else { return }
        busy = tr("正在生成 Mac 版安装包（首次含编译，可能需要几分钟）", "Building Mac package. Compilation can take a few minutes.")
        var input = request("port")
        input.portAction = "package"
        input.exportPartial = exportPartial
        input.zip = zip
        input.output = portOutput
        portReply = await perform(input)
        busy = nil
        if portReply?.ok == true {
            await scan(switchToPreview: false, keepFeedback: true)
        }
    }

    func scan(switchToPreview: Bool = true, keepFeedback: Bool = false) async {
        guard busy == nil else { return }
        if switchToPreview {
            resetPreview()
            detail = .preview
        }
        busy = tr("正在扫描 ZIP", "Scanning ZIP archives")
        var input = request("scan")
        input.files = imported
        let answer = await perform(input)
        packages = answer.packages ?? []
        selected.formIntersection(packages.filter { $0.errors.isEmpty }.map(\.path))
        if !keepFeedback || !answer.ok { feedback = answer }
        busy = nil
    }

    func prepare() async {
        guard busy == nil, !selected.isEmpty else { return }
        resetPreview()
        detail = .preview
        busy = tr("正在核对依赖和已安装文件", "Checking dependencies and installed files")
        var input = request("plan")
        input.files = packages.filter { selected.contains($0.path) }.map(\.path)
        input.required = required.sorted()
        preview = await perform(input)
        busy = nil
    }

    func install(replace: Bool) async {
        guard busy == nil, !needsRecovery, !activeChanges.isEmpty else { return }
        busy = tr("正在安装及备份", "Installing files and saving backups")
        var input = request("install")
        input.files = packages.filter { selected.contains($0.path) }.map(\.path)
        input.required = required.sorted()
        input.replace = replace
        input.expected = activeChanges
        let answer = await perform(input, cancellable: false)
        preview = nil
        if answer.ok {
            historySearch = ""
            historyFilter = "all"
            records = answer.history ?? records
            frameworkState = answer.frameworks ?? frameworkState
            detail = .history
        }
        feedback = answer
        busy = nil
        if answer.ok { await scan(switchToPreview: false, keepFeedback: true) }
    }

    func rollback(_ record: Record) async {
        guard busy == nil, !needsRecovery || record.unfinished else { return }
        busy = tr("正在回退所选安装", "Rolling back installation")
        var input = request("rollback")
        input.transaction = record.id
        let answer = await perform(input, cancellable: false)
        resetPreview()
        feedback = answer
        records = answer.history ?? records
        frameworkState = answer.frameworks ?? frameworkState
        busy = nil
        if answer.ok {
            if !needsRecovery && historyFilter == "unfinished" { historyFilter = "all" }
            await checkGame(preserveUI: true)
        }
    }

    func play() async {
        guard busy == nil, !needsRecovery, doctor?.ok == true else { return }
        busy = tr("正在启动或运行游戏", "Launching game")
        feedback = await perform(request("play"), cancellable: false)
        busy = nil
    }
}

struct InstallerView: View {
    @StateObject private var model = Model()
    @AppStorage("hide-local-paths") private var hidePaths = false
    @AppStorage("include-beta") private var includeBeta = false
    @AppStorage("notify-in-dock") private var dockAlert = false

    private func redact(_ text: String) -> String {
        var result = text
        let roots: [String?] = [model.game, model.doctor?.path, model.source, model.portOutput,
                     model.aiSource, model.customKit, FileManager.default.homeDirectoryForCurrentUser.path]
        for root in roots.compactMap({ $0 }).filter({ $0.count > 1 }).sorted(by: { $0.count > $1.count }) {
            result = result.replacingOccurrences(of: root, with: "…")
        }
        if !model.aiKey.isEmpty { result = result.replacingOccurrences(of: model.aiKey, with: "[redacted]") }
        return result.replacingOccurrences(of: #"/Users/[^/\s]+"#, with: "~", options: .regularExpression)
            .replacingOccurrences(of: #"(?i)(bearer\s+|sk-)[a-z0-9._\-]+"#, with: "[redacted]", options: .regularExpression)
    }

    private func display(_ text: String) -> String { hidePaths ? redact(text) : text }

    // Export only known fields. Do not include free-form logs, source, file names or credentials.
    private var diagnosticSummary: String {
        let os = ProcessInfo.processInfo.operatingSystemVersion
        let states = ["installed", "updatable", "available", "invalid", "unknown"]
        let counts = states.map { state in "\(state)=\(model.packages.filter { $0.state == state }.count)" }
        let verdict = model.doctor?.report?.verdict ?? "unknown"
        let status = ["ok", "mismatch", "missing"].contains(verdict) ? verdict : "unknown"
        return [appName + " · " + appVersionLabel, "macOS \(os.majorVersion).\(os.minorVersion).\(os.patchVersion)",
                "Profile = \(model.profile.rawValue)", "Compatibility = \(status)", counts.joined(separator: "  "),
                "Transactions = \(model.records.count)", "Interrupted = \(model.records.filter(\.unfinished).count)"]
            .joined(separator: "\n")
    }

    private func saveDiagnostics() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "NightCity-diagnostics.txt"
        panel.allowedContentTypes = [.plainText]
        guard panel.runModal() == .OK, let url = panel.url else { return }
        do {
            try diagnosticSummary.write(to: url, atomically: true, encoding: .utf8)
        } catch { NSAlert(error: error).runModal() }
    }

    private var toolsPanel: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Text(tr("管理器设置", "Manager settings")).font(.title2.bold())
                Spacer()
                Button(tr("完成", "Done")) { model.showTools = false }.keyboardShortcut(.defaultAction)
            }
            GroupBox {
                VStack(alignment: .leading, spacing: 9) {
                    Toggle(tr("隐藏常用本机路径（截图时使用）", "Hide common local paths for screenshots"), isOn: $hidePaths)
                    Toggle(tr("后台任务结束时在程序坞提醒", "Request Dock attention when background tasks finish"), isOn: $dockAlert)
                    Text(tr("文件名、模组名和输入框仍可见。分享前请检查截图。", "File names, mod names and input fields remain visible. Check screenshots before sharing."))
                        .font(.caption).foregroundStyle(.secondary)
                }.padding(7).frame(maxWidth: .infinity, alignment: .leading)
            }
            VStack(alignment: .leading, spacing: 8) {
                Label(tr("存储空间", "Storage"), systemImage: "internaldrive").font(.headline)
                if let usage = model.maintenanceReply?.storage {
                    let cache = ByteCountFormatter.string(fromByteCount: usage.cache, countStyle: .file)
                    let backup = usage.backups.map { ByteCountFormatter.string(fromByteCount: $0, countStyle: .file) } ?? "—"
                    Text(tr("已验证的下载缓存  \(cache)     当前目录备份  \(backup)",
                            "Verified downloads  \(cache)     Backups in this game folder  \(backup)"))
                    Button(tr("清理下载缓存…", "Clear downloads…")) { model.confirmClear = true }
                        .disabled(usage.cache == 0 || model.busy != nil)
                }
                if let reply = model.maintenanceReply { Text(display(reply.message)).font(.caption).foregroundStyle(.secondary) }
                if let busy = model.busy { HStack { ProgressView().controlSize(.small); Text(busy).font(.caption) } }
            }
            Divider()
            HStack {
                Picker(tr("更新通道", "Update channel"), selection: $includeBeta) {
                    Text(tr("稳定版", "Stable")).tag(false)
                    Text(tr("包含测试版", "Include prereleases")).tag(true)
                }.fixedSize().onChange(of: includeBeta) { _, _ in model.updateReply = nil }
                Spacer()
                Button(tr("检查应用更新", "Check for app updates")) {
                    Task { await model.checkAppUpdate(includeBeta: includeBeta) }
                }
            }.disabled(model.busy != nil)
            if let reply = model.updateReply {
                HStack {
                    Text(display(reply.message)).font(.subheadline)
                    if let tag = reply.releaseTag, let url = URL(string: "https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/" + tag) {
                        Link(tr("查看发布说明", "View release"), destination: url)
                    }
                }
            }
            Divider()
            Text(tr("诊断摘要", "Diagnostic summary")).font(.headline)
            Text(verbatim: diagnosticSummary).font(.system(.caption, design: .monospaced)).textSelection(.enabled)
            HStack {
                Button(tr("保存以上摘要…", "Save summary…")) { saveDiagnostics() }
                Spacer()
                Link(tr("前往 GitHub 反馈", "Report an issue on GitHub"),
                     destination: URL(string: "https://github.com/chenxi101217/NightCity-Mod-Manager/issues/new/choose")!)
            }
        }
        .padding(24).frame(width: 570)
        .task { await model.refreshStorage() }
        .alert(tr("清理已验证的下载缓存？", "Clear verified downloads?"), isPresented: $model.confirmClear) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("清理", "Clear"), role: .destructive) { Task { await model.refreshStorage(clear: true) } }
        } message: {
            Text(tr("仅移除与内置校验值匹配的前置下载包。保留备份、安装记录和来源文件。以后可能需要重新下载。",
                    "Only downloaded framework ZIPs matching the built-in checksums will be removed. Backups, history and source files stay in place. Future setup may need to download these files again."))
        }
    }

    private var errorPanel: some View {
        let text = ([model.feedback?.message ?? ""] + (model.feedback?.details ?? [])).joined(separator: "\n")
        return VStack(alignment: .leading, spacing: 16) {
            Label(tr("操作详情", "Operation details"), systemImage: "exclamationmark.triangle").font(.title2.bold())
            ScrollView {
                Text(verbatim: display(text)).frame(maxWidth: .infinity, alignment: .leading).textSelection(.enabled)
            }.frame(minHeight: 100, maxHeight: 320)
            HStack {
                Button(tr("复制并隐藏常用路径", "Copy with common paths hidden")) {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(redact(text), forType: .string)
                }
                Spacer()
                Button(tr("关闭", "Close")) { model.showError = false }.keyboardShortcut(.defaultAction)
            }
        }.padding(24).frame(width: 560)
    }

    var body: some View {
        VStack(spacing: 0) {
            header
            if model.needsRecovery {
                HStack {
                    Label(tr("上次操作中断。请先核对安装记录并回退，避免覆盖文件。",
                             "An operation was interrupted. Review and roll it back before continuing."),
                          systemImage: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    Spacer()
                    Button(tr("查看未完成记录", "Review interrupted work")) { model.showRecovery() }
                }
                .font(.subheadline).padding(.horizontal, 22).padding(.vertical, 9)
                .background(Color.orange.opacity(0.09))
            }
            Rectangle().fill(divider).frame(height: 1)
            HStack(spacing: 0) {
                settings.frame(width: 286)
                Rectangle().fill(divider).frame(width: 1)
                workspace.frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            Rectangle().fill(divider).frame(height: 1)
            footer
        }
        .frame(minWidth: 940, minHeight: 660)
        .background(windowBackground)
        .preferredColorScheme(.dark)
        .tint(accent)
        .environment(\.locale, Locale(identifier: model.language == "zh" ? "zh-Hans" : "en"))
        .task { await model.start() }
        .sheet(isPresented: $model.showTools) { toolsPanel }
        .sheet(isPresented: $model.showError) { errorPanel }
        .alert(tr("安装所选 Mod？", "Install the selected mods?"), isPresented: $model.confirmInstall) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("确认安装", "Install")) {
                let replace = model.activeChanges.contains(where: \.replace)
                Task { await model.install(replace: replace) }
            }
        } message: {
            let count = model.activeChanges.filter(\.replace).count
            Text(count == 0
                 ? tr("将写入 \(model.activeChanges.count) 个文件。请先关闭游戏和 Vortex。", "This will write \(model.activeChanges.count) files. Quit the game and Vortex first.")
                 : tr("将写入 \(model.activeChanges.count) 个文件，其中 \(count) 个已有文件会先备份再替换。请先关闭游戏和 Vortex。", "This will write \(model.activeChanges.count) files, including \(count) existing files that will be backed up before replacement. Quit the game and Vortex first."))
        }
        .alert(model.setupIsReconfigure
               ? tr("重新配置 Mac 前置？", "Reconfigure Mac frameworks?")
               : tr("首次配置 Mac 前置？", "Set up Mac frameworks?"),
               isPresented: $model.confirmSetup) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            if FileManager.default.fileExists(atPath: URL(fileURLWithPath: model.source)
                .appendingPathComponent("native-setup/manifest.json").path) {
                Button(tr("信任本地清单并运行其安装脚本", "Trust local manifest and run its installer")) {
                    Task { await model.setupNative(trustManifest: true) }
                }
            }
            Button(model.setupIsReconfigure
                   ? tr("重新配置", "Reconfigure")
                   : tr("配置前置", "Set up frameworks")) { Task { await model.setupNative() } }
        } message: {
            Text(tr("请先退出游戏。管理器会从 GitHub 获取并校验 redscript 和 RED4ext（含 ArchiveXL、TweakXL、Codeware），备份并重新签名游戏程序。已存在的前置会先备份再替换，完成后可在安装记录中回退到旧前置。",
                    "Quit the game first. The manager downloads and verifies redscript and RED4ext, including ArchiveXL, TweakXL and Codeware, then backs up and re-signs the game executable. Existing frameworks are backed up before replacement, so History can restore the previous ones."))
        }
        .alert(tr("使用 AI 功能？（实验性）", "Use AI features? (experimental)"),
               isPresented: Binding(get: { model.pendingAIConsent != nil },
                                     set: { if !$0 { model.pendingAIConsent = nil } })) {
            Button(tr("取消", "Cancel"), role: .cancel) { model.pendingAIConsent = nil }
            Button(tr("同意并继续", "Agree and continue")) { model.grantAIConsent() }
        } message: {
            Text(model.aiConsentMessage)
        }
        .alert(tr("接管现有前置？", "Adopt existing frameworks?"),
               isPresented: Binding(get: { model.setupConflict != nil },
                                     set: { if !$0 { model.setupConflict = nil } })) {
            Button(tr("取消", "Cancel"), role: .cancel) { model.setupConflict = nil }
            Button(tr("接管并替换", "Adopt and replace")) {
                model.setupConflict = nil
                Task { await model.setupNative(takeover: true, trustManifest: model.retryTrustedManifest) }
            }
        } message: {
            Text(display(model.setupConflict?.message ?? ""))
        }
        .alert(tr("启动游戏？", "Launch the game?"), isPresented: $model.confirmPlay) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("启动", "Launch")) { Task { await model.play() } }
        } message: {
            Text(tr("请确认已在 \(model.profile == .crossover ? "CrossOver 瓶内的" : "Mac") Steam 登录。", "Sign in to Steam \(model.profile == .crossover ? "inside your CrossOver bottle" : "on your Mac") before launching."))
        }
        .alert(tr("回退这次安装？", "Roll back this installation?"), isPresented: Binding(
            get: { model.pendingRollback != nil },
            set: { if !$0 { model.pendingRollback = nil } }
        ), presenting: model.pendingRollback) { record in
            Button(tr("取消", "Cancel"), role: .cancel) { model.pendingRollback = nil }
            Button(tr("回退", "Roll back"), role: .destructive) {
                model.pendingRollback = nil
                Task { await model.rollback(record) }
            }
        } message: { record in
            Text(tr("涉及 \(record.count) 个文件。请先关闭游戏和 Vortex。", "This affects \(record.count) files. Quit the game and Vortex first."))
        }
        .alert(tr("回退全部安装？", "Roll back all installations?"), isPresented: $model.confirmReset) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("全部回退", "Roll back all"), role: .destructive) {
                Task { await model.resetAll() }
            }
        } message: {
            Text(tr("将从最近一次安装起，逐笔撤销本工具记录的文件变更。", "Recorded installations will be rolled back, newest first.")
                 + tr("通常用于游戏大版本更新后，清理旧 Mod 再安装新版。", " You can then install mod versions that match the updated game."))
        }
    }

    private var header: some View {
        HStack(spacing: 14) {
            ZStack {
                RoundedRectangle(cornerRadius: 11).fill(accent.opacity(0.14))
                Image(nsImage: NSApplication.shared.applicationIconImage).resizable().scaledToFit()
            }
            .frame(width: 44, height: 44)
            .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(appName).font(.system(size: 21, weight: .semibold))
                Text(appVersionLabel).font(.subheadline).foregroundStyle(.secondary)
            }
            Spacer()
            Button { model.maintenanceReply = nil; model.showTools = true } label: {
                Label(tr("管理器设置", "Manager settings"), systemImage: "gearshape").labelStyle(.iconOnly)
            }
            .disabled(model.busy != nil).keyboardShortcut(",").help(tr("管理器设置", "Manager settings"))
            Picker("Language / 语言", selection: Binding(get: { model.language }, set: { language in
                model.language = language
                Task { await model.refreshForLanguage() }
            })) {
                Text("English").tag("en")
                Text("简体中文").tag("zh")
            }
            .labelsHidden().fixedSize().disabled(model.busy != nil)
            .accessibilityLabel(tr("界面语言", "Interface language"))
            Label(display(headerStatus), systemImage: headerIcon)
                .font(.subheadline).foregroundStyle(headerColor)
            if model.busy != nil && model.cancelEnabled {
                Button(tr("取消", "Cancel")) { model.cancelCurrent() }
                    .buttonStyle(.link)
                    .help(tr("中止当前操作（已完成的部分会保留或可回退）。",
                             "Stop the current operation (finished parts are kept or can be rolled back)."))
            }
            Button(tr("检查游戏", "Check game")) { Task { await model.checkGame() } }
                .disabled(model.busy != nil)
        }
        .padding(.horizontal, 24).padding(.vertical, 16)
        .background(LinearGradient(colors: [Color(red: 0.09, green: 0.18, blue: 0.20), sidebar], startPoint: .leading, endPoint: .trailing))
    }

    private var headerStatus: String {
        if let report = model.doctor?.report {
            let version = report.gameVersion ?? tr("未知", "Unknown")
            return tr("游戏 \(version) · \(report.verdictLabel)", "Game \(version) · \(report.verdictLabel)")
        }
        return model.doctor?.ok == true ? tr("游戏可用", "Game ready") : tr("游戏待检查", "Awaiting check")
    }

    private var headerIcon: String {
        if let report = model.doctor?.report {
            return report.verdict == "ok" ? "checkmark.circle.fill" : "exclamationmark.triangle.fill"
        }
        return model.doctor?.ok == true ? "checkmark.circle.fill" : "info.circle"
    }

    private var headerColor: Color {
        if let report = model.doctor?.report {
            return report.verdictColor
        }
        return model.doctor?.ok == true ? accent : Color.secondary
    }

    private var settings: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 23) {
                VStack(alignment: .leading, spacing: 10) {
                    Text(tr("游戏版本", "Game edition")).font(.headline)
                    Picker(tr("游戏版本", "Game edition"), selection: Binding(
                        get: { model.profile }, set: { value in Task { await model.setProfile(value) } }
                    )) {
                        ForEach(Profile.allCases) { Text($0.title).tag($0) }
                    }
                    .labelsHidden()
                    .accessibilityLabel(tr("游戏版本", "Game edition"))
                    .frame(maxWidth: .infinity)
                    pathLine(model.game ?? model.doctor?.path ?? tr("自动查找游戏目录", "Detect game directory automatically"))
                    HStack {
                        Button(tr("选择游戏目录…", "Choose game folder…")) { selectFolder(forGame: true) }
                        if model.game != nil {
                            Button(tr("自动查找", "Auto-detect")) { Task { await model.setGame(nil) } }
                                .buttonStyle(.link)
                        }
                    }
                    if model.profile == .native {
                        Button(model.setupIsReconfigure
                               ? tr("重新配置 Mac 前置（游戏更新后用）", "Reconfigure Mac frameworks (after a game update)")
                               : tr("首次配置 Mac 前置", "Set up Mac frameworks")) {
                            model.confirmSetup = true
                        }
                        .disabled(model.needsRecovery || model.busy != nil)
                        Link(tr("前置安装说明", "Framework installation guide"),
                             destination: URL(string: "https://github.com/codeman101/RED4ext-macos/blob/main/docs/INSTALL_MACOS.md")!)
                    }
                }
                Rectangle().fill(divider).frame(height: 1)
                VStack(alignment: .leading, spacing: 10) {
                    Text(tr("Mod 来源", "Mod source")).font(.headline)
                    pathLine(model.source.replacingOccurrences(
                        of: FileManager.default.homeDirectoryForCurrentUser.path, with: "~",
                        options: [.anchored]))
                    Button(tr("选择来源文件夹…", "Choose source folder…")) { selectFolder(forGame: false) }
                    Text(tr("来源文件夹可包含「mods」和「前置mods」。也可以单独添加 ZIP。", "Place mod ZIPs in mods/ and framework ZIPs in frameworks/. You can also add individual archives."))
                        .font(.subheadline).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Rectangle().fill(divider).frame(height: 1)
                VStack(alignment: .leading, spacing: 10) {
                    Text(tr("所选 Mod 的依赖", "Dependencies")).font(.headline)
                    if selectedNeeds.isEmpty {
                        Text(model.selected.isEmpty
                             ? tr("尚未选择 Mod。选中后这里会显示识别到的依赖。", "Select a mod to see its dependencies.")
                             : tr("所选 Mod 没有识别到额外依赖。", "No additional dependencies detected."))
                            .font(.subheadline).foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    } else {
                        Text(selectedNeeds.map(frameworkName).joined(separator: listSeparator()))
                            .font(.subheadline.weight(.semibold))
                            .fixedSize(horizontal: false, vertical: true)
                        Text(tr("这些前置会由对应的前置包自动满足并按顺序安装；", "Required frameworks are installed in dependency order.")
                             + tr("原生模式下则检查游戏目录内的 Mac 前置是否到位。", " Native mode checks the frameworks in your Mac game directory."))
                            .font(.caption).foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Button(model.required.isEmpty ? tr("按作者说明补充…", "Add requirements…") : tr("已补充 \(model.required.count) 项…", "Requirements (\(model.required.count))…")) {
                        model.showRequirements.toggle()
                    }
                    .popover(isPresented: $model.showRequirements, arrowEdge: .trailing) {
                        VStack(alignment: .leading, spacing: 10) {
                            Text(tr("手动补充前置", "Additional requirements")).font(.headline)
                            Text(tr("仅当 Mod 作者要求了包内识别不到的依赖时才需要。", "Add a requirement if the mod author lists one that could not be detected."))
                                .font(.caption).foregroundStyle(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                            ForEach(frameworks, id: \.0) { framework in
                                Toggle(framework.1, isOn: Binding(
                                    get: { model.required.contains(framework.0) },
                                    set: { chosen in
                                        if chosen { model.required.insert(framework.0) }
                                        else { model.required.remove(framework.0) }
                                        model.resetPreview()
                                    }))
                            }
                            Button(tr("完成", "Done")) { model.showRequirements = false }
                                .frame(maxWidth: .infinity, alignment: .trailing)
                        }
                        .padding(16).frame(width: 250)
                    }
                    Text(tr("手动补充与右上角前置包勾选作用不同：前者按名称检查/安装前置，", "Add a framework here to check it by name.")
                         + tr("后者直接把该前置包作为安装对象。", " Select its ZIP in the library to explicitly include the package."))
                        .font(.caption).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(20)
        }
        .background(sidebar)
        .disabled(model.busy != nil)
    }

    private func pathLine(_ value: String) -> some View {
        Label {
            Text(display(value)).font(.system(size: 12, design: .monospaced))
                .lineLimit(2).truncationMode(.middle).textSelection(.enabled)
        } icon: {
            Image(systemName: "folder").foregroundStyle(accent)
        }
        .foregroundStyle(.secondary)
        .help(display(value))
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var workspace: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text(tr("选择 Mod", "Mod library")).font(.title2.weight(.semibold))
                    Text(tr("\(modPackages.count) 个 Mod · \(frameworkPackages.count) 个前置包 · 已选 \(model.selected.count) 项", "\(modPackages.count) mods · \(frameworkPackages.count) frameworks · \(model.selected.count) selected"))
                        .font(.subheadline).foregroundStyle(.secondary)
                }
                Spacer()
                libraryActions
                Button(tr("扫描来源", "Rescan")) { Task { await model.scan() } }.keyboardShortcut("r")
                Button { selectZIPs() } label: { Label(tr("添加 ZIP…", "Add ZIPs…"), systemImage: "plus") }
                    .keyboardShortcut("o")
            }
            .disabled(model.busy != nil)
            HStack {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField(tr("按名称筛选…", "Filter by name…"), text: $model.filter)
                    .textFieldStyle(.roundedBorder)
                    .frame(maxWidth: .infinity)
                    .help(tr("按名称筛选下方列表。", "Filter the package list by name."))
                Picker(tr("安装状态", "Install status"), selection: $model.packageState) {
                    Text(tr("全部状态", "All states")).tag("all")
                    ForEach(["updatable", "available", "installed", "invalid"], id: \.self) { state in
                        Text(stateBadge(state).label).tag(state)
                    }
                }.labelsHidden().fixedSize()
            }
            .disabled(model.busy != nil)
            queue
                .dropDestination(for: URL.self) { urls, _ in
                    let archives = urls.filter { $0.isFileURL && $0.pathExtension.lowercased() == "zip" }
                    guard model.busy == nil, !archives.isEmpty else { return false }
                    importZIPs(archives)
                    return true
                }
            Picker(tr("结果视图", "Workspace"), selection: $model.detail) {
                ForEach(Detail.allCases) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented).labelsHidden()
            .accessibilityLabel(tr("结果视图", "Workspace"))
            resultPanel
        }
        .padding(.horizontal, 22).padding(.vertical, 18)
    }

    private var libraryActions: some View {
        let visible = modPackages.filter { $0.errors.isEmpty }
        return Menu {
            Button(tr("勾选筛选结果中的可用 Mod", "Select all matching mods")) {
                model.selected.formUnion(visible.map(\.path))
                model.resetPreview()
            }.disabled(visible.isEmpty)
            Button(tr("仅勾选文件有差异的 Mod", "Select only differing mods")) {
                model.selected = Set(visible.filter { $0.state == "updatable" }.map(\.path))
                model.resetPreview()
            }.disabled(!visible.contains { $0.state == "updatable" })
            Button(tr("清空选择", "Clear selection")) {
                model.selected.removeAll()
                model.resetPreview()
            }.disabled(model.selected.isEmpty)
            Divider()
            Toggle(tr("按名称排序", "Sort by name"), isOn: $sortByName)
        } label: {
            Label(tr("管理", "Manage"), systemImage: "checklist")
        }.fixedSize()
    }

    @AppStorage("library-sort-name") private var sortByName = false
    private func ordered(_ packages: [Package]) -> [Package] {
        sortByName ? packages.sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending } : packages
    }

    private var modPackages: [Package] {
        ordered(model.packages.filter { !$0.isFramework && matches($0) })
    }

    private var frameworkPackages: [Package] {
        ordered(model.packages.filter { $0.isFramework && matches($0) })
    }

    private var selectedNeeds: [String] {
        let packs = model.packages.filter { model.selected.contains($0.path) }
        return Array(Set(packs.flatMap(\.needs))).sorted()
    }

    private func matches(_ package: Package) -> Bool {
        let nameMatches = model.filter.isEmpty || package.title.localizedCaseInsensitiveContains(model.filter)
        return nameMatches && (model.packageState == "all" || package.state == model.packageState)
    }

    private func frameworkName(_ key: String) -> String {
        frameworks.first { $0.0 == key }?.1 ?? key
    }

    private func stateBadge(_ state: String?) -> (label: String, color: Color, icon: String) {
        switch state {
        case "installed": return (tr("已安装", "Installed"), accent, "checkmark.circle.fill")
        case "updatable": return (tr("文件有差异", "Files differ"), Color.orange, "arrow.trianglehead.2.clockwise.rotate.90")
        case "available": return (tr("可安装", "Available"), Color.secondary, "plus.circle")
        case "invalid": return (tr("不可用", "Unavailable"), Color.red, "xmark.circle.fill")
        default: return ("", Color.secondary, "")
        }
    }

    private var queue: some View {
        Group {
            if model.packages.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Label(tr("等待选择 Mod", "Your library is empty"), systemImage: "shippingbox")
                        .font(.headline)
                    Text(tr("将 ZIP 拖到这里，或扫描来源文件夹。", "Drop ZIPs here, scan a source folder, or choose Add ZIPs."))
                        .font(.subheadline).foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
                .padding(16)
            } else if modPackages.isEmpty && frameworkPackages.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Label(tr("没有符合筛选条件的安装包", "No packages match these filters"), systemImage: "line.3.horizontal.decrease.circle")
                        .font(.headline)
                    Button(tr("清除筛选", "Clear filters")) { model.filter = ""; model.packageState = "all" }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
                .padding(16)
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 0) {
                        ForEach(modPackages) { package in
                            packageRow(package)
                            Rectangle().fill(divider).frame(height: 1).padding(.horizontal, 12)
                        }
                        if !frameworkPackages.isEmpty {
                            DisclosureGroup(isExpanded: $model.showFrameworkPackages) {
                                ForEach(frameworkPackages) { package in packageRow(package) }
                            } label: {
                                Text(tr("前置包（\(frameworkPackages.count)）· 依赖满足时自动安装，勾选可强制安装", "Frameworks (\(frameworkPackages.count)) · Select to install explicitly"))
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                            }
                            .padding(.horizontal, 13).padding(.vertical, 9)
                        }
                    }
                }
            }
        }
        .frame(minHeight: 150, idealHeight: 172, maxHeight: 220)
        .background(panel, in: RoundedRectangle(cornerRadius: 11))
        .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(divider))
        .disabled(model.busy != nil)
    }

    private func packageRow(_ package: Package) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Toggle(isOn: Binding(
                get: { model.selected.contains(package.path) },
                set: { chosen in
                    if chosen { model.selected.insert(package.path) }
                    else { model.selected.remove(package.path) }
                    model.resetPreview()
                }
            )) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(package.title).font(.system(size: 13, weight: .semibold))
                        .lineLimit(1).truncationMode(.middle)
                    Text(display(packageCaption(package))).font(.caption)
                        .foregroundStyle(package.errors.isEmpty ? Color.secondary : Color.orange)
                        .lineLimit(2)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .toggleStyle(.checkbox)
            .disabled(!package.errors.isEmpty)
            .help(display(package.path))
            let badge = stateBadge(package.state)
            if !badge.label.isEmpty {
                Label(badge.label, systemImage: badge.icon)
                    .font(.caption).foregroundStyle(badge.color)
                    .fixedSize()
                    .help(package.state == "installed"
                          ? tr("所选文件已全部就位（预览将显示“已齐全”）。", "Files appear to be installed. Preview verifies their contents.")
                          : package.state == "updatable"
                          ? tr("部分文件已存在但内容不同，安装时需选择“备份并替换”。", "Some files differ or are missing. Preview the changes before installing.")
                          : package.state == "invalid"
                          ? package.errors.joined(separator: errorSeparator())
                          : tr("尚未安装到游戏目录。", "No files found in the game directory."))
            }
        }
        .padding(.horizontal, 13).padding(.vertical, 9)
        .contentShape(Rectangle())
        .contextMenu {
            Button(tr("在 Finder 中显示", "Reveal in Finder")) {
                NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: package.path)])
            }
            Button(tr("查找安装记录", "Find in History")) {
                model.historySearch = URL(fileURLWithPath: package.path).lastPathComponent
                model.historyFilter = "all"
                model.detail = .history
            }
            Button(tr("仅预览此包", "Preview only this package")) {
                model.selected = [package.path]
                Task { await model.prepare() }
            }.disabled(!package.errors.isEmpty)
            if package.group == "imported" {
                Button(tr("从列表移除，保留原件", "Remove from list and keep file")) {
                    model.imported.removeAll { $0 == package.path }
                    model.selected.remove(package.path)
                    model.resetPreview()
                    Task { await model.scan() }
                }
            }
        }
    }

    private func packageCaption(_ package: Package) -> String {
        if !package.errors.isEmpty { return package.errors.joined(separator: errorSeparator()) }
        if !package.needs.isEmpty {
            return tr("识别到的前置 · ", "Requires · ") + package.needs.map { key in
                frameworks.first { $0.0 == key }?.1 ?? key
            }.joined(separator: listSeparator())
        }
        return package.isFramework ? tr("前置 ZIP", "Framework ZIP") : tr("ZIP 安装包", "Mod ZIP")
    }

    private var resultPanel: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                switch model.detail {
                case .doctor: doctorDetails
                case .preview: previewDetails
                case .status: statusDetails
                case .port: portDetails
                case .history: historyDetails
                }
            }
            .padding(15).frame(maxWidth: .infinity, alignment: .leading)
        }
        .frame(minHeight: 173, maxHeight: .infinity)
        .background(panel, in: RoundedRectangle(cornerRadius: 11))
        .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(divider))
    }

    @ViewBuilder private var doctorDetails: some View {
        if let result = model.doctor {
            Button {
                let lines = [result.message] + (result.details ?? []) + (result.status ?? [])
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(redact(lines.joined(separator: "\n")), forType: .string)
                model.feedback = Reply(ok: true, message: tr("检查报告已复制", "Check report copied"))
            } label: {
                Label(tr("复制检查报告", "Copy check report"), systemImage: "doc.on.doc")
            }

            Label(display(result.message), systemImage: result.ok ? "checkmark.circle" : "exclamationmark.circle")
                .font(.headline).foregroundStyle(result.ok ? accent : Color.orange)
                .textSelection(.enabled)
            ForEach(Array((result.details ?? []).enumerated()), id: \.offset) { _, line in
                Text(display(line)).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if model.profile == .native {
                if let state = model.frameworkState, !state.missing.isEmpty {
                    Label(tr("缺少 Mac 前置：\(state.missing.map(frameworkName).joined(separator: listSeparator()))",
                             "Missing Mac frameworks: \(state.missing.map(frameworkName).joined(separator: ", "))"),
                          systemImage: "exclamationmark.triangle")
                        .font(.subheadline).foregroundStyle(Color.orange)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Button(model.setupIsReconfigure
                       ? tr("重新配置 Mac 前置", "Reconfigure Mac frameworks")
                       : tr("配置 Mac 前置", "Set up Mac frameworks")) { model.confirmSetup = true }
                    .buttonStyle(.borderedProminent).tint(accent)
                    .disabled(model.needsRecovery || model.busy != nil)
            }
        } else {
            emptyResult(tr("选择「检查游戏」，核对游戏版本和前置文件。", "Check the game to inspect its version and framework files."), icon: "stethoscope")
        }
    }

    @ViewBuilder private var portDetails: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(model.customKit == nil
                 ? tr("已启用内置移植工具包。选择任意 Mod ZIP 后即可转换：资源包、REDscript、tweak、REDmod 与原生插件会自动识别并处理。", "The bundled port kit is active. Choose any mod ZIP to convert: archives, REDscript, tweaks, REDmod and native plugins are detected and handled automatically.")
                 : tr("当前使用自选工具包。可在高级选项中切回内置工具包。", "A custom kit is active. Switch to the bundled kit in Advanced options."))
                .font(.subheadline).foregroundStyle(.secondary)
            HStack {
                Button(tr("选择 Mod ZIP…", "Choose mod ZIP…")) { selectPortZIP() }
                    .disabled(model.busy != nil)
                if let zip = model.portZip {
                    Text((zip as NSString).lastPathComponent)
                        .font(.caption).foregroundStyle(.secondary)
                        .lineLimit(1).truncationMode(.middle).help(display(zip))
                }
            }
            HStack {
                if model.profile == .native {
                    Button(tr("登记配套 Mac ZIP…", "Register matching Mac ZIP…")) {
                        let picker = NSOpenPanel()
                        picker.allowedContentTypes = [.zip]
                        picker.message = tr("选择可信发布者为同一 Mod 版本和当前游戏构建提供的完整 Mac ZIP。登记后会自动复用。", "Choose a trusted publisher’s complete Mac ZIP for the same mod version and current game build. This pairing will be reused automatically.")
                        if picker.runModal() == .OK, let path = picker.url?.path { Task { await model.registerPort(path) } }
                    }.disabled(model.busy != nil || model.portZip == nil)
                }
                Button(tr("检查 Mod 兼容性", "Check mod compatibility")) { Task { await model.classifyPort() } }
                    .disabled(model.busy != nil || model.portZip == nil)
                Button(tr("分析接口差异", "Compare interfaces")) { Task { await model.analyzePort() } }
                    .disabled(model.busy != nil || model.portZip == nil)
                Button(tr("转换为 Mac 版安装包", "Convert to Mac package")) { Task { await model.packagePort() } }
                    .buttonStyle(.borderedProminent).tint(accent)
                    .disabled(model.busy != nil || model.portZip == nil)
            }
            HStack(spacing: 10) {
                Button(tr("选择输出位置…", "Choose output folder…")) { model.choosePortOutput() }
                    .disabled(model.busy != nil)
                if let output = model.portOutput {
                    Label(display(output), systemImage: "folder")
                        .font(.caption).foregroundStyle(.secondary)
                        .lineLimit(1).truncationMode(.middle).help(display(output))
                    Button(tr("恢复默认", "Use default")) { model.portOutput = nil }
                        .disabled(model.busy != nil)
                } else {
                    Text(tr("移植结果默认保存在来源目录（ai-builds 与 mac-ports）。",
                            "Results default to the source folder (ai-builds and mac-ports)."))
                        .font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button(tr("导入移植项目…", "Import port project…")) {
                    let picker = NSOpenPanel()
                    picker.allowedContentTypes = [.zip]
                    picker.message = tr("选择别人分享的移植项目 ZIP（含 manifest.json 与源码）。导入后无需 AI 即可转换。",
                                        "Choose a shared port project ZIP (manifest.json plus source). Converted mods then work without any AI service.")
                    if picker.runModal() == .OK, let path = picker.url?.path { Task { await model.importPort(path) } }
                }.disabled(model.busy != nil)
                Button(tr("导出最近移植…", "Export latest port…")) { Task { await model.exportPort() } }
                    .disabled(model.busy != nil || model.lastPortProject == nil)
                    .help(model.lastPortProject == nil
                          ? tr("请先生成或导入一个移植项目。", "Generate or import a port project first.")
                          : "")
            }
            if let result = model.portActionReply {
                Label(display(result.message), systemImage: result.ok ? "checkmark.circle" : "exclamationmark.triangle")
                    .font(.subheadline)
                    .foregroundStyle(result.ok ? Color.secondary : Color.orange)
                    .textSelection(.enabled)
            }
            if model.profile == .native { aiDetails }
            if let result = model.portReply?.port {
                if let code = result.code, result.action == "analyze" || result.action == "classify" {
                    if result.action == "classify" {
                        Label(code == 0
                              ? tr("兼容性检查完成，可以直接转换", "Compatibility check passed; ready to convert")
                              : tr("需要额外处理，见报告", "Extra work is needed; see the report"),
                              systemImage: code == 0 ? "checkmark.circle" : "exclamationmark.triangle")
                            .font(.headline).foregroundStyle(code == 0 ? accent : Color.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    } else {
                        Label(code == 0 ? tr("接口检查完成", "Interface check complete")
                              : code == 1 ? tr("请核对新增接口或缺少移植项目的插件", "Review the report for additions or plugins without a port")
                              : tr("接口有不兼容的变化，需要更新插件源码", "Breaking changes detected. Update the plugin source before rebuilding."),
                              systemImage: code == 0 ? "checkmark.circle" : "exclamationmark.triangle")
                            .font(.headline).foregroundStyle(code == 0 ? accent : Color.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                if let lines = result.lines {
                    ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                        Text(display(line)).font(.system(size: 12, design: .monospaced))
                            .foregroundStyle(reportLineNeedsAttention(line) ? Color.orange : Color.secondary)
                            .textSelection(.enabled)
                    }
                }
                if let output = result.output {
                    Label(result.complete == false ? tr("不完整移植包，无法安装：\(display(output))", "Incomplete port, installation blocked: \(display(output))") : tr("已生成：\(display(output))", "Created \(display(output))"), systemImage: result.complete == false ? "exclamationmark.triangle" : "shippingbox")
                        .font(.subheadline).foregroundStyle(result.complete == false ? Color.orange : accent).textSelection(.enabled)
                }
            } else if let result = model.portReply {
                Label(display(result.message), systemImage: "exclamationmark.triangle")
                    .foregroundStyle(Color.orange).textSelection(.enabled)
            }
            DisclosureGroup(tr("高级选项", "Advanced options")) {
                Button(tr("允许导出未完成的移植材料", "Build allowing incomplete output")) {
                    Task { await model.packagePort(exportPartial: true) }
                }.disabled(model.busy != nil || model.portZip == nil)
                HStack {
                    Button(tr("选择移植工具包…", "Choose port kit…")) {
                        let picker = NSOpenPanel()
                        picker.canChooseDirectories = true
                        picker.canChooseFiles = false
                        picker.message = tr("选择可信的源码工具包。生成插件时会运行其中的 CMake 构建脚本。", "Choose a trusted source kit. Building a plugin runs its CMake scripts.")
                        if picker.runModal() == .OK, let folder = picker.url { model.customKit = folder.path }
                    }
                    if let kit = model.customKit {
                        Text(URL(fileURLWithPath: kit).lastPathComponent).lineLimit(1).help(display(kit))
                        Button(tr("使用内置工具包", "Use bundled kit")) { model.customKit = nil }
                    }
                }.disabled(model.busy != nil)
            }
        }
    }

    private var aiDetails: some View {
        DisclosureGroup(tr("AI 源码移植（实验功能）", "AI source porting (experimental)")) {
            VStack(alignment: .leading, spacing: 8) {
                Text(tr("选择上方的 Windows Mod ZIP，再选择该版本的 C++ 插件源码。", "Select the Windows mod ZIP above, then choose its matching C++ plugin source."))
                Button(tr("用插件名搜索 GitHub 源码", "Search GitHub by plugin name")) {
                    Task { await model.searchSource() }
                }.disabled(model.portZip == nil)
                if let search = model.searchReply {
                    Text(display(search.message))
                    ForEach(search.repositories ?? [], id: \.self) { repo in
                        if let url = URL(string: "https://github.com/" + repo) { Link(repo, destination: url) }
                    }
                }
                HStack {
                    Button(tr("选择源码目录…", "Choose source folder…")) {
                        let picker = NSOpenPanel()
                        picker.canChooseFiles = false
                        picker.canChooseDirectories = true
                        picker.message = tr("选择包含插件 C++ 源码的目录。",
                                            "Select the folder containing the plugin's C++ sources.")
                        if picker.runModal() == .OK { model.aiSource = picker.url?.path }
                    }
                    if let folder = model.aiSource { Text(URL(fileURLWithPath: folder).lastPathComponent).help(display(folder)) }
                }
                Picker(tr("模型服务", "Provider"), selection: $model.aiProvider) {
                    Text(tr("LM Studio（本机免费）", "LM Studio (free, local)")).tag("LM Studio")
                    Text("DeepSeek").tag("DeepSeek")
                    Text(tr("自定义（OpenAI 兼容）", "Custom (OpenAI compatible)")).tag(Model.customProvider)
                }.onChange(of: model.aiProvider) { _, provider in
                    model.aiModel = provider == "DeepSeek" ? "deepseek-chat" : ""
                    model.aiModels = []
                    model.aiKey = ""
                    model.aiReview = ""
                    model.pendingAIConsent = nil
                    model.clearAI()
                }
                if model.aiProvider == Model.customProvider {
                    TextField(tr("服务地址，例如 https://api.siliconflow.cn/v1/chat/completions",
                                 "Service URL, e.g. https://api.siliconflow.cn/v1/chat/completions"),
                              text: $model.aiEndpoint)
                        .textFieldStyle(.roundedBorder)
                        .onChange(of: model.aiEndpoint) { _, _ in model.saveEndpoint() }
                    Text(tr("填写完整接口地址。远程服务使用 HTTPS，本机可使用 HTTP。更改地址会清空密钥和模型选择。",
                            "Enter the full endpoint. Use HTTPS for remote services. Localhost also supports HTTP. Editing the URL clears the key and model selection."))
                        .font(.caption).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    if !model.aiEndpoint.isEmpty, !model.endpointValid {
                        Label(tr("检查地址和端口。请移除账号、密码、查询参数和片段。",
                                 "Check the address and port. Remove credentials, query parameters and fragments."),
                              systemImage: "exclamationmark.triangle")
                            .font(.caption).foregroundStyle(Color.orange)
                    }
                }
                if model.aiProvider == "DeepSeek" {
                    Picker(tr("模型", "Model"), selection: $model.aiModel) {
                        Text(tr("deepseek-chat（推荐）", "deepseek-chat (recommended)")).tag("deepseek-chat")
                        Text("deepseek-reasoner").tag("deepseek-reasoner")
                    }
                    .onChange(of: model.aiModel) { _, _ in model.clearAI() }
                } else {
                    HStack {
                        if model.aiModels.isEmpty {
                            TextField(tr("模型 ID（或点右侧获取模型列表）", "Model ID (or fetch the model list)"),
                                      text: $model.aiModel).textFieldStyle(.roundedBorder)
                                .onChange(of: model.aiModel) { _, _ in model.clearAI() }
                        } else {
                            Picker(tr("模型", "Model"), selection: $model.aiModel) {
                                ForEach(model.aiModels, id: \.self) { Text($0).tag($0) }
                            }
                            .onChange(of: model.aiModel) { _, _ in model.clearAI() }
                        }
                        Button(tr("获取模型列表", "Fetch models")) { Task { await model.fetchModels() } }
                            .disabled(model.busy != nil || !model.customEndpointReady)
                    }
                }
                if model.aiProvider == "DeepSeek" {
                    SecureField(tr("DeepSeek API 密钥", "DeepSeek API key"), text: $model.aiKey).textFieldStyle(.roundedBorder)
                    Text(tr("点击发送会把所选目录内的 C++ 源文件、头文件、包内脚本和当前诊断提交给 DeepSeek，按你的 API 账户计费。", "Sending submits the selected C++ sources, headers, packaged scripts and current diagnostics to DeepSeek using your API account."))
                } else if model.aiProvider == Model.customProvider {
                    SecureField(tr("API Key（可选）", "API key (optional)"), text: $model.aiKey).textFieldStyle(.roundedBorder)
                    Text(tr("发送内容与 DeepSeek 相同，费用按你所选服务计算。", "The same content is sent; billing follows the custom service you chose."))
                } else {
                    Text(tr("在 LM Studio 启动本地服务器（端口 1234），输入已安装的模型 ID。", "Start the LM Studio local server on port 1234 and enter an installed model ID."))
                }
                TextField(tr("审阅意见（可选，会提交给模型）", "Review feedback (optional, sent to model)"), text: $model.aiReview).textFieldStyle(.roundedBorder)
                Button(model.aiProvider == "DeepSeek"
                       ? tr("发送给 DeepSeek 并生成草稿", "Send to DeepSeek and draft changes")
                       : tr("用所选模型生成草稿", "Draft with the selected model")) {
                    model.requestAI("draft")
                }.disabled(model.portZip == nil || model.aiSource == nil || model.aiModel.isEmpty ||
                           (model.aiProvider == "DeepSeek" && model.aiKey.isEmpty) ||
                           !model.customEndpointReady)
                if let error = model.proposalError {
                    Text(display(error)).foregroundStyle(Color.orange).textSelection(.enabled)
                }
                if let draft = model.draftReply {
                    Text(display(draft.message)).textSelection(.enabled)
                    if draft.aiDraft != nil {
                        ScrollView {
                            Text(verbatim: draft.details?.joined(separator: "\n") ?? "")
                                .font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }.frame(height: 160)
                        Button(tr("已审阅修改，编译并验证", "Build and verify reviewed changes")) {
                            Task { await model.runAI(build: true) }
                        }
                    }
                }
                if let result = model.buildReply {
                    Text(display(result.message)).textSelection(.enabled)
                    if let diagnostics = result.diagnostics {
                        Text(verbatim: display(diagnostics)).font(.caption).textSelection(.enabled)
                    }
                    if result.ok, let path = result.path {
                        Button(tr("在 Finder 显示安装包", "Reveal package in Finder")) {
                            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                        }
                    }
                }
                Divider()
                Text(tr("无源码时生成实验性草稿", "Experimental draft without source code"))
                    .font(.subheadline.weight(.semibold))
                Text(tr("将根据脚本接口尝试生成 C++ 草稿，并在本机运行编译器和加载器检查。生成的代码可能不安全，检查通过也不能证明功能完整。请审阅代码并单独测试。",
                        "The app uses script declarations to draft C++ and runs a local compiler and loader check. Generated code can be unsafe. Passing these checks does not establish correct behavior. Review and test the code separately."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Button(tr("生成并检查草稿", "Generate and check draft")) {
                    model.requestAI("generate")
                }.disabled(model.portZip == nil || model.aiModel.isEmpty ||
                           (model.aiProvider == "DeepSeek" && model.aiKey.isEmpty) ||
                           !model.customEndpointReady)
                if let result = model.generateReply {
                    Text(display(result.message)).textSelection(.enabled)
                    if let blockers = result.blockers, !blockers.isEmpty {
                        ForEach(blockers, id: \.self) { blocker in
                            Label(display(blocker), systemImage: "exclamationmark.triangle")
                                .font(.caption).foregroundStyle(Color.orange)
                                .textSelection(.enabled)
                        }
                    }
                    if let details = result.details, !details.isEmpty {
                        ScrollView {
                            Text(verbatim: display(details.joined(separator: "\n")))
                                .font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }.frame(height: 110)
                    }
                    if result.ok, let path = result.path {
                        Button(tr("在 Finder 显示安装包", "Reveal package in Finder")) {
                            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                        }
                    }
                    if let project = result.portProject {
                        Text(tr("移植项目已保存：\(project)", "Port project saved: \(project)"))
                            .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                    }
                }
            }.padding(.top, 6).disabled(model.busy != nil)
        }
    }

    @ViewBuilder private var statusDetails: some View {
        if let report = model.doctor?.report {
            Label(report.verdictLabel, systemImage: report.verdict == "ok" ? "checkmark.circle" : "exclamationmark.triangle")
                .font(.headline).foregroundStyle(report.verdictColor)
                .textSelection(.enabled)
            if let error = report.error {
                Text(display(error)).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if let version = report.gameVersion, report.gameUuid != nil {
                Text(tr("游戏版本：\(version)", "Game version · \(version)")).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if let loader = report.red4extVersion {
                Text(tr("RED4ext：\(loader) · 支持游戏 \(report.supportedVersion ?? "未知")", "RED4ext \(loader) · Supports \(report.supportedVersion ?? "unknown")"))
                    .font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if let note = report.verdictNote {
                Text(note).font(.subheadline).foregroundStyle(report.verdictColor).textSelection(.enabled)
            }
            if let drift = report.drift {
                Label(display(drift), systemImage: "arrow.up.arrow.down.circle")
                    .font(.subheadline.weight(.semibold)).foregroundStyle(Color.orange)
                    .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
            }
            Button(tr("刷新完整更新状态…", "Refresh update report")) { Task { await model.refreshStatus() } }
                .disabled(model.busy != nil)
            if let lines = model.doctor?.status {
                Rectangle().fill(divider).frame(height: 1)
                ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                    Text(display(line)).font(.system(size: 12, design: .monospaced))
                        .foregroundStyle(line.hasPrefix(tr("下一步", "Next")) || line.hasPrefix(tr("版本漂移", "Version change")) ? Color.orange : Color.secondary)
                        .textSelection(.enabled)
                }
            }
        } else {
            emptyResult(tr("先点「检查游戏」，这里会显示游戏版本与 RED4ext 的兼容状态，以及更新后的操作指引。", "Run a game check to see version compatibility and update guidance."),
                        icon: "arrow.trianglehead.2.clockwise.rotate.90")
        }
    }

    @ViewBuilder private var previewDetails: some View {
        if let result = model.preview {
            Label(display(result.message), systemImage: result.ok ? "checkmark.circle" : "exclamationmark.circle")
                .font(.headline).foregroundStyle(result.ok ? accent : Color.orange)
                .textSelection(.enabled)
            if let collisions = result.collisions {
                ForEach(collisions) { conflict in
                    VStack(alignment: .leading, spacing: 6) {
                        Label(conflict.path, systemImage: "exclamationmark.triangle")
                            .font(.system(.caption, design: .monospaced)).foregroundStyle(.orange).textSelection(.enabled)
                        ForEach(conflict.packages, id: \.self) { path in
                            HStack {
                                Text(verbatim: URL(fileURLWithPath: path).lastPathComponent).help(display(path))
                                Spacer()
                                if model.selected.contains(path) {
                                    Button(tr("取消选择", "Deselect")) {
                                        model.selected.remove(path)
                                        model.resetPreview()
                                        if !model.selected.isEmpty { Task { await model.prepare() } }
                                    }.disabled(model.busy != nil)
                                } else {
                                    Text(tr("自动依赖", "Dependency")).font(.caption).foregroundStyle(.secondary)
                                }
                            }
                        }
                    }.padding(10).background(panel, in: RoundedRectangle(cornerRadius: 8))
                }
            }
            if result.ok && model.activeChanges.isEmpty {
                Text(tr("所选 Mod 的文件已全部就位，无需写入，安装按钮显示为“已安装齐全”。", "All selected files match the installed copies.")
                     + tr("如需强制重装，请先在「安装记录」页回退对应记录，再重新预览安装。", " To reinstall, roll back the matching entry in History and preview again."))
                    .font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .textSelection(.enabled)
            }
            if let warnings = result.warnings, !warnings.isEmpty {
                ForEach(warnings, id: \.self) { warning in
                    Label(warning, systemImage: "exclamationmark.triangle")
                        .font(.subheadline.weight(.semibold)).foregroundStyle(Color.orange)
                        .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                }
            }
            if let order = result.order {
                Text(tr("安装顺序", "Install order")).font(.subheadline.weight(.semibold))
                Text(order.joined(separator: "  →  "))
                    .font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if !model.activeChanges.isEmpty {
                let replacements = model.activeChanges.filter(\.replace)
                HStack {
                    Text(tr("新增 \(model.activeChanges.count - replacements.count) · 备份并覆盖 \(replacements.count)", "\(model.activeChanges.count - replacements.count) new · \(replacements.count) to back up and replace"))
                        .font(.subheadline.weight(.semibold))
                    Spacer()
                    if !replacements.isEmpty {
                        Toggle(tr("只看覆盖", "Replacements only"), isOn: $model.replacementsOnly).toggleStyle(.checkbox)
                    }
                }
                ForEach(model.replacementsOnly && !replacements.isEmpty ? replacements : model.activeChanges) { change in
                    if let source = change.source {
                        Text(verbatim: source).font(.caption.weight(.medium)).foregroundStyle(.secondary)
                    }
                    Label(change.path, systemImage: change.replace ? "arrow.trianglehead.clockwise" : "plus")
                        .font(.system(size: 11, design: .monospaced))
                        .foregroundStyle(change.replace ? Color.orange : Color.secondary)
                        .textSelection(.enabled)
                }
            }
        } else {
            emptyResult(tr("预览会显示安装顺序、待写入的文件以及缺少的前置。", "Preview the install order, file changes and missing requirements."), icon: "list.bullet.rectangle")
        }
    }

    @ViewBuilder private var frameworkBanner: some View {
        if let state = model.frameworkState {
            if !state.missing.isEmpty {
                Label(tr("Mac 前置缺少：\(state.missing.map(frameworkName).joined(separator: listSeparator()))",
                         "Missing Mac frameworks: \(state.missing.map(frameworkName).joined(separator: ", "))"),
                      systemImage: "exclamationmark.triangle")
                    .font(.subheadline).foregroundStyle(Color.orange)
                    .fixedSize(horizontal: false, vertical: true)
            } else if !state.installed.isEmpty && !state.tracked {
                Label(tr("Mac 前置已经安装，但不是在当前管理器里配置的，所以下方安装记录中没有这一项。",
                         "The Mac frameworks are installed, but not by this manager, so there is no entry for them in the list below."),
                      systemImage: "checkmark.seal")
                    .font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    @ViewBuilder private var historyDetails: some View {
        frameworkBanner
        if model.records.isEmpty {
            if let state = model.frameworkState, state.missing.isEmpty, !state.installed.isEmpty {
                emptyResult(tr("当前游戏目录没有 Mod 安装记录（Mac 前置已就绪）。",
                               "No mod installations recorded for this game directory (Mac frameworks are ready)."),
                            icon: "clock.arrow.circlepath")
            } else {
                emptyResult(tr("当前游戏目录没有本工具的安装记录。", "No installations recorded for this game directory."), icon: "clock.arrow.circlepath")
            }
        } else {
            HStack {
                TextField(tr("搜索安装包、文件或日期", "Search packages, files or dates"), text: $model.historySearch)
                    .textFieldStyle(.roundedBorder)
                Picker(tr("记录状态", "Record status"), selection: $model.historyFilter) {
                    Text(tr("全部记录", "All records")).tag("all")
                    Text(tr("已安装", "Installed")).tag("installed")
                    Text(tr("已回退", "Rolled back")).tag("rolled-back")
                    Text(tr("未完成", "Interrupted")).tag("unfinished")
                }.labelsHidden().fixedSize()
            }
            let matches = model.filteredRecords
            if matches.isEmpty {
                emptyResult(tr("没有匹配的安装记录。", "No matching installations."), icon: "magnifyingglass")
            }
            ForEach(matches) { record in
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(verbatim: record.title).font(.headline).lineLimit(2).help(record.title)
                        Text(tr("\(record.label) · \(record.count) 个文件", "\(record.label) · \(record.count) files"))
                            .font(.subheadline).foregroundStyle(record.unfinished ? Color.orange : Color.secondary)
                        if let date = record.rolledBackAt {
                            Text(tr("回退于 ", "Rolled back ") + date.replacingOccurrences(of: "T", with: "  "))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        Text(record.date.replacingOccurrences(of: "T", with: "  "))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    if record.status != "rolled-back" {
                        Button(record.unfinished ? tr("恢复备份…", "Recover…") : tr("回退…", "Roll back…")) {
                            model.pendingRollback = record
                        }.disabled(model.busy != nil || (model.needsRecovery && !record.unfinished))
                    }
                }
                DisclosureGroup(tr("查看文件", "Show files")) {
                    LazyVStack(alignment: .leading, spacing: 5) {
                        ForEach(record.files, id: \.path) { file in
                            HStack(alignment: .firstTextBaseline) {
                                if !record.unfinished {
                                    Text(record.status == "rolled-back"
                                         ? (file.replace ? tr("已还原", "Restored") : tr("已移除", "Removed"))
                                         : (file.replace ? tr("已替换", "Replaced") : tr("已新增", "Added")))
                                        .foregroundStyle(.secondary)
                                }
                                Text(verbatim: file.path).textSelection(.enabled)
                            }
                            .font(.caption)
                        }
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }
                Rectangle().fill(divider).frame(height: 1)
            }
            if !model.needsRecovery && model.historyFilter == "all" && model.historySearch.isEmpty && model.records.contains(where: { $0.status != "rolled-back" }) {
                HStack {
                    Text(tr("游戏大版本更新后，可先全部回退再安装新版 Mod。", "After a game update, you can roll back recorded installations before installing compatible versions."))
                        .font(.caption).foregroundStyle(.secondary)
                    Spacer()
                    Button(tr("全部回退…", "Roll back all…")) { model.confirmReset = true }
                        .buttonStyle(.bordered).tint(.red)
                        .disabled(model.busy != nil)
                }
                .padding(.top, 6)
            }
        }
    }

    private func emptyResult(_ copy: String, icon: String) -> some View {
        Label(copy, systemImage: icon)
            .font(.subheadline).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var installButtonTitle: String {
        if model.busy != nil { return tr("安装…", "Install…") }
        if model.preview?.ok == false { return tr("预览未通过", "Preview failed") }
        if model.preview == nil { return tr("安装…", "Install…") }
        return model.activeChanges.isEmpty ? tr("已安装齐全", "Up to date") : tr("安装…", "Install…")
    }

    private var installButtonHelp: String {
        if model.busy != nil { return tr("正在执行操作，请稍候。", "An operation is in progress.") }
        if model.preview?.ok == false { return tr("请查看预览中的错误，处理后重新预览。", "Resolve the error in Preview, then try again.") }
        if model.preview == nil { return tr("先点「预览安装」核对文件变更，再执行安装。", "Preview the file changes before installing.") }
        if model.activeChanges.isEmpty {
            return tr("预览显示所选 Mod 的文件已齐全，无需写入。若想重装，请先在安装记录中回退对应记录。", "All selected files match. To reinstall, roll back the matching history entry first.")
        }
        return tr("将写入 \(model.activeChanges.count) 个文件（已有文件会先备份）。", "Write \(model.activeChanges.count) files and back up existing copies.")
    }

    private var footer: some View {
        HStack(spacing: 10) {
            if let busy = model.busy {
                if let progress = model.progress {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("\(progress.label)  \(progress.completed) / \(progress.total)")
                            .font(.caption).monospacedDigit()
                        ProgressView(value: Double(progress.completed), total: Double(progress.total))
                            .progressViewStyle(.linear).frame(maxWidth: 260)
                    }.help(busy)
                } else {
                    ProgressView().controlSize(.small).accessibilityHidden(true)
                    Text(busy).font(.subheadline).foregroundStyle(.secondary).lineLimit(2).help(busy)
                }
            } else if let feedback = model.feedback {
                if !feedback.ok {
                    Button(tr("详情", "Details")) { model.showError = true }
                }
                Label(display(feedback.message), systemImage: feedback.ok ? "checkmark.circle" : "exclamationmark.circle")
                    .font(.subheadline).lineLimit(2)
                    .foregroundStyle(feedback.ok ? Color.secondary : Color.orange)
                    .help(display((feedback.details?.joined(separator: "\n") ?? "") + "\n" + feedback.message))
            }
            Spacer()
            Button(tr("启动游戏", "Launch game")) { model.confirmPlay = true }
                .disabled(model.needsRecovery || model.doctor?.ok != true || model.busy != nil)
            Button(tr("预览安装", "Preview install")) { Task { await model.prepare() } }
                .disabled(model.selected.isEmpty || model.busy != nil)
            Button(installButtonTitle) { model.confirmInstall = true }
                .buttonStyle(.borderedProminent)
                .tint(model.activeChanges.isEmpty && model.preview != nil ? Color.gray : accent)
                .help(installButtonHelp)
                .disabled(model.needsRecovery || model.activeChanges.isEmpty || model.busy != nil)
        }
        .padding(.horizontal, 22).padding(.vertical, 13)
        .background(sidebar)
    }

    private func selectFolder(forGame: Bool) {
        let picker = NSOpenPanel()
        picker.canChooseDirectories = true
        picker.canChooseFiles = false
        picker.canCreateDirectories = false
        picker.prompt = tr("选择", "Choose")
        picker.message = forGame ? tr("请选择游戏根目录。", "Select the game root directory.") : tr("请选择存放 Mods 的来源文件夹。", "Select the folder containing your mods.")
        let initial = forGame ? model.game ?? model.doctor?.path : model.source
        if let initial { picker.directoryURL = URL(fileURLWithPath: initial) }
        guard picker.runModal() == .OK, let path = picker.url?.path else { return }
        if forGame {
            Task { await model.setGame(path) }
        } else {
            model.source = path
            Task { await model.scan() }
        }
    }

    private func selectPortZIP() {
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.zip]
        picker.allowsMultipleSelection = false
        picker.canChooseDirectories = false
        picker.message = tr("选择要转换的 Mod ZIP。", "Choose a mod ZIP to prepare for Mac.")
        guard picker.runModal() == .OK, let path = picker.url?.path else { return }
        model.portZip = path
        model.portReply = nil
    }

    private func selectZIPs() {
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.zip]
        picker.allowsMultipleSelection = true
        picker.canChooseDirectories = false
        picker.message = tr("选择要加入队列的 Mod ZIP。", "Select one or more ZIP archives.")
        let preferred = URL(fileURLWithPath: model.source).appendingPathComponent("mods")
        if FileManager.default.fileExists(atPath: preferred.path) { picker.directoryURL = preferred }
        guard picker.runModal() == .OK else { return }
        importZIPs(picker.urls)
    }

    private func importZIPs(_ urls: [URL]) {
        model.filter = ""
        model.packageState = "all"
        let paths = urls.map(\.path)
        for path in paths where !model.imported.contains(path) { model.imported.append(path) }
        Task {
            await model.scan()
            let valid = model.packages.filter { paths.contains($0.path) && $0.errors.isEmpty }
            model.selected.formUnion(valid.map(\.path))
        }
    }
}

@main
struct NightCityApp: App {
    var body: some Scene {
        Window(appName, id: "installer") {
            InstallerView()
        }
        .defaultSize(width: 1110, height: 800)
    }
}
