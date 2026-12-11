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
    var id: String { path }
}

struct Record: Decodable, Identifiable {
    let id, status, date: String
    let count: Int
    var files: [Change] = []
    var label: String {
        switch status {
        case "installed": tr("已安装", "Installed")
        case "pending": tr("未完成", "Incomplete")
        case "rolled-back": tr("已回退", "Rolled back")
        default: status
        }
    }
}

struct AIDraft: Codable {
    let fingerprint: String
    let files: [String: String]
}

struct Reply: Decodable {
    var repositories: [String]? = nil
    var aiDraft: AIDraft? = nil
    var diagnostics: String? = nil
    let ok: Bool
    let message: String
    var path: String? = nil
    var packages: [Package]? = nil
    var order: [String]? = nil
    var changes: [Change]? = nil
    var details: [String]? = nil
    var history: [Record]? = nil
    var report: Report? = nil
    var status: [String]? = nil
    var warnings: [String]? = nil
    var port: PortReport? = nil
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
}

enum Backend {
    static func call(_ request: Request) -> Reply {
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
            process.environment = env
            let input = Pipe()
            let output = Pipe()
            process.standardInput = input
            process.standardOutput = output
            process.standardError = output
            let payload = try JSONEncoder().encode(request)
            try process.run()
            try input.fileHandleForWriting.write(contentsOf: payload)
            try input.fileHandleForWriting.close()
            let data = output.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            guard process.terminationStatus == 0 else {
                return Reply(ok: false, message: String(decoding: data, as: UTF8.self)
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
    @Published var busy: String? = nil
    @Published var feedback: Reply? = nil
    @Published var showRequirements = false
    @Published var showFrameworkPackages = false
    @Published var confirmInstall = false
    @Published var confirmSetup = false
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
    @Published var proposalError: String?
    @Published var portZip: String? = nil { didSet { clearAI() } }
    func clearAI() {
        aiReview = ""
        proposalError = nil
        searchReply = nil
        draftReply = nil
        buildReply = nil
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
            input.apiKey = aiProvider == "DeepSeek" ? aiKey : nil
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
    }

    var activeChanges: [Change] { preview?.changes ?? [] }

    func perform(_ request: Request) async -> Reply {
        await Task.detached(priority: .userInitiated) { Backend.call(request) }.value
    }

    func request(_ command: String) -> Request {
        Request(command: command, profile: profile.rawValue, source: source, game: game, portKit: command == "port" ? customKit : nil)
    }

    func start() async {
        guard !started else { return }
        started = true
        await checkGame()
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

    func checkGame() async {
        guard busy == nil else { return }
        resetPreview()
        detail = .doctor
        busy = tr("正在检查游戏", "Checking game files")
        let answer = await perform(request("doctor"))
        doctor = answer
        records = answer.history ?? []
        busy = nil
        await scan(switchToPreview: false, keepFeedback: true)
    }

    func refreshStatus() async {
        guard busy == nil else { return }
        busy = tr("正在刷新更新状态", "Checking update status")
        let answer = await perform(request("status"))
        feedback = answer
        if let lines = answer.status { doctor?.status = lines }
        if let report = answer.report { doctor?.report = report }
        records = answer.history ?? records
        busy = nil
    }

    func setupNative() async {
        guard busy == nil else { return }
        resetPreview()
        busy = tr("正在校验并配置 Mac 前置", "Verifying and installing Mac frameworks")
        let answer = await perform(request("setup-native"))
        busy = nil
        if answer.ok { await checkGame() }
        feedback = answer
    }

    func resetAll() async {
        guard busy == nil else { return }
        busy = tr("正在回退全部安装", "Rolling back all installations")
        let answer = await perform(request("reset"))
        resetPreview()
        feedback = answer
        records = answer.history ?? records
        busy = nil
        if answer.ok {
            await checkGame()
            if feedback == nil { feedback = answer }
        }
    }

    func analyzePort() async {
        guard busy == nil, let zip = portZip else { return }
        busy = tr("正在分析接口差异", "Comparing native interfaces")
        var input = request("port")
        input.portAction = "analyze"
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
        guard busy == nil, !activeChanges.isEmpty else { return }
        busy = tr("正在安装及备份", "Installing files and saving backups")
        var input = request("install")
        input.files = packages.filter { selected.contains($0.path) }.map(\.path)
        input.required = required.sorted()
        input.replace = replace
        input.expected = activeChanges
        let answer = await perform(input)
        if answer.ok {
            records = answer.history ?? records
            preview = nil
            detail = .history
        }
        feedback = answer
        busy = nil
        if answer.ok { await scan(switchToPreview: false, keepFeedback: true) }
    }

    func rollback(_ record: Record) async {
        guard busy == nil else { return }
        busy = tr("正在回退所选安装", "Rolling back installation")
        var input = request("rollback")
        input.transaction = record.id
        let answer = await perform(input)
        resetPreview()
        feedback = answer
        records = answer.history ?? records
        busy = nil
        if answer.ok { await scan(switchToPreview: false, keepFeedback: true) }
    }

    func play() async {
        guard busy == nil, doctor?.ok == true else { return }
        busy = tr("正在启动或运行游戏", "Launching game")
        feedback = await perform(request("play"))
        busy = nil
    }
}

struct InstallerView: View {
    @StateObject private var model = Model()

    var body: some View {
        VStack(spacing: 0) {
            header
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
        .alert(tr("首次配置 Mac 前置？", "Set up Mac frameworks?"), isPresented: $model.confirmSetup) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("配置前置", "Set up frameworks")) { Task { await model.setupNative() } }
        } message: {
            Text(tr("请先退出游戏。管理器会从 GitHub 获取并校验 redscript 和 RED4ext（含 ArchiveXL、TweakXL、Codeware），备份并重新签名游戏程序。可在安装记录中回退。", "Quit the game first. The manager downloads and verifies redscript and RED4ext, including ArchiveXL, TweakXL and Codeware. It backs up and re-signs the game executable. You can undo setup in History."))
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
                Text("Cyberpunk 2077 · 3.0 Beta").font(.subheadline).foregroundStyle(.secondary)
            }
            Spacer()
            Picker("Language / 语言", selection: Binding(get: { model.language }, set: { language in
                model.language = language
                model.portReply = nil
                Task { await model.checkGame() }
            })) {
                Text("English").tag("en")
                Text("简体中文").tag("zh")
            }
            .labelsHidden().fixedSize().disabled(model.busy != nil)
            Label(headerStatus, systemImage: headerIcon)
                .font(.subheadline).foregroundStyle(headerColor)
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
                        Button(tr("首次配置 Mac 前置", "Set up Mac frameworks")) { model.confirmSetup = true }
                            .disabled(model.busy != nil)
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
                        Text(selectedNeeds.map(frameworkName).joined(separator: "、"))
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
            Text(value).font(.system(size: 12, design: .monospaced))
                .lineLimit(2).truncationMode(.middle).textSelection(.enabled)
        } icon: {
            Image(systemName: "folder").foregroundStyle(accent)
        }
        .foregroundStyle(.secondary)
        .help(value)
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
                Button(tr("扫描来源", "Rescan")) { Task { await model.scan() } }
                Button { selectZIPs() } label: { Label(tr("添加 ZIP…", "Add ZIPs…"), systemImage: "plus") }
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

    private var modPackages: [Package] {
        model.packages.filter { !$0.isFramework && matches($0) }
    }

    private var frameworkPackages: [Package] {
        model.packages.filter { $0.isFramework && matches($0) }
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
        case "updatable": return (tr("需更新", "Update needed"), Color.orange, "arrow.trianglehead.2.clockwise.rotate.90")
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
                    Text(packageCaption(package)).font(.caption)
                        .foregroundStyle(package.errors.isEmpty ? Color.secondary : Color.orange)
                        .lineLimit(2)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .toggleStyle(.checkbox)
            .disabled(!package.errors.isEmpty)
            .help(package.path)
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
                          ? package.errors.joined(separator: "；")
                          : tr("尚未安装到游戏目录。", "No files found in the game directory."))
            }
        }
        .padding(.horizontal, 13).padding(.vertical, 9)
    }

    private func packageCaption(_ package: Package) -> String {
        if !package.errors.isEmpty { return package.errors.joined(separator: "；") }
        if !package.needs.isEmpty {
            return tr("识别到的前置 · ", "Requires · ") + package.needs.map { key in
                frameworks.first { $0.0 == key }?.1 ?? key
            }.joined(separator: "、")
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
                let home = FileManager.default.homeDirectoryForCurrentUser.path
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(lines.joined(separator: "\n").replacingOccurrences(of: home + "/", with: "~/"), forType: .string)
                model.feedback = Reply(ok: true, message: tr("检查报告已复制", "Check report copied"))
            } label: {
                Label(tr("复制检查报告", "Copy check report"), systemImage: "doc.on.doc")
            }

            Label(result.message, systemImage: result.ok ? "checkmark.circle" : "exclamationmark.circle")
                .font(.headline).foregroundStyle(result.ok ? accent : Color.orange)
                .textSelection(.enabled)
            ForEach(Array((result.details ?? []).enumerated()), id: \.offset) { _, line in
                Text(line).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
        } else {
            emptyResult(tr("选择「检查游戏」，核对游戏版本和前置文件。", "Check the game to inspect its version and framework files."), icon: "stethoscope")
        }
    }

    @ViewBuilder private var portDetails: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(model.customKit == nil
                 ? tr("已启用内置移植工具包。选择 Mod ZIP 后即可生成 Mac 安装包。", "The bundled port kit is active. Choose a mod ZIP to build a Mac package.")
                 : tr("当前使用自选工具包。可在高级选项中切回内置工具包。", "A custom kit is active. Switch to the bundled kit in Advanced options."))
                .font(.subheadline).foregroundStyle(.secondary)
            HStack {
                Button(tr("选择 Mod ZIP…", "Choose mod ZIP…")) { selectPortZIP() }
                    .disabled(model.busy != nil)
                if let zip = model.portZip {
                    Text((zip as NSString).lastPathComponent)
                        .font(.caption).foregroundStyle(.secondary)
                        .lineLimit(1).truncationMode(.middle).help(zip)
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
                Button(tr("分析接口差异", "Compare interfaces")) { Task { await model.analyzePort() } }
                    .disabled(model.busy != nil || model.portZip == nil)
                Button(tr("生成 Mac 版安装包", "Build Mac package")) { Task { await model.packagePort() } }
                    .buttonStyle(.borderedProminent).tint(accent)
                    .disabled(model.busy != nil || model.portZip == nil)
            }
            if model.profile == .native { aiDetails }
            if let result = model.portReply?.port {
                if let code = result.code, result.action == "analyze" {
                    Label(code == 0 ? tr("接口检查完成", "Interface check complete")
                          : code == 1 ? tr("请核对新增接口或缺少移植项目的插件", "Review the report for additions or plugins without a port")
                          : tr("接口有不兼容的变化，需要更新插件源码", "Breaking changes detected. Update the plugin source before rebuilding."),
                          systemImage: code == 0 ? "checkmark.circle" : "exclamationmark.triangle")
                        .font(.headline).foregroundStyle(code == 0 ? accent : Color.orange)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if let lines = result.lines {
                    ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                        Text(line).font(.system(size: 12, design: .monospaced))
                            .foregroundStyle(line.hasPrefix(tr("  新增", "  Added")) || line.hasPrefix(tr("  移除", "  Removed"))
                                             || line.hasPrefix(tr("  变化", "  Changed")) || line.hasPrefix(tr("结论", "Result"))
                                             || line.hasPrefix(tr("注意", "Note")) ? Color.orange : Color.secondary)
                            .textSelection(.enabled)
                    }
                }
                if let output = result.output {
                    Label(result.complete == false ? tr("不完整移植包，无法安装：\(output)", "Incomplete port, installation blocked: \(output)") : tr("已生成：\(output)", "Created \(output)"), systemImage: result.complete == false ? "exclamationmark.triangle" : "shippingbox")
                        .font(.subheadline).foregroundStyle(result.complete == false ? Color.orange : accent).textSelection(.enabled)
                }
            } else if let result = model.portReply {
                Label(result.message, systemImage: "exclamationmark.triangle")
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
                        Text(URL(fileURLWithPath: kit).lastPathComponent).lineLimit(1).help(kit)
                        Button(tr("使用内置工具包", "Use bundled kit")) { model.customKit = nil }
                    }
                }.disabled(model.busy != nil)
            }
        }
    }

    private var aiDetails: some View {
        DisclosureGroup(tr("AI 源码移植", "AI source porting")) {
            VStack(alignment: .leading, spacing: 8) {
                Text(tr("选择上方的 Windows Mod ZIP，再选择该版本的 C++ 插件源码。", "Select the Windows mod ZIP above, then choose its matching C++ plugin source."))
                Button(tr("用插件名搜索 GitHub 源码", "Search GitHub by plugin name")) {
                    Task { await model.searchSource() }
                }.disabled(model.portZip == nil)
                if let search = model.searchReply {
                    Text(search.message)
                    ForEach(search.repositories ?? [], id: \.self) { repo in
                        if let url = URL(string: "https://github.com/" + repo) { Link(repo, destination: url) }
                    }
                }
                HStack {
                    Button(tr("选择源码目录…", "Choose source folder…")) {
                        let picker = NSOpenPanel()
                        picker.canChooseFiles = false
                        picker.canChooseDirectories = true
                        if picker.runModal() == .OK { model.aiSource = picker.url?.path }
                    }
                    if let folder = model.aiSource { Text(URL(fileURLWithPath: folder).lastPathComponent).help(folder) }
                }
                Picker(tr("模型服务", "Provider"), selection: $model.aiProvider) {
                    Text("LM Studio").tag("LM Studio")
                    Text("DeepSeek").tag("DeepSeek")
                }.onChange(of: model.aiProvider) { _, provider in
                    model.aiModel = provider == "DeepSeek" ? "deepseek-flash" : ""
                    model.clearAI()
                }
                TextField(tr("模型 ID", "Model ID"), text: $model.aiModel).textFieldStyle(.roundedBorder)
                if model.aiProvider == "DeepSeek" {
                    SecureField("DeepSeek API Key", text: $model.aiKey).textFieldStyle(.roundedBorder)
                    Text(tr("点击发送会把所选目录内的 C++ 源文件、头文件、包内脚本和当前诊断提交给 DeepSeek，按你的 API 账户计费。", "Sending submits the selected C++ sources, headers, packaged scripts and current diagnostics to DeepSeek using your API account."))
                } else {
                    Text(tr("在 LM Studio 启动本地服务器（端口 1234），输入已安装的模型 ID。", "Start the LM Studio local server on port 1234 and enter an installed model ID."))
                }
                TextField(tr("审阅意见（可选，会提交给模型）", "Review feedback (optional, sent to model)"), text: $model.aiReview).textFieldStyle(.roundedBorder)
                Button(model.aiProvider == "DeepSeek" ? tr("发送给 DeepSeek 并生成草稿", "Send to DeepSeek and draft changes") : tr("用本机模型生成草稿", "Draft with local model")) {
                    Task { await model.runAI(build: false) }
                }.disabled(model.portZip == nil || model.aiSource == nil || model.aiModel.isEmpty ||
                           (model.aiProvider == "DeepSeek" && model.aiKey.isEmpty))
                if let error = model.proposalError {
                    Text(error).foregroundStyle(Color.orange).textSelection(.enabled)
                }
                if let draft = model.draftReply {
                    Text(draft.message).textSelection(.enabled)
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
                    Text(result.message).textSelection(.enabled)
                    if let diagnostics = result.diagnostics {
                        Text(verbatim: diagnostics).font(.caption).textSelection(.enabled)
                    }
                    if result.ok, let path = result.path {
                        Button(tr("在 Finder 显示安装包", "Reveal package in Finder")) {
                            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                        }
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
                Text(error).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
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
                Label(drift, systemImage: "arrow.up.arrow.down.circle")
                    .font(.subheadline.weight(.semibold)).foregroundStyle(Color.orange)
                    .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
            }
            Button(tr("刷新完整更新状态…", "Refresh update report")) { Task { await model.refreshStatus() } }
                .disabled(model.busy != nil)
            if let lines = model.doctor?.status {
                Rectangle().fill(divider).frame(height: 1)
                ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                    Text(line).font(.system(size: 12, design: .monospaced))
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
            Label(result.message, systemImage: result.ok ? "checkmark.circle" : "exclamationmark.circle")
                .font(.headline).foregroundStyle(result.ok ? accent : Color.orange)
                .textSelection(.enabled)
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

    @ViewBuilder private var historyDetails: some View {
        if model.records.isEmpty {
            emptyResult(tr("当前游戏目录没有本工具的安装记录。", "No installations recorded for this game directory."), icon: "clock.arrow.circlepath")
        } else {
            ForEach(model.records) { record in
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(tr("\(record.label) · \(record.count) 个文件", "\(record.label) · \(record.count) files")).font(.headline)
                        Text(record.date.replacingOccurrences(of: "T", with: "  "))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    if record.status != "rolled-back" {
                        Button(tr("回退…", "Roll back…")) { model.pendingRollback = record }
                            .disabled(model.busy != nil)
                    }
                }
                DisclosureGroup(tr("查看文件", "Show files")) {
                    LazyVStack(alignment: .leading, spacing: 5) {
                        ForEach(record.files, id: \.path) { file in
                            HStack(alignment: .firstTextBaseline) {
                                if record.status != "pending" {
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
            if model.records.contains(where: { $0.status != "rolled-back" }) {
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
                ProgressView().controlSize(.small).accessibilityHidden(true)
                Text(busy).font(.subheadline).foregroundStyle(.secondary)
            } else if let feedback = model.feedback {
                Label(feedback.message, systemImage: feedback.ok ? "checkmark.circle" : "exclamationmark.circle")
                    .font(.subheadline).lineLimit(2)
                    .foregroundStyle(feedback.ok ? Color.secondary : Color.orange)
                    .help(feedback.message)
            }
            Spacer()
            Button(tr("启动游戏", "Launch game")) { model.confirmPlay = true }
                .disabled(model.doctor?.ok != true || model.busy != nil)
            Button(tr("预览安装", "Preview install")) { Task { await model.prepare() } }
                .disabled(model.selected.isEmpty || model.busy != nil)
            Button(installButtonTitle) { model.confirmInstall = true }
                .buttonStyle(.borderedProminent)
                .tint(model.activeChanges.isEmpty && model.preview != nil ? Color.gray : accent)
                .help(installButtonHelp)
                .disabled(model.activeChanges.isEmpty || model.busy != nil)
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
