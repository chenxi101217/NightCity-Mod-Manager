import AppKit
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications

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

private var releaseVersionString: String {
    Bundle.main.object(forInfoDictionaryKey: "NightCityReleaseVersion") as? String
        ?? Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "3.0.0-rc.8"
}

private var buildNumberString: String {
    Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? ""
}

private var appVersionLabel: String {
    "Cyberpunk 2077 · \(releaseVersionString)"
}

#if arch(arm64)
private let hostArchitecture = "arm64"
#elseif arch(x86_64)
private let hostArchitecture = "x86_64"
#else
private let hostArchitecture = "unknown"
#endif

private func listSeparator() -> String { tr("、", ", ") }
private func errorSeparator() -> String { tr("；", "; ") }

private let appName = "Night City Mod Manager"
private let repoBaseURL = "https://github.com/chenxi101217/NightCity-Mod-Manager"

private func adaptiveColor(light: NSColor, dark: NSColor) -> Color {
    Color(nsColor: NSColor(name: nil) { appearance in
        appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua ? dark : light
    })
}

// Dynamic palette: mint #9CF0CC on dark surfaces, deep emerald #08785C on light surfaces.
private let accent = adaptiveColor(
    light: NSColor(srgbRed: 0.031, green: 0.471, blue: 0.361, alpha: 1.0),
    dark: NSColor(srgbRed: 0.612, green: 0.941, blue: 0.800, alpha: 1.0)
)
private let prominentAccent = adaptiveColor(
    light: NSColor(srgbRed: 0.031, green: 0.471, blue: 0.361, alpha: 1.0),
    dark: NSColor(srgbRed: 0.082, green: 0.541, blue: 0.416, alpha: 1.0)
)
private let windowBackground = adaptiveColor(
    light: NSColor(srgbRed: 0.957, green: 0.965, blue: 0.973, alpha: 1.0),
    dark: NSColor(srgbRed: 0.066, green: 0.083, blue: 0.104, alpha: 1.0)
)
private let sidebar = adaptiveColor(
    light: NSColor(srgbRed: 0.918, green: 0.933, blue: 0.949, alpha: 1.0),
    dark: NSColor(srgbRed: 0.092, green: 0.111, blue: 0.138, alpha: 1.0)
)
private let panel = adaptiveColor(
    light: NSColor(calibratedWhite: 1.0, alpha: 0.90),
    dark: NSColor(calibratedWhite: 1.0, alpha: 0.05)
)
private let subtleFill = adaptiveColor(
    light: NSColor(srgbRed: 0.031, green: 0.471, blue: 0.361, alpha: 0.07),
    dark: NSColor(srgbRed: 0.612, green: 0.941, blue: 0.800, alpha: 0.07)
)
private let divider = adaptiveColor(
    light: NSColor(calibratedWhite: 0.0, alpha: 0.10),
    dark: NSColor(calibratedWhite: 1.0, alpha: 0.10)
)
private let headerLeading = adaptiveColor(
    light: NSColor(srgbRed: 0.847, green: 0.937, blue: 0.906, alpha: 1.0),
    dark: NSColor(srgbRed: 0.090, green: 0.180, blue: 0.200, alpha: 1.0)
)

enum AppAppearance: String, CaseIterable, Identifiable {
    case system, dark, light
    var id: String { rawValue }
    var title: String {
        switch self {
        case .system: tr("跟随系统", "System")
        case .dark: tr("深色", "Dark")
        case .light: tr("浅色", "Light")
        }
    }
    var colorScheme: ColorScheme? {
        switch self {
        case .system: nil
        case .dark: .dark
        case .light: .light
        }
    }
    var nsAppearance: NSAppearance? {
        switch self {
        case .system: nil
        case .dark: NSAppearance(named: .darkAqua)
        case .light: NSAppearance(named: .aqua)
        }
    }
    @MainActor func apply() {
        NSApplication.shared.appearance = nsAppearance
    }
}

enum SidebarSection: String, CaseIterable, Identifiable, Hashable {
    case overview
    case library
    case portAI
    case status
    case history
    case storage
    case help
    case settings

    var id: Self { self }

    var title: String {
        switch self {
        case .overview: tr("概览", "Overview")
        case .library: tr("文件库", "Mod Library")
        case .portAI: tr("Mac 移植与 AI", "Mac Ports & AI")
        case .status: tr("状态检查", "Status & Health")
        case .history: tr("操作记录", "History")
        case .storage: tr("存储管理", "Storage")
        case .help: tr("帮助与反馈", "Help & Feedback")
        case .settings: tr("设置", "Settings")
        }
    }

    var icon: String {
        switch self {
        case .overview: "square.grid.2x2"
        case .library: "shippingbox"
        case .portAI: "cpu"
        case .status: "stethoscope"
        case .history: "clock.arrow.circlepath"
        case .storage: "internaldrive"
        case .help: "questionmark.circle"
        case .settings: "gearshape"
        }
    }
}

/// The four things a user can come to the Mac porting page to do.
/// The chooser above the page content is the primary navigation for this page.
enum MacPortTask: String, CaseIterable, Identifiable {
    case convertMod, convertDLL, sourceAI, inspect

    var id: String { rawValue }

    var title: String {
        switch self {
        case .convertMod: tr("转换 Mod ZIP", "Convert Mod ZIP")
        case .convertDLL: tr("单个 DLL", "Single DLL")
        case .sourceAI: tr("AI 源码移植", "AI Source Port")
        case .inspect: tr("检查与验证", "Inspect & Test")
        }
    }

    var detail: String {
        switch self {
        case .convertMod:
            tr("把 Windows Mod ZIP 转成 Mac 可安装包", "Turn a Windows mod ZIP into a Mac package")
        case .convertDLL:
            tr("处理一个 DLL，或登记已有的 Mac 插件", "Handle one DLL or register an existing Mac plugin")
        case .sourceAI:
            tr("用 C++ 源码让 AI 生成移植草稿", "Draft a port from C++ source with AI")
        case .inspect:
            tr("查看包内文件与接口，或做本地行为验证", "Inspect files and interfaces, or run a local behavior test")
        }
    }

    var icon: String {
        switch self {
        case .convertMod: "shippingbox"
        case .convertDLL: "cpu"
        case .sourceAI: "sparkles"
        case .inspect: "checkmark.seal"
        }
    }

    var badge: String? {
        switch self {
        case .convertMod: tr("最常用", "Most common")
        case .sourceAI: tr("实验", "Experimental")
        default: nil
        }
    }
}

enum Profile: String, CaseIterable, Identifiable {
    case crossover, native
    var id: String { rawValue }
    var title: String { self == .crossover ? "CrossOver" : tr("Steam Mac 原生版", "Steam for Mac") }
}

@MainActor private func showAboutPanel() {
    let build = buildNumberString
    let creditsText = tr(
        "适用于 Apple Silicon Mac 的《赛博朋克 2077》Mod 管理器。\n支持安装预览、安全备份与一键回退、Mac 原生版包转换及本机离线 AI 辅助移植。\n\n开源许可：管理器源码采用 MIT 许可证分发；随附 Python 运行时、RED4ext SDK 头文件及第三方组件遵循各自开源许可（可在「帮助与反馈」打开应用内 Licenses 目录查看）。\n\n独立社区工具，与 CD PROJEKT RED 无关联。",
        "A Cyberpunk 2077 mod manager for Apple Silicon Macs.\nPreview file changes, install and roll back mods safely, convert packages for Steam on Mac, and assist porting with on-device AI.\n\nLicenses: Original manager code is distributed under the MIT License; the bundled Python runtime, RED4ext SDK headers, and third-party components carry their respective notices in Resources/Licenses.\n\nIndependent community tool, not affiliated with CD PROJEKT RED."
    )
    let paragraph = NSMutableParagraphStyle()
    paragraph.lineSpacing = 3
    paragraph.alignment = .center
    let credits = NSAttributedString(
        string: creditsText,
        attributes: [
            .font: NSFont.systemFont(ofSize: 11.5),
            .foregroundColor: NSColor.secondaryLabelColor,
            .paragraphStyle: paragraph
        ]
    )
    var options: [NSApplication.AboutPanelOptionKey: Any] = [
        .applicationName: appName,
        .applicationVersion: releaseVersionString,
        .credits: credits
    ]
    if !build.isEmpty {
        options[.version] = build
    }
    NSApplication.shared.activate(ignoringOtherApps: true)
    NSApplication.shared.orderFrontStandardAboutPanel(options: options)
}

@MainActor private func openBundledLicenses() {
    if let licensesURL = Bundle.main.resourceURL?.appendingPathComponent("Licenses"),
       FileManager.default.fileExists(atPath: licensesURL.path) {
        NSWorkspace.shared.open(licensesURL)
    } else if let url = URL(string: repoBaseURL + "/tree/main/licenses") {
        NSWorkspace.shared.open(url)
    }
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
    var modID: String? = nil
    var manageable: Bool? = nil
    var size: Int64? = nil
    var fileCount: Int? = nil
    var portWarning: String? = nil
    var missingImport: Bool? = nil
    var id: String { path }
    var isFramework: Bool { group == "framework" }
}

struct Change: Codable, Identifiable {
    let path: String
    let replace: Bool
    let oldHash, newHash, source: String?
    var removed: Bool? = nil
    var id: String { path }
}

struct FrameworkCheck: Decodable, Identifiable {
    let name, origin: String
    let issue, target: String?
    var id: String { name }
    var attention: Bool { issue != nil || origin == "changed" || origin == "missing" }
    var originTitle: String {
        switch origin {
        case "missing": tr("缺少文件", "Missing")
        case "managed": tr("管理器已记录", "Managed")
        case "mixed": tr("部分已记录", "Partly managed")
        case "changed": tr("与安装记录不符", "Files changed")
        default: tr("外部安装", "External")
        }
    }
}

struct FrameworkState: Decodable {
    var checks: [FrameworkCheck]? = nil
    var needsAttention: Bool { !missing.isEmpty || checks?.contains(where: \.attention) == true }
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
    let operation: String?
    let affectedIDs: [String]?
    var unfinished: Bool { status == "pending" || status == "rolling-back" }
    var title: String {
        if kind == "frameworks" { return tr("Mac 前置", "Mac frameworks") }
        if let sources, !sources.isEmpty {
            let prefix = operation.map { operationTitle($0) + " · " } ?? ""
            return prefix + sources.joined(separator: listSeparator())
        }
        return tr("记录 ", "Record ") + String(id.prefix(8))
    }
    var label: String {
        switch status {
        case "installed": operation == nil ? tr("已安装", "Installed") : tr("已完成", "Completed")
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
        case "local-model": tr("本机 AI 分析", "On-device analysis")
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

struct AutoPortDLL: Codable, Equatable {
    let plugin: String
    let dll: String
    let interfaces: Int
}

struct AutoPort: Decodable {
    let eligible: Bool
    let reason: String?
    let plugin: String?
    let dll: String?
    let interfaces: Int?
    let zipSha256: String?
    let dlls: [AutoPortDLL]?

    var items: [AutoPortDLL] {
        if let dlls, !dlls.isEmpty { return dlls }
        if let plugin, let dll, let interfaces {
            return [AutoPortDLL(plugin: plugin, dll: dll, interfaces: interfaces)]
        }
        return []
    }

    var isMultiple: Bool {
        items.count > 1
    }

    var pluginSummary: String {
        let names = items.map(\.plugin).filter { !$0.isEmpty }
        if !names.isEmpty { return names.joined(separator: ", ") }
        return plugin ?? ""
    }
}

struct Reply: Decodable {
    var managed: [ManagedMod]? = nil
    var contents: [ManagedFile]? = nil
    var points: [RestorePoint]? = nil
    var issues: [LibraryIssue]? = nil
    var delta: [FileDelta]? = nil
    var token: String? = nil
    var affected: [String]? = nil
    var reclaim: Int64? = nil
    var inputKind: String? = nil
    var directInstall: Bool? = nil
    var aiPort: AutoPort? = nil
    var needsProjectTrust: Bool? = nil
    var trustDigest: String? = nil
    var trustLabel: String? = nil
    var recoveredCode: String? = nil
    var localReady: Bool? = nil
    var localModel: String? = nil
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
    var portProjects: [String]? = nil
    var blockers: [String]? = nil
    var packages: [Package]? = nil
    var order: [String]? = nil
    var changes: [Change]? = nil
    var details: [String]? = nil
    var history: [Record]? = nil
    var damagedRecords: [String]? = nil
    var report: Report? = nil
    var status: [String]? = nil
    var warnings: [String]? = nil
    var port: PortReport? = nil
    var frameworks: FrameworkState? = nil
    var conflict: Bool? = nil
    var cancelled: Bool? = nil

    var isCancelled: Bool {
        cancelled == true || message == "已取消操作" || message == "Operation cancelled"
    }

    mutating func includeWarnings(_ notes: [String]) {
        guard !notes.isEmpty else { return }
        var seen = Set<String>()
        warnings = (notes + (warnings ?? [])).filter { seen.insert($0).inserted }
    }
}

struct Request: Encodable {
    let command, profile, source: String
    let game: String?
    var action: String? = nil
    var token: String? = nil
    var ids: [String]? = nil
    var label: String? = nil
    var point: String? = nil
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
    var zipSha256: String? = nil
    var expectedDlls: [AutoPortDLL]? = nil
    var output: String? = nil
    var project: String? = nil
    var plugin: String? = nil
    var endpoint: String? = nil
    var trustManifest: Bool? = nil
    var portTrustSha256: String? = nil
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
            // Swift tasks may resume on a different worker after draining stderr.
            // Register before launch so a fast exit never depends on that worker's run loop.
            let exited = DispatchGroup()
            exited.enter()
            process.terminationHandler = { _ in exited.leave() }
            do {
                try process.run()
            } catch {
                exited.leave()
                throw error
            }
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
            await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
                exited.notify(queue: .global()) { done.resume() }
            }
            if cancellation?.cancelled == true && process.terminationReason == .uncaughtSignal {
                return Reply(ok: false, message: tr("已取消操作", "Operation cancelled"), cancelled: true)
            }
            guard process.terminationStatus == 0 else {
                if var decoded = try? JSONDecoder().decode(Reply.self, from: data) {
                    if !errorText.isEmpty {
                        decoded.details = (decoded.details ?? []) + [String(errorText.suffix(1600))]
                    }
                    return decoded
                }
                let raw = (errorText.isEmpty ? String(decoding: data, as: UTF8.self) : errorText)
                    .trimmingCharacters(in: .whitespacesAndNewlines)
                let exitLine = tr("子进程退出状态：\(process.terminationStatus)",
                                  "Subprocess exit status: \(process.terminationStatus)")
                let details = raw.isEmpty ? [exitLine] : [exitLine, String(raw.suffix(1600))]
                return Reply(
                    ok: false,
                    message: tr("操作未能完成。请点击「详情」展开技术详情查看日志。",
                                "The operation failed. Click Details to inspect the technical log."),
                    details: details
                )
            }
            if errorText.isEmpty { return try JSONDecoder().decode(Reply.self, from: data) }
            // The bridge also reports structured failures with exit status zero.
            var decoded = try JSONDecoder().decode(Reply.self, from: data)
            if !decoded.ok {
                decoded.details = (decoded.details ?? []) + [String(errorText.suffix(1600))]
            }
            return decoded
        } catch {
            return Reply(
                ok: false,
                message: tr("无法运行后台操作。请点击「详情」查看技术原因。",
                            "Could not run the operation. Click Details for technical information."),
                details: [error.localizedDescription]
            )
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
    @Published var appearance: AppAppearance {
        didSet {
            UserDefaults.standard.set(appearance.rawValue, forKey: "app-appearance")
            appearance.apply()
        }
    }
    @Published var section: SidebarSection = .overview
    @Published var searchFocusToken = 0
    @Published var operationStartedAt: Date? = nil

    @Published private(set) var profile: Profile {
        didSet { UserDefaults.standard.set(profile.rawValue, forKey: "profile") }
    }
    @Published private(set) var source: String {
        didSet {
            UserDefaults.standard.set(source, forKey: "source")
            if source != oldValue { clearCatalog() }
        }
    }
    @Published private(set) var game: String? {
        didSet { UserDefaults.standard.set(game, forKey: "game-\(profile.rawValue)") }
    }
    @Published private(set) var packages: [Package] = []
    @Published var selected: Set<String> = [] {
        didSet { if selected != oldValue { invalidatePreview() } }
    }
    @Published var required: Set<String> = [] {
        didSet { if required != oldValue { invalidatePreview() } }
    }
    @Published var showManager = false
    @Published var managerStart = "mods"
    @Published var managerFocus: String?
    @Published var managed: [ManagedMod] = []
    func openManager(_ page: String = "mods", focus: String? = nil) {
        guard busy == nil else { return }
        managerStart = page
        managerFocus = focus
        showManager = true
    }

    @Published var guideStep = 0
    @Published var showGuide = !UserDefaults.standard.bool(forKey: "welcome-completed")
    @Published private(set) var damagedRecords: [String] = []
    @Published var imported: [String] = [] {
        didSet {
            if imported != oldValue {
                UserDefaults.standard.set(imported, forKey: "imported-\(profile.rawValue)")
                invalidatePreview()
            }
        }
    }
    @Published var doctor: Reply? = nil
    @Published private(set) var preview: Reply? = nil
    @Published var records: [Record] = []
    @Published private(set) var historyKnown = false
    @Published var notificationNotice: String?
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
        section = .history
    }
    func focusLibrarySearch() {
        section = .library
        searchFocusToken += 1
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
    @Published var showTools = false {
        didSet {
            if showTools {
                section = .settings
                showTools = false
            }
        }
    }
    @Published var showError = false {
        didSet {
            if showError { showTechnicalDetails = false }
        }
    }
    @Published var showTechnicalDetails = false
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
    static let localProvider = "NightCity Local"
    @Published var aiProvider = Model.localProvider
    @Published var aiModel = "NightCity Port Lite 0.1"
    @Published var dllReply: Reply?
    @Published var localModelReply: Reply?
    @Published var localSourceOnly = true
    @Published var confirmModelDownload = false
    @Published var macPortTask: MacPortTask = .convertMod
    @Published var dllReplyTask: MacPortTask? = nil
    @Published var portReplyTask: MacPortTask? = nil
    var onDevice: Bool { aiProvider == Self.localProvider }
    var localWeightsPresent: Bool {
        if let ready = localModelReply?.localReady { return ready }
        guard let resources = Bundle.main.resourceURL else { return false }
        return FileManager.default.fileExists(atPath: resources.appendingPathComponent("PortLite/model.safetensors").path)
    }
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
        let material = ["generate", "autoPort"].contains(pendingAIConsent)
            ? tr("脚本或片段、接口声明、文件布局、SDK 头文件列表、示例和生成的代码（不会上传 DLL 或资源文件本身）",
                 "scripts or excerpts, declarations, file layout, SDK header names, examples and generated code (DLL and resource files themselves are not uploaded)")
            : tr("所选项目源码、脚本或片段及修改草稿", "selected source files, scripts or excerpts and proposed edits")
        let multiPlugins = (pendingAIConsent == "autoPort" && dllReply?.aiPort?.isMultiple == true)
            ? (dllReply?.aiPort?.pluginSummary ?? "") : ""
        let extra = multiPlugins.isEmpty ? ""
            : "\n\n" + tr("待逐个自动移植插件：\(multiPlugins)。",
                          "Plugins to port sequentially: \(multiPlugins).")
        return tr("接收方 \(destination) · \(aiModel)\n\n将发送\(material)，以及插件名、游戏版本、审阅意见和编译错误。本次任务可能发起多轮请求。云端费用及数据保留由服务商决定。仅发送你有权分享的内容。",
                  "Destination \(destination) · \(aiModel)\n\nThis task can send \(material), plugin name, game version, review notes and compiler errors over several requests. Provider fees and retention policies may apply. Only send material you have permission to share.") + extra
    }

    var customEndpointReady: Bool {
        aiProvider != Self.customProvider || endpointValid
    }

    var autoPortReady: Bool {
        profile == .native && !onDevice && customEndpointReady && !aiModel.isEmpty &&
            (aiProvider != "DeepSeek" || !aiKey.isEmpty) &&
            !(doctor?.path ?? game ?? "").isEmpty
    }

    func redact(_ text: String) -> String {
        var result = text
        let roots: [String?] = [game, doctor?.path, source, portOutput,
                                aiSource, customKit, FileManager.default.homeDirectoryForCurrentUser.path]
        for root in roots.compactMap({ $0 }).filter({ $0.count > 1 }).sorted(by: { $0.count > $1.count }) {
            result = result.replacingOccurrences(of: root, with: "…")
        }
        if !aiKey.isEmpty { result = result.replacingOccurrences(of: aiKey, with: "[redacted]") }
        return result.replacingOccurrences(of: #"/Users/[^/\s]+"#, with: "~", options: .regularExpression)
            .replacingOccurrences(of: #"(?i)(bearer\s+|sk-)[a-z0-9._\-]+"#, with: "[redacted]", options: .regularExpression)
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
            proposalError = answer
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
    @Published var proposalError: Reply?
    @Published var portZip: String? = nil { didSet { pendingExport = nil; dllReply = nil; clearAI() } }
    func clearAI() {
        proposalError = nil
        searchReply = nil
        draftReply = nil
        buildReply = nil
        generateReply = nil
    }

    func localOperation(_ command: String) async {
        guard busy == nil, onDevice else { return }
        var input = request(command)
        if command == "local-preview" {
            guard let folder = aiSource else { return }
            input.sourceFolder = folder
            if !localSourceOnly && profile == .native { input.zip = portZip }
            draftReply = nil
            buildReply = nil
            proposalError = nil
            busy = tr("正在校验模型并分析源码", "Verifying model and reviewing source")
        } else {
            busy = command == "local-model-download"
                ? tr("正在下载并校验模型", "Downloading and verifying model")
                : tr("正在核对模型文件", "Verifying model files")
        }
        let reply = await perform(input)
        if command == "local-preview" {
            if reply.ok { draftReply = reply } else { proposalError = reply }
        } else {
            localModelReply = reply
        }
        busy = nil
    }

    private var pendingExport: Request?
    private var exportWarnings: [String: [String]] = [:]
    var canRetryExport: Bool { profile == .native && pendingExport != nil }

    private enum DirectInstallDecision {
        case adopted
        case proceedToExport
        case stop
    }

    private func adoptDirectOriginal(_ path: String, probe: Reply) async {
        portZip = path
        portReply = nil
        pendingExport = nil
        dllReplyTask = .convertMod
        dllReply = probe
        section = .library
        await adoptExport(path)
    }

    private func probeDirectInstall(_ path: String) async -> DirectInstallDecision {
        busy = tr("正在检查原 ZIP…", "Checking original ZIP…")
        var input = request("mod-overview")
        input.zip = path
        let probe = await perform(input, cancellable: false)
        busy = nil
        guard probe.ok else {
            pendingExport = nil
            portReply = nil
            dllReplyTask = .convertMod
            dllReply = probe
            return .stop
        }
        guard probe.directInstall == true else {
            return .proceedToExport
        }
        let alert = NSAlert()
        alert.alertStyle = .informational
        alert.messageText = tr("检测到纯资源 Mod ZIP", "Archive-only mod ZIP detected")
        alert.informativeText = tr("该 ZIP 只含标准 archive 资源，可直接用原 ZIP 进入 Mac 安装预览，不复制、不解压、不重新打包；安装仍需确认。", "This ZIP contains only standard archive resources and can open directly in the Mac install preview using the original ZIP without copying, extracting, or repackaging. Installation still requires your confirmation.")
        alert.addButton(withTitle: tr("直接进入安装预览", "Open in Install Preview"))
        alert.addButton(withTitle: tr("仍导出 Mac ZIP…", "Export Mac ZIP Anyway…"))
        let cancelButton = alert.addButton(withTitle: tr("取消", "Cancel"))
        cancelButton.keyEquivalent = "\u{1b}"
        switch alert.runModal() {
        case .alertFirstButtonReturn:
            await adoptDirectOriginal(path, probe: probe)
            return .adopted
        case .alertSecondButtonReturn:
            return .proceedToExport
        default:
            return .stop
        }
    }

    func exportMod(full: Bool) async {
        guard busy == nil else { return }
        let filePanel = NSOpenPanel()
        filePanel.allowedContentTypes = full ? [.zip] : [.zip, UTType(filenameExtension: "dll") ?? .data]
        filePanel.message = full
            ? tr("选择完整 Mod ZIP，无需提取 DLL。", "Choose the full mod ZIP. Leave the DLL inside.")
            : tr("选择一个 Windows DLL 或只含该 DLL 的 ZIP", "Select one Windows DLL or a DLL-only ZIP")
        guard filePanel.runModal() == .OK, let file = filePanel.url else { return }
        if full {
            switch await probeDirectInstall(file.path) {
            case .proceedToExport:
                break
            case .adopted, .stop:
                return
            }
        }
        let destination = NSOpenPanel()
        destination.canChooseDirectories = true
        destination.canChooseFiles = false
        destination.canCreateDirectories = true
        destination.directoryURL = portOutput.map { URL(fileURLWithPath: $0) }
            ?? FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
        destination.prompt = tr("导出到此处", "Export Here")
        destination.message = tr("选择 ZIP 保存目录。不会自动安装。", "Choose where to save the ZIP. Nothing will be installed.")
        guard destination.runModal() == .OK, let folder = destination.url else { return }
        var input = Request(command: full ? "mod-export" : "dll-export", profile: "native", source: source, game: nil)
        input.zip = file.path
        input.output = folder.path
        input.portKit = customKit
        await runExport(input)
    }

    func runExport(_ input: Request) async {
        guard busy == nil else { return }
        busy = tr("正在检查输入并准备 Mac 移植包", "Checking the input and preparing a Mac package")
        defer { busy = nil }
        dllReply = nil
        portReply = nil
        pendingExport = nil
        let reply = await perform(input, cancellable: false)
        dllReplyTask = input.command == "dll-export" ? .convertDLL : .convertMod
        if reply.inputKind == "mod" {
            portZip = input.zip
            if !reply.ok { pendingExport = input }
        } else if reply.inputKind == "dll" {
            portZip = nil
            if reply.needsProjectTrust == true { pendingExport = input }
        }
        dllReply = reply
        if reply.ok, let path = reply.path {
            busy = nil
            await adoptExport(path)
        }
    }

    /// Put a freshly exported ZIP into the install preview so it can be inspected directly.
    private func adoptExport(_ path: String) async {
        let result = dllReply
        exportWarnings[path] = result?.warnings
        // Only the immediate preview needs these details. Later previews reload
        // localized warnings from a content-bound receipt in the backend.
        defer { exportWarnings[path] = nil }
        if !imported.contains(path) { imported.append(path) }
        section = .library
        feedback = result
        let scanned = await scan(switchToPreview: true, keepFeedback: true)
        if scanned, packages.contains(where: { $0.path == path && $0.errors.isEmpty }) {
            selected.insert(path)
            await prepare()
        }
        // Don't replace a subsequent scan/preview error with the successful export.
        if feedback?.ok != false {
            feedback = result
        } else {
            feedback?.includeWarnings(result?.warnings ?? [])
        }
    }

    func registerSingle() async {
        guard busy == nil else { return }
        let original = NSOpenPanel()
        original.allowedContentTypes = [.zip, UTType(filenameExtension: "dll") ?? .data]
        original.message = tr("选择原始 Windows DLL 或仅含该 DLL 的 ZIP。", "Choose the original Windows DLL or a ZIP containing just that DLL.")
        guard original.runModal() == .OK, let dll = original.url else { return }
        let mac = NSOpenPanel()
        mac.allowedContentTypes = [.zip]
        mac.message = tr("选择同一版本可信的 Mac 插件包。登记后会按 DLL 内容复用。签名检查不能证明两者行为一致。", "Choose a trusted Mac port of the same version. Future matches use the DLL contents. A signature does not prove equivalent behavior.")
        mac.prompt = tr("登记配对", "Register Pair")
        guard mac.runModal() == .OK, let package = mac.url else { return }
        busy = tr("正在核对并登记插件", "Checking and recording the pair")
        defer { busy = nil }
        pendingExport = nil
        var input = Request(command: "register-single", profile: "native", source: source, game: nil)
        input.zip = dll.path
        input.macZip = package.path
        let reply = await perform(input, cancellable: false)
        dllReplyTask = .convertDLL
        dllReply = reply
    }

    func retryExport(project: Bool) async {
        guard busy == nil, profile == .native, var input = pendingExport else { return }
        if project {
            let alert = NSAlert()
            alert.messageText = tr("信任并编译本地项目？", "Trust and build the local project?")
            var info = tr("CMake 将执行项目中的构建命令。请只编译已审查且来源可信的项目。",
                          "CMake runs build commands from the project. Continue only with reviewed, trusted sources.")
            if let reply = dllReply {
                if let label = reply.trustLabel, let digest = reply.trustDigest, !digest.isEmpty {
                    info += "\n" + tr("来源：\(label) · 源码摘要：\(digest.prefix(12))…",
                                      "Source: \(label) · Source digest: \(digest.prefix(12))…")
                }
                if !reply.message.isEmpty { info += "\n" + reply.message }
            }
            alert.informativeText = info
            alert.addButton(withTitle: tr("取消", "Cancel"))
            alert.addButton(withTitle: tr("信任并编译", "Trust and Build"))
            guard alert.runModal() == .alertSecondButtonReturn else { return }
            input.trustManifest = true
            input.portTrustSha256 = dllReply?.trustDigest
        } else {
            let picker = NSOpenPanel()
            picker.allowedContentTypes = [.zip]
            picker.message = tr("选择作者为同一版本发布的配套 Mac ZIP。仅用于这次导出。", "Select the author's Mac ZIP for the same version. Used for this export only.")
            guard picker.runModal() == .OK, let file = picker.url else { return }
            input.macZip = file.path
            input.trustManifest = false
            input.portTrustSha256 = nil
        }
        input.portKit = customKit
        await runExport(input)
    }

    func reviewDLL(_ path: String, trial: Bool = false) async {
        guard busy == nil else { return }
        pendingExport = nil
        busy = trial
            ? tr("正在本机生成、编译并验证候选插件", "Generating, compiling and testing a local candidate")
            : tr("正在本机核对 DLL", "Reviewing DLL locally")
        dllReply = nil
        var input = request(trial ? "dll-trial" : "dll-preview")
        input.zip = path
        let reply = await perform(input, cancellable: !trial)
        dllReplyTask = .inspect
        dllReply = reply
        busy = nil
    }

    func savePatch(_ patch: String, name: String = "NightCity-Port-Lite.patch") {
        let picker = NSSavePanel()
        picker.nameFieldStringValue = name
        guard picker.runModal() == .OK, let target = picker.url else { return }
        do { try patch.write(to: target, atomically: true, encoding: .utf8) }
        catch { NSAlert(error: error).runModal() }
    }

    func requestAI(_ action: String) {
        guard busy == nil, !onDevice, customEndpointReady else { return }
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
        case "autoPort": Task { await runAutoPort() }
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
        proposalError = nil
        if answer.ok {
            lastPortProject = answer.portProject
        }
        busy = nil
    }

    func runAutoPort() async {
        guard busy == nil, let pending = pendingExport, let zip = pending.zip,
              FileManager.default.fileExists(atPath: zip),
              dllReply?.aiPort?.eligible == true,
              let offer = dllReply?.aiPort,
              let zipSha256 = offer.zipSha256, !zipSha256.isEmpty,
              !offer.items.isEmpty else { return }
        guard autoPortReady else {
            let readyMessage = profile == .native
                ? tr("自动移植尚未就绪：请确认游戏目录，并在“AI 源码移植”中选择 LM Studio、DeepSeek 或自定义模型并填写模型 ID。",
                     "Auto-port is not ready: confirm the game folder, then choose LM Studio, DeepSeek or a custom model with a model ID in AI source porting.")
                : tr("自动移植仅适用于「Steam Mac 原生版」。请到「设置」切换版本模式后再试。",
                     "Auto-port requires Steam Mac Native. Switch the game mode in Settings and try again.")
            feedback = Reply(ok: false, message: readyMessage)
            showError = true
            return
        }
        let multiple = offer.isMultiple
        let summary = offer.pluginSummary
        busy = multiple
            ? tr("正在用 AI 自动移植未知 DLL（\(summary)）并编译（可能需要几分钟）",
                 "Generating and compiling Mac ports for unknown DLLs (\(summary), may take minutes)")
            : tr("正在用 AI 自动移植未知 DLL 并编译（可能需要几分钟）",
                 "Generating and compiling a Mac port for the unknown DLL (may take minutes)")
        let previous = dllReply
        let originTask = dllReplyTask ?? .convertMod
        var input = request("ai-generate")
        input.zip = zip
        input.zipSha256 = zipSha256
        input.expectedDlls = offer.items
        input.provider = aiProvider
        input.aiModel = aiModel
        input.apiKey = aiProvider == "DeepSeek" ? aiKey : (aiProvider == Self.customProvider ? aiKey : nil)
        input.endpoint = aiProvider == Self.customProvider
            ? aiEndpoint.trimmingCharacters(in: .whitespacesAndNewlines) : nil
        input.reviewNote = aiReview
        input.output = pending.output ?? portOutput
        var answer = await perform(input)
        proposalError = nil
        if answer.ok, answer.path != nil {
            answer.includeWarnings([
                multiple
                    ? tr("这些插件（\(summary)）由 AI 根据 REDscript 接口声明自动移植，仅通过本地编译与加载器检查；Windows 行为与游戏内加载尚未验证。",
                         "These plugins (\(summary)) were ported by AI from REDscript interface declarations. They passed only local compilation and loader checks; Windows behavior and in-game loading are not verified.")
                    : tr("此插件由 AI 根据 REDscript 接口声明自动移植，仅通过本地编译与加载器检查；Windows 行为与游戏内加载尚未验证。",
                         "This plugin was ported by AI from REDscript interface declarations. It passed only local compilation and loader checks; Windows behavior and in-game loading are not verified.")
            ])
            if let blockers = answer.blockers, !blockers.isEmpty {
                answer.includeWarnings(blockers)
            }
            generateReply = answer
            lastPortProject = answer.portProject
            pendingExport = nil
            dllReplyTask = originTask
            dllReply = answer
            busy = nil
            if let path = answer.path { await adoptExport(path) }
            return
        }
        generateReply = answer
        var failure = answer
        failure.inputKind = "mod"
        failure.aiPort = previous?.aiPort
        dllReplyTask = originTask
        dllReply = failure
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
                proposalError = answer
            }
        }
        busy = nil
    }

    @Published var portReply: Reply? = nil
    private var started = false

    init() {
        let store = UserDefaults.standard
        appearance = AppAppearance(rawValue: store.string(forKey: "app-appearance") ?? "") ?? .system
        let savedProfile = Profile(rawValue: store.string(forKey: "profile") ?? "") ?? .crossover
        profile = savedProfile
        imported = store.stringArray(forKey: "imported-\(savedProfile.rawValue)") ?? []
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

    private struct PreviewContext: Equatable {
        let source: String
        let profile: Profile
        let game: String?
        let files, required: [String]
    }
    private var previewContext: PreviewContext?
    private var currentContext: PreviewContext {
        PreviewContext(source: source, profile: profile, game: doctor?.path ?? game,
                       files: packages.filter { selected.contains($0.path) && $0.errors.isEmpty }.map(\.path),
                       required: required.sorted())
    }
    var canModifyGame: Bool { busy == nil && historyKnown && !needsRecovery && damagedRecords.isEmpty }
    var canPrepare: Bool {
        canModifyGame && !selected.isEmpty && Set(currentContext.files) == selected
    }
    var activeChanges: [Change] {
        guard preview?.ok == true, previewContext == currentContext else { return [] }
        return preview?.changes ?? []
    }
    var canInstall: Bool { canPrepare && !activeChanges.isEmpty }

    func notificationUnavailable(forCompletion: Bool, disable: Bool = true) {
        let defaults = UserDefaults.standard
        if disable { defaults.set(false, forKey: "notify-system") }
        notificationNotice = disable
            ? tr("系统通知未获授权或不可用。请在「系统设置 → 通知」中允许本应用发送通知后再开启。",
                 "Notifications are unavailable. Allow this app in System Settings → Notifications, then enable this option again.")
            : tr("本次系统通知发送失败。", "The macOS notification could not be sent.")
        if forCompletion && defaults.bool(forKey: "notify-in-dock") && !NSApp.isActive {
            NSApp.requestUserAttention(.informationalRequest)
        }
    }

    private func postBackgroundCompletionNotification(ok: Bool) {
        guard Bundle.main.bundleIdentifier != nil else {
            notificationUnavailable(forCompletion: true)
            return
        }
        Task {
            let center = UNUserNotificationCenter.current()
            let settings = await center.notificationSettings()
            guard UserDefaults.standard.bool(forKey: "notify-system") else { return }
            guard settings.authorizationStatus == .authorized || settings.authorizationStatus == .provisional else {
                notificationUnavailable(forCompletion: true)
                return
            }
            let content = UNMutableNotificationContent()
            content.title = appName
            content.body = ok
                ? tr("后台操作已完成。", "Background operation finished.")
                : tr("后台操作未完成，请返回应用查看详情。", "Background operation needs attention. Open the app for details.")
            content.sound = .default
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil)
            do { try await center.add(request) }
            catch { notificationUnavailable(forCompletion: true, disable: false) }
        }
    }

    func perform(_ request: Request, cancellable: Bool = true) async -> Reply {
        if request.command != "scan" && request.command != "doctor" { feedback = nil }
        cancellation.reset()
        cancelEnabled = cancellable
        let id = UUID()
        operationID = id
        operationStartedAt = Date()
        progress = nil
        let reply = await Backend.call(request, cancellation: cancellation) { [weak self] event in
            Task { @MainActor [weak self] in
                guard let self, self.operationID == id else { return }
                self.progress = event
                if event.phase == "commit" || event.phase == "restore" { self.cancelEnabled = false }
            }
        }
        if operationID == id {
            operationID = nil
            operationStartedAt = nil
        }
        let notableCommands = ["install", "setup-native", "rollback", "reset", "port",
                               "ai-generate", "ai-build", "mod-export", "dll-export"]
        if notableCommands.contains(request.command) && !reply.isCancelled {
            if !NSApp.isActive {
                if UserDefaults.standard.bool(forKey: "notify-system") {
                    postBackgroundCompletionNotification(ok: reply.ok)
                } else if UserDefaults.standard.bool(forKey: "notify-in-dock") {
                    NSApp.requestUserAttention(.informationalRequest)
                }
            }
            let announcement = reply.ok
                ? tr("操作完成", "Operation completed")
                : tr("操作未完成，请检查提示", "Operation needs attention")
            AccessibilityNotification.Announcement(announcement).post()
        }
        progress = nil
        cancelEnabled = false
        if !reply.ok { feedback = reply }
        if ["install", "rollback", "reset", "setup-native"].contains(request.command) {
            // Even a failed write may have started a journal or downloaded a framework.
            maintenanceReply = nil
            let history = reply.ok ? reply : await Backend.call(self.request("history"))
            if history.ok, let entries = history.history {
                damagedRecords = history.damagedRecords ?? []
                records = entries
                frameworkState = history.frameworks
                historyKnown = true
            } else {
                historyKnown = false
            }
            if needsRecovery { showRecovery() }
        }
        return reply
    }

    func refreshStorage(clear: Bool = false) async {
        guard busy == nil else { return }
        busy = tr("正在核对缓存和备份", "Checking downloads and backups")
        if clear { maintenanceReply = nil }
        // clear-cache reports the newly measured usage after cleanup.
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
        guard busy != nil && cancelEnabled else { return }
        cancelEnabled = false
        cancellation.cancel()
    }

    func request(_ command: String) -> Request {
        let kitCommands = ["port", "ai-generate", "ai-propose", "ai-build"]
        // Pin operations to the checked root, even when auto-detection would now find another game.
        let root = command == "doctor" ? game : (doctor?.path ?? game)
        return Request(command: command, profile: profile.rawValue, source: source, game: root,
                       portKit: kitCommands.contains(command) ? customKit : nil)
    }

    func start() async {
        guard !started else { return }
        started = true
        appearance.apply()
        if UserDefaults.standard.bool(forKey: "notify-system") {
            Task {
                guard Bundle.main.bundleIdentifier != nil else {
                    notificationUnavailable(forCompletion: false)
                    return
                }
                let settings = await UNUserNotificationCenter.current().notificationSettings()
                if settings.authorizationStatus != .authorized && settings.authorizationStatus != .provisional {
                    notificationUnavailable(forCompletion: false)
                }
            }
        }
        if !showGuide { await checkGame(preserveUI: true) }
    }

    func finishGuide(openStatus: Bool) {
        guard busy == nil else { return }
        UserDefaults.standard.set(true, forKey: "welcome-completed")
        showGuide = false
        if openStatus { section = .status }
        if needsRecovery { showRecovery() }
        if !damagedRecords.isEmpty { section = .history }
        if doctor == nil { Task { await checkGame(preserveUI: true) } }
    }

    func refreshForLanguage() async {
        clearReplies()
        resetPreview()
        maintenanceReply = nil
        updateReply = nil
        localModelReply = nil
        notificationNotice = nil
        await checkGame(preserveUI: true)
    }

    func clearReplies() {
        dllReply = nil
        dllReplyTask = nil
        portReplyTask = nil
        draftReply = nil
        buildReply = nil
        generateReply = nil
        searchReply = nil
        portReply = nil
        portActionReply = nil
        proposalError = nil
    }

    private func invalidatePreview() {
        replacementsOnly = false
        confirmInstall = false
        previewContext = nil
        preview = nil
    }

    func resetPreview() {
        invalidatePreview()
        feedback = nil
    }

    private func clearCatalog() {
        resetPreview()
        packages = []
        managed = []
        selected.removeAll()
    }

    private func clearGameState() {
        clearCatalog()
        doctor = nil
        historyKnown = false
        damagedRecords = []
        records = []
        historySearch = ""
        historyFilter = "all"
        frameworkState = nil
        maintenanceReply = nil
        pendingRollback = nil
        setupConflict = nil
        confirmSetup = false
        confirmReset = false
        confirmPlay = false
    }

    func setProfile(_ value: Profile) async {
        guard busy == nil, profile != value else { return }
        clearGameState()
        pendingExport = nil
        clearReplies()
        clearAI()
        if value != .native { aiProvider = Self.localProvider; aiKey = ""; aiReview = "" }
        profile = value
        imported = UserDefaults.standard.stringArray(forKey: "imported-\(value.rawValue)") ?? []
        game = UserDefaults.standard.string(forKey: "game-\(value.rawValue)")
        required.removeAll()
        await checkGame()
    }

    func setGame(_ value: String?) async {
        guard busy == nil else { return }
        if game != value { clearGameState() }
        clearAI()
        game = value
        await checkGame()
    }

    func checkGame(preserveUI: Bool = false) async {
        guard busy == nil else { return }
        busy = tr("正在检查游戏", "Checking game files")
        let answer = await perform(request("doctor"))
        busy = nil
        // A completed check may report ok=false for missing Mac frameworks. Its history is still valid.
        guard !answer.isCancelled, let history = answer.history, let root = answer.path, !root.isEmpty else {
            clearGameState()
            if !answer.isCancelled && !imported.isEmpty {
                await scan(switchToPreview: false, keepFeedback: true)
            }
            feedback = answer.ok ? Reply(ok: false, message: tr("无法核对安装记录，请重新检查游戏。",
                                                                   "Could not verify installation history. Check the game again.")) : answer
            return
        }
        if let previous = doctor?.path, previous != root { clearGameState() }
        if !preserveUI || !answer.ok { feedback = answer }
        doctor = answer
        historyKnown = true
        damagedRecords = answer.damagedRecords ?? []
        records = history
        maintenanceReply = nil
        if needsRecovery { showRecovery() }
        frameworkState = answer.frameworks
        await scan(switchToPreview: false, keepFeedback: true)
    }

    func refreshStatus() async {
        guard busy == nil else { return }
        busy = tr("正在刷新更新状态", "Checking update status")
        let answer = await perform(request("status"))
        feedback = answer
        busy = nil
        guard answer.ok, !answer.isCancelled, answer.path == doctor?.path, let history = answer.history else { return }
        frameworkState = answer.frameworks
        if let lines = answer.status { doctor?.status = lines }
        if let report = answer.report { doctor?.report = report }
        damagedRecords = answer.damagedRecords ?? []
        records = history
        invalidatePreview()
    }

    func setupNative(takeover: Bool = false, trustManifest: Bool = false) async {
        guard canModifyGame, profile == .native else { return }
        resetPreview()
        busy = tr("正在配置 Mac 前置（首次会下载前置包，网络慢时可稍后重试或离线放置前置 ZIP）",
                  "Installing Mac frameworks (first time downloads the packages; slow networks can retry later or use offline ZIPs)")
        var input = request("setup-native")
        retryTrustedManifest = trustManifest
        input.trustManifest = trustManifest
        if takeover { input.takeover = true }
        let answer = await perform(input)
        busy = nil
        if answer.conflict == true { setupConflict = answer }
        feedback = answer
        if answer.ok { await checkGame(preserveUI: true) }
    }

    func resetAll() async {
        guard canModifyGame else { return }
        busy = tr("正在回退全部安装", "Rolling back all installations")
        let answer = await perform(request("reset"), cancellable: false)
        resetPreview()
        feedback = answer
        busy = nil
        if answer.ok { await checkGame(preserveUI: true) }
    }

    func analyzePort() async {
        guard busy == nil, let zip = portZip else { return }
        let task = macPortTask
        portReply = nil
        portActionReply = nil
        busy = tr("正在分析接口差异", "Comparing native interfaces")
        var input = request("port")
        input.portAction = "analyze"
        input.zip = zip
        let reply = await perform(input)
        portReplyTask = task
        portReply = reply
        busy = nil
    }

    func classifyPort() async {
        guard busy == nil, let zip = portZip else { return }
        let task = macPortTask
        if profile == .native {
            busy = tr("正在检查文件与接口", "Inspecting files and interfaces")
            var input = request("mod-overview")
            input.zip = zip
            portReply = nil
            pendingExport = nil
            let reply = await perform(input)
            dllReplyTask = task
            dllReply = reply
            busy = nil
            return
        }
        portReply = nil
        portActionReply = nil
        busy = tr("正在识别 Mod 类型", "Classifying mod")
        var input = request("port")
        input.portAction = "classify"
        input.zip = zip
        let reply = await perform(input)
        portReplyTask = task
        portReply = reply
        busy = nil
    }

    func registerPort(_ macZip: String) async {
        guard busy == nil, let zip = portZip else { return }
        let task = macPortTask
        busy = tr("正在核对配套发行包", "Checking the paired release")
        var input = request("port")
        input.portAction = "register"
        input.zip = zip
        input.macZip = macZip
        let reply = await perform(input)
        portReplyTask = task
        portReply = reply
        busy = nil
    }

    func packagePort(exportPartial: Bool = false) async {
        guard busy == nil, let zip = portZip else { return }
        let task = macPortTask
        if profile == .native && !exportPartial {
            switch await probeDirectInstall(zip) {
            case .proceedToExport:
                break
            case .adopted, .stop:
                return
            }
            var input = Request(command: "mod-export", profile: "native", source: source, game: nil)
            input.zip = zip
            input.output = portOutput
            input.portKit = customKit
            await runExport(input)
            return
        }
        busy = tr("正在生成 Mac 版安装包（首次含编译，可能需要几分钟）", "Building Mac package. Compilation can take a few minutes.")
        var input = request("port")
        input.portAction = "package"
        input.exportPartial = exportPartial
        input.zip = zip
        input.output = portOutput
        let reply = await perform(input)
        portReplyTask = task
        portReply = reply
        busy = nil
    }

    @discardableResult
    func scan(switchToPreview: Bool = true, keepFeedback: Bool = false) async -> Bool {
        guard busy == nil else { return false }
        if switchToPreview { section = .library }
        busy = tr("正在扫描 ZIP", "Scanning ZIP archives")
        var input = request("scan")
        input.files = imported
        let answer = await perform(input)
        busy = nil
        guard !answer.isCancelled else { return false }
        invalidatePreview()
        // A completed scan is authoritative, even when it finds nothing. Keep the
        // old catalog from lingering after e.g. the last imported ZIP was removed.
        packages = answer.packages ?? []
        managed = answer.managed ?? []
        selected.formIntersection(packages.filter { $0.errors.isEmpty }.map(\.path))
        if !keepFeedback || !answer.ok { feedback = answer }
        return answer.ok
    }

    /// Remove an imported ZIP from the library without deleting the file. Clear
    /// the row immediately (so it cannot stay selectable while the scan runs),
    /// then let a completed scan replace the catalog with the authoritative list.
    func removeImported(_ path: String) async {
        imported.removeAll { $0 == path }
        selected.remove(path)
        packages.removeAll { $0.path == path }
        resetPreview()
        await scan()
    }

    func locateImported(_ path: String) {
        guard busy == nil, imported.contains(path) else { return }
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.zip]
        picker.message = tr("重新选择移动后的 ZIP。", "Locate the ZIP in its new folder.")
        guard picker.runModal() == .OK, let replacement = picker.url?.path else { return }
        var paths = imported.filter { $0 != path }
        if !paths.contains(replacement) { paths.append(replacement) }
        selected.remove(path)
        packages.removeAll { $0.path == path }
        imported = paths
        Task { await scan() }
    }

    func prepare() async {
        guard canPrepare else { return }
        let context = currentContext
        resetPreview()
        section = .library
        busy = tr("正在核对依赖和已安装文件", "Checking dependencies and installed files")
        var input = request("plan")
        input.files = context.files
        input.required = context.required
        var answer = await perform(input)
        busy = nil
        guard context == currentContext, !answer.isCancelled else { return }
        answer.includeWarnings(context.files.flatMap { exportWarnings[$0] ?? [] })
        previewContext = context
        preview = answer
    }

    func install(replace: Bool) async {
        guard canInstall, let context = previewContext else { return }
        busy = tr("正在安装及备份", "Installing files and saving backups")
        var input = request("install")
        input.files = context.files
        input.required = context.required
        input.replace = replace
        input.expected = activeChanges
        var answer = await perform(input, cancellable: false)
        answer.includeWarnings(context.files.flatMap { exportWarnings[$0] ?? [] })
        invalidatePreview()
        if answer.ok {
            historySearch = ""
            historyFilter = "all"
            section = .history
        }
        feedback = answer
        busy = nil
        if answer.ok { await scan(switchToPreview: false, keepFeedback: true) }
    }

    func rollback(_ record: Record) async {
        guard busy == nil, historyKnown, !needsRecovery || record.unfinished,
              records.contains(where: { $0.id == record.id && $0.status == record.status && $0.status != "rolled-back" }) else { return }
        busy = tr("正在回退所选安装", "Rolling back installation")
        var input = request("rollback")
        input.transaction = record.id
        let answer = await perform(input, cancellable: false)
        resetPreview()
        feedback = answer
        busy = nil
        if answer.ok {
            if !needsRecovery && historyFilter == "unfinished" { historyFilter = "all" }
            await checkGame(preserveUI: true)
        }
    }

    func play() async {
        guard canModifyGame, doctor?.ok == true else { return }
        busy = tr("正在启动或运行游戏", "Launching game")
        feedback = await perform(request("play"), cancellable: false)
        busy = nil
    }

    func selectFolder(forGame: Bool) {
        guard busy == nil else { return }
        let picker = NSOpenPanel()
        picker.canChooseDirectories = true
        picker.canChooseFiles = false
        picker.canCreateDirectories = !forGame
        picker.prompt = tr("选择", "Choose")
        picker.message = forGame
            ? tr("请选择游戏根目录。", "Select the game root directory.")
            : tr("请选择存放 Mods 的来源文件夹。", "Select the folder containing your mods.")
        let initial = forGame ? game ?? doctor?.path : source
        if let initial { picker.directoryURL = URL(fileURLWithPath: initial) }
        guard picker.runModal() == .OK, let path = picker.url?.path else { return }
        if forGame {
            Task { await setGame(path) }
        } else {
            source = path
            Task { await scan(switchToPreview: section == .library) }
        }
    }

    @discardableResult
    func selectPortZIP() -> Bool {
        guard busy == nil else { return false }
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.zip]
        picker.allowsMultipleSelection = false
        picker.canChooseDirectories = false
        picker.message = tr("选择要转换的 Mod ZIP。", "Choose a mod ZIP to prepare for Mac.")
        guard picker.runModal() == .OK, let path = picker.url?.path else { return false }
        portZip = path
        portReply = nil
        return true
    }

    func selectZIPs() {
        guard busy == nil else { return }
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.zip]
        picker.allowsMultipleSelection = true
        picker.canChooseDirectories = false
        picker.message = tr("选择要加入队列的 Mod ZIP。", "Select one or more ZIP archives.")
        let preferred = URL(fileURLWithPath: source).appendingPathComponent("mods")
        if FileManager.default.fileExists(atPath: preferred.path) { picker.directoryURL = preferred }
        guard picker.runModal() == .OK else { return }
        importZIPs(picker.urls)
    }

    func importZIPs(_ urls: [URL]) {
        guard busy == nil else { return }
        filter = ""
        packageState = "all"
        section = .library
        let paths = urls.map(\.path)
        for path in paths where !imported.contains(path) { imported.append(path) }
        Task {
            guard await scan() else { return }
            let valid = packages.filter { paths.contains($0.path) && $0.errors.isEmpty }
            selected.formUnion(valid.map(\.path))
        }
    }
}

struct InstallerView: View {
    @ObservedObject var model: Model
    @AppStorage("hide-local-paths") private var hidePaths = false
    @AppStorage("include-beta") private var includeBeta = false
    @AppStorage("notify-in-dock") private var dockAlert = false
    @AppStorage("notify-system") private var systemNotify = false
    @AppStorage("library-sort-name") private var sortByName = false
    @FocusState private var searchFocused: Bool

    private func redact(_ text: String) -> String { model.redact(text) }
    private func display(_ text: String) -> String { hidePaths ? redact(text) : text }

    private func requestSystemNotificationAuthorization() {
        model.notificationNotice = nil
        guard Bundle.main.bundleIdentifier != nil else {
            model.notificationUnavailable(forCompletion: false)
            return
        }
        Task {
            let granted = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])
            if granted != true && systemNotify { model.notificationUnavailable(forCompletion: false) }
        }
    }

    private func copyToPasteboard(_ text: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }

    // Export only known fields. Do not include free-form logs, source, file names or credentials.
    private var diagnosticSummary: String {
        let os = ProcessInfo.processInfo.operatingSystemVersion
        let build = buildNumberString.isEmpty ? "unknown" : buildNumberString
        let states = ["installed", "updatable", "available", "invalid", "unknown"]
        let counts = states.map { state in "\(state)=\(model.packages.filter { $0.state == state }.count)" }
        let verdict = model.doctor?.report?.verdict ?? "unknown"
        let status = ["ok", "mismatch", "missing"].contains(verdict) ? verdict : "unknown"
        return [
            "\(appName) · \(appVersionLabel) · Build \(build)",
            "macOS \(os.majorVersion).\(os.minorVersion).\(os.patchVersion) · \(hostArchitecture)",
            "Appearance = \(model.appearance.rawValue)",
            "Profile = \(model.profile.rawValue)",
            "Compatibility = \(status)",
            counts.joined(separator: "  "),
            "Transactions = \(model.records.count)",
            "Interrupted = \(model.records.filter(\.unfinished).count)"
        ].joined(separator: "\n")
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

    private var sidebarSelection: Binding<SidebarSection?> {
        Binding(
            get: { model.section },
            set: { if let target = $0 { model.section = target } }
        )
    }

    private func card<Content: View>(@ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            content()
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(panel, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(divider))
    }

    private func pageTitle(_ title: String, subtitle: String? = nil) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title)
                .font(.title2.weight(.semibold))
                .accessibilityAddTraits(.isHeader)
            if let subtitle {
                Text(subtitle)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func warningLabels(_ warnings: [String]) -> some View {
        ForEach(Array(warnings.enumerated()), id: \.offset) { _, warning in
            Label(display(warning), systemImage: "exclamationmark.triangle.fill")
                .font(.subheadline.weight(.semibold)).foregroundStyle(Color.orange)
                .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
        }
    }

    @ViewBuilder private func replyNotes(_ reply: Reply) -> some View {
        warningLabels(reply.warnings ?? [])
        if !reply.ok && !(reply.details ?? []).isEmpty {
            Button(tr("详情", "Details")) {
                model.feedback = reply
                model.showError = true
            }
            .buttonStyle(.link)
            .disabled(model.busy != nil)
        }
    }

    private var errorPanel: some View {
        let feedback = model.feedback
        let isWarningOnly = feedback?.ok == true
        let warnings = feedback?.warnings ?? []
        let details = feedback?.details ?? []
        let combined = ([feedback?.message ?? ""] + warnings + details)
            .filter { !$0.isEmpty }
            .joined(separator: "\n")

        return VStack(alignment: .leading, spacing: 14) {
            Label(
                isWarningOnly ? tr("操作提示与警告", "Warnings and notes") : tr("操作详情", "Operation details"),
                systemImage: "exclamationmark.triangle"
            )
            .font(.title2.bold())
            .foregroundStyle(isWarningOnly ? Color.primary : Color.orange)
            .accessibilityAddTraits(.isHeader)

            ScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    Text(verbatim: display(feedback?.message ?? ""))
                        .font(.body)
                        .fixedSize(horizontal: false, vertical: true)
                        .textSelection(.enabled)
                    warningLabels(warnings)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(minHeight: 50, maxHeight: 175)

            if !details.isEmpty {
                DisclosureGroup(tr("技术详情", "Technical details"), isExpanded: $model.showTechnicalDetails) {
                    ScrollView {
                        Text(verbatim: display(details.joined(separator: "\n")))
                            .font(.system(.caption, design: .monospaced))
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .textSelection(.enabled)
                    }
                    .frame(minHeight: 100, maxHeight: 180)
                    .padding(10)
                    .background(panel, in: RoundedRectangle(cornerRadius: 8))
                    .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(divider))
                }
            }

            HStack {
                Button(tr("复制并隐藏常用路径", "Copy with common paths hidden")) {
                    copyToPasteboard(redact(combined))
                }
                Spacer()
                Button(tr("关闭", "Close")) { model.showError = false }
                    .keyboardShortcut(.defaultAction)
            }
        }
        .padding(24)
        .frame(width: 560)
    }

    var body: some View {
        NavigationSplitView {
            List(SidebarSection.allCases, selection: sidebarSelection) { item in
                HStack(spacing: 8) {
                    Label(item.title, systemImage: item.icon)
                    Spacer(minLength: 4)
                    if item == .library && !model.selected.isEmpty {
                        Text("\(model.selected.count)")
                            .font(.caption2.monospacedDigit().weight(.semibold))
                            .padding(.horizontal, 6)
                            .padding(.vertical, 1)
                            .background(accent.opacity(0.18), in: Capsule())
                            .foregroundStyle(accent)
                    } else if item == .history && model.needsRecovery {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .font(.caption)
                            .foregroundStyle(Color.orange)
                            .accessibilityLabel(tr("有未完成的操作记录", "Interrupted record needs recovery"))
                    }
                }
                .tag(item)
                .accessibilityLabel(item.title)
            }
            .listStyle(.sidebar)
            .navigationSplitViewColumnWidth(min: 185, ideal: 210, max: 250)
        } detail: {
            VStack(spacing: 0) {
                header
                if !model.historyKnown && model.busy == nil {
                    Label(unknownHistoryText, systemImage: "exclamationmark.triangle")
                        .font(.subheadline).foregroundStyle(.orange).padding(.vertical, 8)
                } else if !model.damagedRecords.isEmpty {
                    HStack {
                        Label(tr("有安装记录无法读取。安装和全部回退已暂停。", "Unreadable records. Installation and bulk rollback are paused."),
                              systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                        Spacer()
                        Button(tr("查看记录", "Review history")) { model.section = .history }
                    }.padding(.horizontal, 22).padding(.vertical, 9)
                } else if model.needsRecovery {
                    HStack {
                        Label(tr("上次操作中断。请先核对安装记录并回退，避免覆盖文件。",
                                 "An operation was interrupted. Review and roll it back before continuing."),
                              systemImage: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                        Spacer()
                        Button(tr("查看未完成记录", "Review interrupted work")) { model.showRecovery() }
                    }
                    .font(.subheadline).padding(.horizontal, 22).padding(.vertical, 9)
                    .background(Color.orange.opacity(0.10))
                }
                Rectangle().fill(divider).frame(height: 1)
                detailSectionView
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                Rectangle().fill(divider).frame(height: 1)
                footer
            }
            .background(windowBackground)
        }
        .frame(minWidth: 860, minHeight: 600)
        .preferredColorScheme(model.appearance.colorScheme)
        .tint(accent)
        .environment(\.locale, Locale(identifier: model.language == "zh" ? "zh-Hans" : "en"))
        .onAppear { model.appearance.apply() }
        .onChange(of: model.searchFocusToken) { _, _ in
            searchFocused = true
        }
        .task { await model.start() }
        .alert(tr("清理已验证的下载缓存？", "Clear verified downloads?"), isPresented: $model.confirmClear) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("清理", "Clear"), role: .destructive) { Task { await model.refreshStorage(clear: true) } }
        } message: {
            Text(tr("仅移除与内置校验值匹配的前置下载包。保留备份、安装记录和来源文件。以后可能需要重新下载。",
                    "Only downloaded framework ZIPs matching the built-in checksums will be removed. Backups, history and source files stay in place. Future setup may need to download these files again."))
        }
        .alert(tr("下载离线模型？", "Download offline model?"), isPresented: $model.confirmModelDownload) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("下载并校验", "Download and verify")) { Task { await model.localOperation("local-model-download") } }
        } message: {
            Text(tr("约 876 MB。先连接 Hugging Face，失败时尝试 ModelScope。只下载固定版本的模型和分词器，不发送项目文件。",
                    "About 876 MB from Hugging Face with ModelScope as a fallback. Only pinned model and tokenizer files are downloaded. No project files are sent."))
        }
        .sheet(isPresented: $model.showManager) {
            LibraryScreen(model: model).interactiveDismissDisabled(model.busy != nil)
        }
        .sheet(isPresented: $model.showGuide) {
            WelcomeGuide(model: model).interactiveDismissDisabled()
        }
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

    @ViewBuilder private var detailSectionView: some View {
        switch model.section {
        case .overview: overviewPage
        case .library: libraryPage
        case .portAI: portAIPage
        case .status: statusPage
        case .history: historyPage
        case .storage: storagePage
        case .help: helpPage
        case .settings: settingsPage
        }
    }

    private var header: some View {
        HStack(spacing: 12) {
            ZStack {
                RoundedRectangle(cornerRadius: 11).fill(accent.opacity(0.14))
                Image(nsImage: NSApplication.shared.applicationIconImage).resizable().scaledToFit()
            }
            .frame(width: 40, height: 40)
            .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(appName)
                    .font(.system(size: 19, weight: .semibold))
                    .lineLimit(1)
                    .accessibilityAddTraits(.isHeader)
                Text(appVersionLabel)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
            Spacer(minLength: 8)
            Label(display(headerStatus), systemImage: headerIcon)
                .font(.subheadline)
                .foregroundStyle(headerColor)
                .lineLimit(1)
                .truncationMode(.middle)
                .help(display(headerStatus))
                .contextMenu {
                    Button(tr("复制游戏状态", "Copy game status")) {
                        copyToPasteboard(display(headerStatus))
                    }
                    Button(tr("查看状态检查页", "Open Status & Health")) {
                        model.section = .status
                    }
                }
            Button(tr("检查游戏", "Check game")) { Task { await model.checkGame() } }
                .disabled(model.busy != nil)
                .accessibilityLabel(tr("检查游戏与前置状态", "Check game and frameworks"))
            Picker("Language / 语言", selection: Binding(get: { model.language }, set: { language in
                model.language = language
                Task { await model.refreshForLanguage() }
            })) {
                Text("English").tag("en")
                Text("简体中文").tag("zh")
            }
            .labelsHidden()
            .fixedSize()
            .disabled(model.busy != nil)
            .accessibilityLabel(tr("界面语言", "Interface language"))
            Button {
                model.section = .settings
            } label: {
                Label(tr("设置", "Settings"), systemImage: "gearshape").labelStyle(.iconOnly)
            }
            .help(tr("打开设置 (⌘,)", "Open Settings (⌘,)"))
            .accessibilityLabel(tr("打开设置", "Open Settings"))
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 13)
        .background(LinearGradient(colors: [headerLeading, sidebar], startPoint: .leading, endPoint: .trailing))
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

    private func pathLine(_ value: String, rawFilePath: String? = nil) -> some View {
        let resolvedPath = rawFilePath ?? value.replacingOccurrences(
            of: "~",
            with: FileManager.default.homeDirectoryForCurrentUser.path,
            options: [.anchored]
        )
        return Label {
            Text(display(value))
                .font(.system(size: 12, design: .monospaced))
                .lineLimit(2)
                .truncationMode(.middle)
                .textSelection(.enabled)
        } icon: {
            Image(systemName: "folder").foregroundStyle(accent)
        }
        .foregroundStyle(.secondary)
        .help(display(value))
        .frame(maxWidth: .infinity, alignment: .leading)
        .contextMenu {
            Button(tr("复制路径", "Copy path")) {
                copyToPasteboard(display(value))
            }
            if FileManager.default.fileExists(atPath: resolvedPath) {
                Button(tr("在 Finder 中显示", "Reveal in Finder")) {
                    NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: resolvedPath)])
                }
            }
        }
    }

    private var sourceDisplayPath: String {
        display(model.source).replacingOccurrences(
            of: FileManager.default.homeDirectoryForCurrentUser.path,
            with: "~",
            options: [.anchored]
        )
    }

    // MARK: - 1. Overview Page

    private var unknownHistoryText: String {
        tr("安装记录尚未核实。请先检查游戏，再启动或修改游戏文件。",
           "Installation history is unverified. Check the game before launching or changing game files.")
    }

    private var overviewPage: some View {
        let totalMods = model.packages.filter { !$0.isFramework }
        let totalFrameworks = model.packages.filter(\.isFramework)
        let installedCount = totalMods.filter { $0.state == "installed" }.count
        let updatableCount = totalMods.filter { $0.state == "updatable" }.count
        let availableCount = totalMods.filter { $0.state == "available" }.count

        return ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                pageTitle(
                    tr("概览", "Overview"),
                    subtitle: tr("核对游戏状态、Mod 文件库与最近操作记录。", "Check game health, library readiness, and recent activity.")
                )

                HStack(alignment: .top, spacing: 14) {
                    card {
                        HStack {
                            Label(tr("游戏与兼容状态", "Game & Compatibility"), systemImage: "gamecontroller")
                                .font(.headline)
                                .accessibilityAddTraits(.isHeader)
                            Spacer()
                            Text(model.profile.title)
                                .font(.caption.weight(.medium))
                                .padding(.horizontal, 8)
                                .padding(.vertical, 3)
                                .background(subtleFill, in: Capsule())
                                .foregroundStyle(accent)
                        }
                        Label(display(headerStatus), systemImage: headerIcon)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(headerColor)
                        pathLine(
                            model.game ?? model.doctor?.path ?? tr("自动查找游戏目录", "Detect game directory automatically"),
                            rawFilePath: model.game ?? model.doctor?.path
                        )
                        if model.profile == .native, let state = model.frameworkState, !state.missing.isEmpty {
                            Label(
                                tr("缺少 Mac 前置：\(state.missing.map(frameworkName).joined(separator: listSeparator()))",
                                   "Missing Mac frameworks: \(state.missing.map(frameworkName).joined(separator: ", "))"),
                                systemImage: "exclamationmark.triangle"
                            )
                            .font(.caption)
                            .foregroundStyle(Color.orange)
                            .fixedSize(horizontal: false, vertical: true)
                        }
                        ViewThatFits(in: .horizontal) {
                            HStack(spacing: 8) {
                                Button(tr("状态检查", "Status & Health")) { model.section = .status }
                                if model.profile == .native {
                                    Button(model.setupIsReconfigure
                                           ? tr("重新配置前置…", "Reconfigure frameworks…")
                                           : tr("配置 Mac 前置…", "Set up frameworks…")) {
                                        model.confirmSetup = true
                                    }
                                    .disabled(!model.canModifyGame)
                                }
                                Button(tr("切换目录或版本…", "Game Settings…")) { model.section = .settings }
                            }
                            VStack(alignment: .leading, spacing: 6) {
                                HStack(spacing: 8) {
                                    Button(tr("状态检查", "Status & Health")) { model.section = .status }
                                    Button(tr("游戏设置…", "Game Settings…")) { model.section = .settings }
                                }
                                if model.profile == .native {
                                    Button(model.setupIsReconfigure
                                           ? tr("重新配置前置…", "Reconfigure frameworks…")
                                           : tr("配置 Mac 前置…", "Set up frameworks…")) {
                                        model.confirmSetup = true
                                    }
                                    .disabled(!model.canModifyGame)
                                }
                            }
                        }
                    }

                    card {
                        HStack {
                            Label(tr("文件库摘要", "Library Summary"), systemImage: "shippingbox")
                                .font(.headline)
                                .accessibilityAddTraits(.isHeader)
                            Spacer()
                            Text(tr("已勾选 \(model.selected.count) 项", "\(model.selected.count) selected"))
                                .font(.caption.monospacedDigit())
                                .foregroundStyle(.secondary)
                        }
                        HStack(spacing: 14) {
                            metricPill(value: "\(totalMods.count)", label: tr("Mod 包", "Mods"))
                            metricPill(value: "\(totalFrameworks.count)", label: tr("前置包", "Frameworks"))
                            metricPill(value: "\(availableCount)", label: tr("可安装", "Available"))
                            metricPill(value: "\(updatableCount)", label: tr("有差异", "Differ"))
                            metricPill(value: "\(installedCount)", label: tr("已安装", "Installed"))
                        }
                        pathLine(sourceDisplayPath, rawFilePath: model.source)
                        HStack(spacing: 8) {
                            Button(tr("打开文件库", "Open Mod Library")) { model.section = .library }
                                .buttonStyle(.borderedProminent)
                                .tint(prominentAccent)
                            Button(tr("添加 ZIP…", "Add ZIPs…")) { model.selectZIPs() }
                                .disabled(model.busy != nil)
                            Button(tr("重新扫描", "Rescan")) {
                                Task { await model.scan(switchToPreview: false) }
                            }
                            .disabled(model.busy != nil)
                        }
                    }
                }

                card {
                    Label(tr("快捷操作", "Quick Actions"), systemImage: "bolt")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 10) {
                            quickActionButtons
                        }
                        VStack(alignment: .leading, spacing: 8) {
                            HStack(spacing: 10) {
                                Button { model.section = .library } label: {
                                    Label(tr("选择与预览 Mod", "Select & Preview Mods"), systemImage: "checklist")
                                }
                                Button { model.section = .portAI } label: {
                                    Label(tr("Mac 移植与离线 AI", "Mac Ports & Local AI"), systemImage: "cpu")
                                }
                            }
                            HStack(spacing: 10) {
                                Button { model.section = .status } label: {
                                    Label(tr("版本与前置诊断", "Compatibility Check"), systemImage: "stethoscope")
                                }
                                Button { model.section = .help } label: {
                                    Label(tr("三步上手与快捷键", "Quick Start & Shortcuts"), systemImage: "questionmark.circle")
                                }
                            }
                        }
                    }
                }

                HStack(alignment: .top, spacing: 14) {
                    card {
                        HStack {
                            Label(tr("最近操作记录", "Recent Activity"), systemImage: "clock.arrow.circlepath")
                                .font(.headline)
                                .accessibilityAddTraits(.isHeader)
                            Spacer()
                            Button(tr("全部记录", "View all")) { model.section = .history }
                                .buttonStyle(.link)
                        }
                        if !model.historyKnown {
                            emptyResult(unknownHistoryText, icon: "exclamationmark.triangle")
                        } else if model.needsRecovery, let interrupted = model.records.first(where: \.unfinished) {
                            Label(
                                tr("存在未完成记录：\(display(interrupted.title))（\(interrupted.label)）",
                                   "Interrupted work: \(display(interrupted.title)) (\(interrupted.label))"),
                                systemImage: "exclamationmark.triangle.fill"
                            )
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(Color.orange)
                            Text(tr("继续安装前请先进入操作记录恢复备份，避免文件状态不一致。",
                                    "Recover the interrupted transaction in History before installing other packages."))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            Button(tr("前往恢复备份", "Recover in History")) { model.showRecovery() }
                        } else if let latest = model.records.first {
                            Text(verbatim: display(latest.title))
                                .font(.subheadline.weight(.semibold))
                                .lineLimit(2)
                            Text(tr("\(latest.label) · \(latest.count) 个文件 · \(latest.date.replacingOccurrences(of: "T", with: " "))",
                                    "\(latest.label) · \(latest.count) files · \(latest.date.replacingOccurrences(of: "T", with: " "))"))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            Button(tr("查看操作记录", "Open History")) { model.section = .history }
                        } else {
                            Text(tr("当前游戏目录暂无本工具的安装记录。", "No installations recorded for this game directory yet."))
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                        }
                    }

                    card {
                        HStack {
                            Label(tr("存储与缓存", "Storage & Cache"), systemImage: "internaldrive")
                                .font(.headline)
                                .accessibilityAddTraits(.isHeader)
                            Spacer()
                            Button(tr("管理存储", "Manage")) { model.section = .storage }
                                .buttonStyle(.link)
                        }
                        if let usage = model.maintenanceReply?.storage {
                            let cache = ByteCountFormatter.string(fromByteCount: usage.cache, countStyle: .file)
                            let backup = usage.backups.map { ByteCountFormatter.string(fromByteCount: $0, countStyle: .file) } ?? "—"
                            HStack(spacing: 18) {
                                metricPill(value: cache, label: tr("前置下载缓存", "Downloads cache"))
                                metricPill(value: backup, label: tr("当前目录备份（只读）", "Backups (read-only)"))
                            }
                        } else {
                            Text(tr("可查看已验证的前置下载缓存与当前游戏目录的只读回退备份占用。",
                                    "Inspect verified framework download cache and read-only rollback backup usage."))
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                        }
                        HStack(spacing: 8) {
                            Button(tr("刷新用量", "Refresh usage")) {
                                Task { await model.refreshStorage() }
                            }
                            .disabled(model.busy != nil)
                            Button(tr("打开存储管理", "Open Storage")) { model.section = .storage }
                        }
                    }
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
    }

    @ViewBuilder private var quickActionButtons: some View {
        Button { model.section = .library } label: {
            Label(tr("选择与预览 Mod", "Select & Preview Mods"), systemImage: "checklist")
        }
        Button { model.section = .portAI } label: {
            Label(tr("Mac 移植与离线 AI", "Mac Ports & Local AI"), systemImage: "cpu")
        }
        Button { model.section = .status } label: {
            Label(tr("版本与前置诊断", "Compatibility Check"), systemImage: "stethoscope")
        }
        Button { model.section = .help } label: {
            Label(tr("三步上手与快捷键", "Quick Start & Shortcuts"), systemImage: "questionmark.circle")
        }
    }

    private func metricPill(value: String, label: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value)
                .font(.system(.callout, design: .rounded).weight(.semibold))
                .monospacedDigit()
            Text(label)
                .font(.caption2)
                .foregroundStyle(.secondary)
                .lineLimit(1)
        }
    }

    // MARK: - 2. Library Page

    private var libraryPage: some View {
        VStack(alignment: .leading, spacing: 12) {
            ViewThatFits(in: .horizontal) {
                HStack(alignment: .center, spacing: 10) {
                    libraryHeaderTitle
                    Spacer()
                    requirementsPopoverButton
                    libraryActions
                    Button(tr("扫描来源", "Rescan")) { Task { await model.scan() } }
                    Button { model.selectZIPs() } label: { Label(tr("添加 ZIP…", "Add ZIPs…"), systemImage: "plus") }
                }
                VStack(alignment: .leading, spacing: 8) {
                    libraryHeaderTitle
                    HStack(spacing: 8) {
                        requirementsPopoverButton
                        libraryActions
                        Button(tr("扫描来源", "Rescan")) { Task { await model.scan() } }
                        Button { model.selectZIPs() } label: { Label(tr("添加 ZIP…", "Add ZIPs…"), systemImage: "plus") }
                    }
                }
            }
            .disabled(model.busy != nil)

            HStack(spacing: 10) {
                Button { model.openManager() } label: {
                    Label(tr("Mod 管理", "Mod Manager"), systemImage: "switch.2")
                }.buttonStyle(.borderedProminent).tint(prominentAccent)
                Button(tr("配置方案", "Profiles")) { model.openManager("profiles") }
                Button(tr("冲突检查", "Conflicts")) { model.openManager("conflicts") }
                Button(tr("恢复点", "Restore points")) { model.openManager("points") }
                Spacer()
                Text(tr("已启用 \(model.managed.filter(\.active).count) 个", "\(model.managed.filter(\.active).count) enabled"))
                    .font(.caption).foregroundStyle(.secondary)
            }.disabled(model.busy != nil)
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField(tr("按名称筛选… (⌘F)", "Filter by name… (⌘F)"), text: $model.filter)
                    .textFieldStyle(.roundedBorder)
                    .focused($searchFocused)
                    .frame(maxWidth: .infinity)
                    .help(tr("按名称筛选下方列表 (⌘F)。", "Filter the package list by name (⌘F)."))
                if !model.filter.isEmpty {
                    Button {
                        model.filter = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(tr("清除搜索词", "Clear search filter"))
                }
                Picker(tr("安装状态", "Install status"), selection: $model.packageState) {
                    Text(tr("全部状态", "All states")).tag("all")
                    ForEach(["updatable", "available", "installed", "invalid"], id: \.self) { state in
                        Text(stateBadge(state).label).tag(state)
                    }
                }
                .labelsHidden()
                .fixedSize()
                .accessibilityLabel(tr("安装状态筛选", "Filter by install status"))
            }
            .disabled(model.busy != nil)

            if !selectedNeeds.isEmpty {
                HStack(spacing: 6) {
                    Image(systemName: "puzzlepiece.extension").foregroundStyle(accent)
                    Text(tr("识别到的依赖：\(selectedNeeds.map(frameworkName).joined(separator: listSeparator()))",
                            "Detected dependencies: \(selectedNeeds.map(frameworkName).joined(separator: ", "))"))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
            }

            VSplitView {
                queue
                    .dropDestination(for: URL.self) { urls, _ in
                        let archives = urls.filter { $0.isFileURL && $0.pathExtension.lowercased() == "zip" }
                        guard model.busy == nil, !archives.isEmpty else { return false }
                        model.importZIPs(archives)
                        return true
                    }
                    .frame(minHeight: 155, idealHeight: 265, maxHeight: .infinity)

                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Label(tr("安装预览", "Install Preview"), systemImage: "list.bullet.rectangle")
                            .font(.subheadline.weight(.semibold))
                            .accessibilityAddTraits(.isHeader)
                        if !model.activeChanges.isEmpty {
                            Text(tr("待写入 \(model.activeChanges.count) 个文件", "\(model.activeChanges.count) files"))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                        if model.preview != nil {
                            Button(tr("清空预览", "Clear preview")) { model.resetPreview() }
                                .buttonStyle(.link)
                                .font(.caption)
                                .disabled(model.busy != nil)
                        }
                    }
                    .padding(.top, 8)

                    ScrollView {
                        VStack(alignment: .leading, spacing: 10) {
                            previewDetails
                        }
                        .padding(14)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(panel, in: RoundedRectangle(cornerRadius: 11))
                    .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(divider))
                }
                .frame(minHeight: 145, idealHeight: 235, maxHeight: .infinity)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .padding(.horizontal, 22)
        .padding(.vertical, 16)
    }

    private var libraryHeaderTitle: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(tr("文件库", "Mod Library"))
                .font(.title2.weight(.semibold))
                .accessibilityAddTraits(.isHeader)
            Text(tr("\(modPackages.count) 个 Mod · \(frameworkPackages.count) 个前置包 · 已选 \(model.selected.count) 项",
                    "\(modPackages.count) mods · \(frameworkPackages.count) frameworks · \(model.selected.count) selected"))
                .font(.subheadline)
                .foregroundStyle(.secondary)
        }
    }

    private var requirementsPopoverButton: some View {
        Button(model.required.isEmpty
               ? tr("补充前置…", "Requirements…")
               : tr("已补充 \(model.required.count) 项…", "Requirements (\(model.required.count))…")) {
            model.showRequirements.toggle()
        }
        .popover(isPresented: $model.showRequirements, arrowEdge: .bottom) {
            requirementsPopoverContent
        }
    }

    private var requirementsPopoverContent: some View {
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
        .padding(16)
        .frame(width: 250)
    }

    // MARK: - 3. Mac Ports & AI Page

    private var portAIPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                pageTitle(
                    tr("Mac 移植与 AI", "Mac Ports & AI"),
                    subtitle: tr("先选你想做的事：转换 Mod ZIP、处理单个 DLL、用 AI 移植源码，或检查与验证。",
                                 "Start with what you want to do: convert a mod ZIP, handle a single DLL, port C++ source with AI, or inspect and test.")
                )
                card {
                    portDetails
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
    }

    // MARK: - 4. Status & Health Page

    @ViewBuilder private var frameworkManager: some View {
        if model.profile == .native, let checks = model.frameworkState?.checks {
            card {
                HStack {
                    Label(tr("Mac 前置管理", "Mac frameworks"), systemImage: "shippingbox")
                        .font(.headline).accessibilityAddTraits(.isHeader)
                    Spacer()
                    Button(model.setupIsReconfigure
                           ? tr("重新配置 Mac 前置", "Reconfigure Mac frameworks")
                           : tr("配置 Mac 前置", "Set up Mac frameworks")) { model.confirmSetup = true }
                        .buttonStyle(.borderedProminent).tint(prominentAccent)
                        .disabled(!model.canModifyGame)
                }
                ForEach(checks) { check in
                    Divider()
                    HStack {
                        Label(frameworkName(check.name), systemImage: check.attention ? "exclamationmark.circle" : "checkmark.circle")
                            .fontWeight(.semibold).foregroundStyle(check.attention ? Color.orange : accent)
                        if let pin = check.target {
                            Text(tr("内置目标 \(pin)", "Pinned \(pin)")).font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Text(check.originTitle).foregroundStyle(.secondary)
                    }
                    if let issue = check.issue, check.origin != "missing" {
                        Text(display(issue)).font(.caption).foregroundStyle(.orange)
                            .textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                    }
                }
                Divider()
                Text(tr("检查文件、架构和执行权限。内置目标是下载版本。安装前请确认下方游戏兼容性。离线包可放在来源目录的 native-setup 中。",
                        "Checks files, architecture and permissions. Pinned versions are download targets. Review game compatibility below. Offline ZIPs go in native-setup inside the source folder."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                HStack {
                    Button(tr("选择来源目录…", "Choose source folder…")) { model.selectFolder(forGame: false) }
                        .disabled(model.busy != nil)
                    Button(tr("查看前置安装记录", "Framework history")) {
                        model.historyFilter = "all"
                        model.historySearch = tr("Mac 前置", "Mac frameworks")
                        model.section = .history
                    }
                    .disabled(!model.records.contains { $0.kind == "frameworks" })
                }
            }
        }
    }

    private var statusPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                ViewThatFits(in: .horizontal) {
                    HStack {
                        pageTitle(
                            tr("状态检查", "Status & Health"),
                            subtitle: tr("核对游戏目录、RED4ext 版本匹配与游戏更新后的操作建议。",
                                         "Inspect game installation paths, RED4ext compatibility, and post-update guidance.")
                        )
                        Spacer()
                        Button(tr("检查游戏", "Check game")) { Task { await model.checkGame() } }
                            .disabled(model.busy != nil)
                        Button(tr("刷新更新状态", "Refresh update report")) { Task { await model.refreshStatus() } }
                            .disabled(model.busy != nil)
                    }
                    VStack(alignment: .leading, spacing: 10) {
                        pageTitle(
                            tr("状态检查", "Status & Health"),
                            subtitle: tr("核对游戏目录、RED4ext 版本匹配与游戏更新后的操作建议。",
                                         "Inspect game installation paths, RED4ext compatibility, and post-update guidance.")
                        )
                        HStack(spacing: 8) {
                            Button(tr("检查游戏", "Check game")) { Task { await model.checkGame() } }
                                .disabled(model.busy != nil)
                            Button(tr("刷新更新状态", "Refresh update report")) { Task { await model.refreshStatus() } }
                                .disabled(model.busy != nil)
                        }
                    }
                }

                frameworkManager

                card {
                    Label(tr("游戏与前置检查", "Game & Framework Check"), systemImage: "stethoscope")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    doctorDetails
                }

                card {
                    Label(tr("版本兼容与更新指引", "Version Compatibility & Update Guidance"), systemImage: "arrow.trianglehead.2.clockwise.rotate.90")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    statusDetails
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
    }

    // MARK: - 5. History Page

    private var historyPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                pageTitle(
                    tr("操作记录", "History"),
                    subtitle: tr("查看本工具记录的每次写入事务，支持按包或文件检索并按序安全回退。",
                                 "Inspect recorded file transactions, search by package or file path, and roll back safely.")
                )
                card {
                    historyDetails
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
    }

    // MARK: - 6. Storage Page

    private var storagePage: some View {
        let usage = model.maintenanceReply?.storage
        let cacheText = usage.map { ByteCountFormatter.string(fromByteCount: $0.cache, countStyle: .file) } ?? "—"
        let backupText = usage?.backups.map { ByteCountFormatter.string(fromByteCount: $0, countStyle: .file) } ?? "—"

        return ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    pageTitle(
                        tr("存储管理", "Storage"),
                        subtitle: tr("查看已验证的前置下载缓存与当前游戏目录的回退备份占用。",
                                     "Review verified framework download cache and rollback backups for the active game folder.")
                    )
                    Spacer()
                    Button(tr("恢复点与清理", "Restore points & cleanup")) { model.openManager("points") }
                        .disabled(model.busy != nil)
                    Button(tr("刷新用量", "Refresh usage")) {
                        Task { await model.refreshStorage() }
                    }
                    .disabled(model.busy != nil)
                }

                HStack(alignment: .top, spacing: 14) {
                    card {
                        Label(tr("已验证的下载缓存", "Verified Downloads Cache"), systemImage: "arrow.down.circle")
                            .font(.headline)
                            .accessibilityAddTraits(.isHeader)
                        Text(cacheText)
                            .font(.system(size: 24, weight: .semibold, design: .rounded))
                            .monospacedDigit()
                        Text(tr("缓存用于保存通过内置校验的 Mac 前置下载包。清理后不会影响已安装的 Mod、来源文件夹或回退备份；后续重新配置前置时可能需要重新下载。",
                                "Stores framework archives that passed built-in checksum verification. Clearing them leaves installed mods, source archives, and backups untouched."))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                        Button(tr("清理下载缓存…", "Clear downloads…")) {
                            model.confirmClear = true
                        }
                        .disabled((usage?.cache ?? 0) == 0 || model.busy != nil)
                    }

                    card {
                        HStack {
                            Label(tr("当前游戏目录备份", "Rollback Backups"), systemImage: "externaldrive.badge.timemachine")
                                .font(.headline)
                                .accessibilityAddTraits(.isHeader)
                            Spacer()
                            Text(tr("只读保护", "Read-only"))
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(subtleFill, in: Capsule())
                                .foregroundStyle(accent)
                        }
                        Text(backupText)
                            .font(.system(size: 24, weight: .semibold, design: .rounded))
                            .monospacedDigit()
                        Text(tr("回退后备份仍会保留。打开「恢复点与清理」可预览并删除已回退且核验通过的备份。",
                                "Backups remain after rollback. Open Restore points & cleanup to review and remove verified backups of completed rollbacks."))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                        Button(tr("查看操作记录", "Open History")) {
                            model.section = .history
                        }
                    }
                }

                if let reply = model.maintenanceReply {
                    Label(display(reply.message), systemImage: reply.ok ? "info.circle" : "exclamationmark.triangle")
                        .font(.subheadline)
                        .foregroundStyle(reply.ok ? Color.secondary : Color.orange)
                        .textSelection(.enabled)
                    replyNotes(reply)
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
        .task(id: model.busy == nil && model.maintenanceReply == nil) {
            if model.maintenanceReply == nil && model.busy == nil {
                await model.refreshStorage()
            }
        }
    }

    // MARK: - 7. Help & Feedback Page

    private var helpPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                pageTitle(
                    tr("帮助与反馈", "Help & Feedback"),
                    subtitle: tr("快速上手流程、键盘快捷键、诊断信息导出与开源许可。",
                                 "Quick start guide, keyboard shortcuts, privacy-safe diagnostics, and open-source notices.")
                )

                card {
                    Label(tr("三步使用说明", "Three-Step Quick Start"), systemImage: "list.number")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    Button(tr("重新打开首次引导", "Open setup guide")) { model.guideStep = 0; model.showGuide = true }
                        .disabled(model.busy != nil)
                    stepRow(
                        number: "1",
                        title: tr("核对游戏与前置环境", "Check Game & Frameworks"),
                        detail: tr("在「设置」选择 CrossOver 或 Steam Mac 原生版并核对游戏路径；Mac 原生版首次使用请点击「配置 Mac 前置」。",
                                   "Choose CrossOver or Steam for Mac in Settings and verify the game directory. For Steam on Mac, run Set up Mac frameworks first.")
                    )
                    stepRow(
                        number: "2",
                        title: tr("添加或转换 Mod ZIP", "Add or Convert Mod Archives"),
                        detail: tr("将 Mod ZIP 放入来源目录或点击「添加 ZIP…」。若是 Windows 版原生插件包，可先在「Mac 移植与 AI」检查并转换。",
                                   "Place ZIPs in your source folder or choose Add ZIPs. For Windows packages on native Mac, inspect or convert them in Mac Ports & AI.")
                    )
                    stepRow(
                        number: "3",
                        title: tr("预览文件变更并确认安装", "Preview Changes & Install Safely"),
                        detail: tr("在「文件库」勾选目标 Mod，点击底部「预览安装」核对顺序与覆盖文件，确认无误后安装；需要卸载时在「操作记录」一键回退。",
                                   "Select mods in Mod Library, click Preview install to inspect file changes and collisions, then confirm Install. Roll back anytime in History.")
                    )
                }

                card {
                    Label(tr("常用快捷键", "Keyboard Shortcuts"), systemImage: "keyboard")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    LazyVGrid(columns: [GridItem(.flexible(), alignment: .leading), GridItem(.flexible(), alignment: .leading)], spacing: 8) {
                        shortcutRow("⌘1 – ⌘8", tr("切换侧边栏页面", "Switch sidebar sections"))
                        shortcutRow("⌘,", tr("打开设置", "Open Settings"))
                        shortcutRow("⌘O", tr("添加 Mod ZIP…", "Add Mod ZIPs…"))
                        shortcutRow("⌘R", tr("重新扫描来源", "Rescan mod source"))
                        shortcutRow("⌘F", tr("聚焦文件库搜索", "Focus library search"))
                        shortcutRow("⇧⌘P", tr("预览所选安装", "Preview selected install"))
                        shortcutRow("⇧⌘I", tr("安装已预览变更", "Install previewed changes"))
                        shortcutRow("⌘.", tr("取消当前可中止操作", "Cancel current operation"))
                    }
                }

                card {
                    Label(tr("诊断摘要（不含路径、文件名与密钥）", "Diagnostic Summary (Path & Credential Free)"), systemImage: "waveform.path.ecg")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    Text(verbatim: diagnosticSummary)
                        .font(.system(.caption, design: .monospaced))
                        .padding(10)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(windowBackground, in: RoundedRectangle(cornerRadius: 8))
                        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(divider))
                        .textSelection(.enabled)
                    HStack(spacing: 10) {
                        Button(tr("复制诊断摘要", "Copy summary")) {
                            copyToPasteboard(diagnosticSummary)
                            model.feedback = Reply(ok: true, message: tr("诊断摘要已复制", "Diagnostic summary copied"))
                        }
                        Button(tr("保存诊断文件…", "Save summary…")) { saveDiagnostics() }
                    }
                }

                card {
                    Label(tr("文档、反馈与开源许可", "Documentation, Issues & Licenses"), systemImage: "book.closed")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 14) {
                            helpLinksContent
                        }
                        VStack(alignment: .leading, spacing: 8) {
                            helpLinksContent
                        }
                    }
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
    }

    @ViewBuilder private var helpLinksContent: some View {
        if let readmeURL = URL(string: repoBaseURL + "#readme") {
            Link(tr("阅读使用说明 (README)", "Online README & Guides"), destination: readmeURL)
        }
        if let issueURL = URL(string: repoBaseURL + "/issues/new/choose") {
            Link(tr("前往 GitHub 反馈问题", "Report an Issue on GitHub"), destination: issueURL)
        }
        Button(tr("打开应用内 Licenses 目录", "Show Bundled Licenses")) {
            openBundledLicenses()
        }
        Button(tr("关于本应用", "About This App")) {
            showAboutPanel()
        }
    }

    private func stepRow(number: String, title: String, detail: String) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Text(number)
                .font(.caption.bold())
                .frame(width: 20, height: 20)
                .background(accent.opacity(0.18), in: Circle())
                .foregroundStyle(accent)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.subheadline.weight(.semibold))
                Text(detail)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func shortcutRow(_ keys: String, _ label: String) -> some View {
        HStack(spacing: 8) {
            Text(keys)
                .font(.system(.caption, design: .monospaced).weight(.semibold))
                .padding(.horizontal, 7)
                .padding(.vertical, 2)
                .background(subtleFill, in: RoundedRectangle(cornerRadius: 5))
            Text(label)
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)
        }
    }

    // MARK: - 8. Settings Page

    private var settingsPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                pageTitle(
                    tr("设置", "Settings"),
                    subtitle: tr("配置界面外观、游戏目录、Mod 来源、隐私脱敏及应用更新。",
                                 "Configure appearance, game edition, mod source folder, privacy controls, and updates.")
                )

                card {
                    Label(tr("外观与界面", "Appearance & Interface"), systemImage: "paintbrush")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    HStack {
                        Text(tr("外观主题", "Appearance")).font(.subheadline)
                        Spacer()
                        Picker(tr("外观主题", "Appearance"), selection: $model.appearance) {
                            ForEach(AppAppearance.allCases) { mode in
                                Text(mode.title).tag(mode)
                            }
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                        .frame(maxWidth: 260)
                        .accessibilityLabel(tr("外观主题", "Appearance"))
                    }
                    HStack {
                        Text(tr("界面语言", "Language")).font(.subheadline)
                        Spacer()
                        Picker(tr("界面语言", "Language"), selection: Binding(get: { model.language }, set: { language in
                            model.language = language
                            Task { await model.refreshForLanguage() }
                        })) {
                            Text("English").tag("en")
                            Text("简体中文").tag("zh")
                        }
                        .labelsHidden()
                        .fixedSize()
                        .disabled(model.busy != nil)
                    }
                }

                card {
                    Label(tr("游戏版本与目录", "Game Edition & Directory"), systemImage: "gamecontroller")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    Picker(tr("游戏版本", "Game edition"), selection: Binding(
                        get: { model.profile }, set: { value in Task { await model.setProfile(value) } }
                    )) {
                        ForEach(Profile.allCases) { Text($0.title).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .accessibilityLabel(tr("游戏版本", "Game edition"))
                    .frame(maxWidth: 360)
                    .disabled(model.busy != nil)

                    pathLine(
                        model.game ?? model.doctor?.path ?? tr("自动查找游戏目录", "Detect game directory automatically"),
                        rawFilePath: model.game ?? model.doctor?.path
                    )
                    HStack(spacing: 10) {
                        Button(tr("选择游戏目录…", "Choose game folder…")) { model.selectFolder(forGame: true) }
                            .disabled(model.busy != nil)
                        if model.game != nil {
                            Button(tr("自动查找", "Auto-detect")) { Task { await model.setGame(nil) } }
                                .buttonStyle(.link)
                                .disabled(model.busy != nil)
                        }
                    }
                    if model.profile == .native {
                        Divider()
                        HStack(spacing: 12) {
                            Button(model.setupIsReconfigure
                                   ? tr("重新配置 Mac 前置（游戏更新后用）", "Reconfigure Mac frameworks (after a game update)")
                                   : tr("首次配置 Mac 前置", "Set up Mac frameworks")) {
                                model.confirmSetup = true
                            }
                            .disabled(!model.canModifyGame)
                            Link(tr("前置安装说明", "Framework installation guide"),
                                 destination: URL(string: "https://github.com/codeman101/RED4ext-macos/blob/main/docs/INSTALL_MACOS.md")!)
                                .font(.subheadline)
                        }
                    }
                }

                card {
                    Label(tr("Mod 来源与依赖补充", "Mod Source & Additional Requirements"), systemImage: "folder.badge.gearshape")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    pathLine(sourceDisplayPath, rawFilePath: model.source)
                    HStack(spacing: 10) {
                        Button(tr("选择来源文件夹…", "Choose source folder…")) { model.selectFolder(forGame: false) }
                            .disabled(model.busy != nil)
                    }
                    Text(tr("来源文件夹可包含「mods」和「前置mods」。也可以单独添加 ZIP。",
                            "Place mod ZIPs in mods/ and framework ZIPs in frameworks/. You can also add individual archives."))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)

                    Divider()
                    Text(tr("所选 Mod 的依赖", "Selected Mod Dependencies")).font(.subheadline.weight(.semibold))
                    if selectedNeeds.isEmpty {
                        Text(model.selected.isEmpty
                             ? tr("尚未选择 Mod。选中后这里会显示识别到的依赖。", "Select a mod to see its dependencies.")
                             : tr("所选 Mod 没有识别到额外依赖。", "No additional dependencies detected."))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    } else {
                        Text(selectedNeeds.map(frameworkName).joined(separator: listSeparator()))
                            .font(.subheadline.weight(.medium))
                        Text(tr("这些前置会由对应的前置包自动满足并按顺序安装；原生模式下则检查游戏目录内的 Mac 前置是否到位。",
                                "Required frameworks are installed in dependency order. Native mode checks the frameworks in your Mac game directory."))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    HStack(spacing: 10) {
                        Button(model.required.isEmpty
                               ? tr("按作者说明补充…", "Add requirements…")
                               : tr("已补充 \(model.required.count) 项…", "Requirements (\(model.required.count))…")) {
                            model.showRequirements.toggle()
                        }
                        .disabled(model.busy != nil)
                        .popover(isPresented: $model.showRequirements, arrowEdge: .trailing) {
                            requirementsPopoverContent
                        }
                        if !model.required.isEmpty {
                            Button(tr("清空补充", "Clear")) {
                                model.required.removeAll()
                                model.resetPreview()
                            }
                            .buttonStyle(.link)
                            .disabled(model.busy != nil)
                        }
                    }
                    Text(tr("手动补充与文件库前置包勾选作用不同：前者按名称检查/安装前置，后者直接把该前置包作为安装对象。",
                            "Add a framework here to check it by name. Select its ZIP in Mod Library to explicitly include the package."))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                card {
                    Label(tr("隐私与提醒", "Privacy & Notifications"), systemImage: "hand.raised")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    Toggle(tr("隐藏常用本机路径（截图时使用）", "Hide common local paths for screenshots"), isOn: $hidePaths)
                    Text(tr("开启后会在界面与复制内容中隐藏游戏目录、来源目录与用户主目录路径；模组名与输入框仍可见，分享前请核对截图。",
                            "Redacts game, source, and home directory paths across views and copied text. Mod titles and input fields remain visible."))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    Toggle(tr("后台任务结束时在程序坞提醒", "Request Dock attention when background tasks finish"), isOn: $dockAlert)
                    Toggle(tr("后台任务结束时发送系统通知", "Send a macOS notification when background tasks finish"), isOn: $systemNotify)
                        .onChange(of: systemNotify) { _, enabled in
                            if enabled { requestSystemNotificationAuthorization() }
                        }
                    if dockAlert && systemNotify {
                        Text(tr("优先发送系统通知；若无法发送，则改用程序坞提醒。",
                                "Dock attention is used only if the macOS notification cannot be sent."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    if let notice = model.notificationNotice {
                        Label(notice, systemImage: "exclamationmark.triangle")
                            .font(.subheadline).foregroundStyle(.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }

                card {
                    Label(tr("更新与诊断", "Updates & Diagnostics"), systemImage: "arrow.down.app")
                        .font(.headline)
                        .accessibilityAddTraits(.isHeader)
                    HStack {
                        Picker(tr("更新通道", "Update channel"), selection: $includeBeta) {
                            Text(tr("稳定版", "Stable")).tag(false)
                            Text(tr("包含测试版", "Include prereleases")).tag(true)
                        }
                        .fixedSize()
                        .onChange(of: includeBeta) { _, _ in model.updateReply = nil }
                        Spacer()
                        Button(tr("检查应用更新", "Check for app updates")) {
                            Task { await model.checkAppUpdate(includeBeta: includeBeta) }
                        }
                    }
                    .disabled(model.busy != nil)

                    if let reply = model.updateReply {
                        HStack(spacing: 10) {
                            Text(display(reply.message)).font(.subheadline)
                            replyNotes(reply)
                            if let tag = reply.releaseTag,
                               let url = URL(string: repoBaseURL + "/releases/tag/" + tag) {
                                Link(tr("查看发布说明", "View release"), destination: url)
                            }
                        }
                    }

                    Divider()
                    HStack {
                        Text(tr("诊断摘要", "Diagnostic summary")).font(.subheadline.weight(.semibold))
                        Spacer()
                        Button(tr("保存摘要…", "Save summary…")) { saveDiagnostics() }
                        Button(tr("前往帮助与反馈", "Help & Feedback")) { model.section = .help }
                    }
                    Text(verbatim: diagnosticSummary)
                        .font(.system(.caption, design: .monospaced))
                        .foregroundStyle(.secondary)
                        .textSelection(.enabled)
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 18)
        }
    }

    // MARK: - Library Helpers & Queue

    private var libraryActions: some View {
        let visible = modPackages.filter { $0.errors.isEmpty }
        return Menu {
            Button(tr("管理已启用的 Mod…", "Manage enabled mods…")) { model.openManager() }
            Divider()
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
        .frame(maxWidth: .infinity, maxHeight: .infinity)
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
                    Text(display(package.title)).font(.system(size: 13, weight: .semibold))
                        .lineLimit(1).truncationMode(.middle)
                    if let note = package.portWarning {
                        Text(note).font(.caption).foregroundStyle(.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Text(package.missingImport == true
                         ? tr("找不到导入的 ZIP，请重新定位或从列表移除。", "Imported ZIP not found. Locate it or remove it from the list.")
                         : display(packageCaption(package))).font(.caption)
                        .foregroundStyle(package.errors.isEmpty ? Color.secondary : Color.orange)
                        .lineLimit(2)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .toggleStyle(.checkbox)
            .disabled(!package.errors.isEmpty)
            .help(display(package.path))
            if package.missingImport == true {
                Button(tr("重新定位…", "Locate…")) { model.locateImported(package.path) }
                    .disabled(model.busy != nil)
            }
            if let key = package.modID, package.manageable == true {
                Button { model.openManager(focus: key) } label: {
                    Label(tr("详情", "Details"), systemImage: "info.circle")
                }.buttonStyle(.borderless)
            }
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
                          ? display(package.errors.joined(separator: errorSeparator()))
                          : tr("尚未安装到游戏目录。", "No files found in the game directory."))
            }
        }
        .padding(.horizontal, 13).padding(.vertical, 9)
        .contentShape(Rectangle())
        .contextMenu {
            Button(tr("在 Finder 中显示", "Reveal in Finder")) {
                NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: package.path)])
            }
            Button(tr("复制包路径", "Copy package path")) {
                copyToPasteboard(display(package.path))
            }
            Button(tr("查找安装记录", "Find in History")) {
                model.historySearch = URL(fileURLWithPath: package.path).lastPathComponent
                model.historyFilter = "all"
                model.section = .history
            }
            Button(tr("仅预览此包", "Preview only this package")) {
                model.selected = [package.path]
                Task { await model.prepare() }
            }.disabled(!model.canModifyGame || !package.errors.isEmpty)
            if package.group == "imported" {
                Divider()
                Button(tr("从列表移除，保留原件", "Remove from list and keep file")) {
                    Task { await model.removeImported(package.path) }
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

    // MARK: - Detail Subviews (Doctor, Status, Port & AI, Preview, History)

    @ViewBuilder private var doctorDetails: some View {
        if let result = model.doctor {
            HStack {
                Label(display(result.message), systemImage: result.ok ? "checkmark.circle" : "exclamationmark.circle")
                    .font(.headline).foregroundStyle(result.ok ? accent : Color.orange)
                    .textSelection(.enabled)
                Spacer()
                Button {
                    let lines = [result.message] + (result.details ?? []) + (result.status ?? [])
                    copyToPasteboard(redact(lines.joined(separator: "\n")))
                    model.feedback = Reply(ok: true, message: tr("检查报告已复制", "Check report copied"))
                } label: {
                    Label(tr("复制检查报告", "Copy check report"), systemImage: "doc.on.doc")
                }
            }
            ForEach(Array((result.details ?? []).enumerated()), id: \.offset) { _, line in
                Text(display(line)).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
        } else {
            emptyResult(tr("选择「检查游戏」，核对游戏版本和前置文件。", "Check the game to inspect its version and framework files."), icon: "stethoscope")
        }
    }

    @ViewBuilder private var portDetails: some View {
        VStack(alignment: .leading, spacing: 14) {
            portTaskChooser
            Divider()
            portTaskBody
            if let reply = model.dllReply, model.dllReplyTask == model.macPortTask { conversionResult(reply) }
            if model.portReplyTask == model.macPortTask, let result = model.portReply?.port {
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
            } else if model.portReplyTask == model.macPortTask, let result = model.portReply {
                Label(display(result.message), systemImage: "exclamationmark.triangle")
                    .foregroundStyle(Color.orange).textSelection(.enabled)
            }
            if model.portReplyTask == model.macPortTask, let reply = model.portReply { replyNotes(reply) }
            Divider()
            portMoreTools
        }
    }

    // MARK: Mac port task chooser

    private var portTaskChooser: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("你想做什么？", "What do you want to do?"))
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(.secondary)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 200), spacing: 8, alignment: .top)],
                      alignment: .leading, spacing: 8) {
                ForEach(MacPortTask.allCases) { task in
                    portTaskCard(task)
                }
            }
        }
    }

    private func portTaskCard(_ task: MacPortTask) -> some View {
        let selected = model.macPortTask == task
        return Button {
            model.macPortTask = task
        } label: {
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 6) {
                    Image(systemName: task.icon)
                        .foregroundStyle(selected ? prominentAccent : accent)
                    Text(task.title)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.primary)
                    Spacer(minLength: 0)
                    if let badge = task.badge {
                        Text(badge)
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(accent)
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(accent.opacity(0.14), in: Capsule())
                    }
                    if selected {
                        Image(systemName: "checkmark.circle.fill")
                            .font(.caption)
                            .foregroundStyle(accent)
                    }
                }
                Text(task.detail)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(10)
            .frame(maxWidth: .infinity, minHeight: 76, alignment: .topLeading)
            .background(selected ? accent.opacity(0.12) : subtleFill, in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10)
                .strokeBorder(selected ? accent : divider, lineWidth: selected ? 1.5 : 1))
            .contentShape(RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(Text(task.badge.map { "\(task.title) · \($0)" } ?? task.title))
        .accessibilityValue(Text(selected ? task.detail + " · " + tr("已选择", "Selected") : task.detail))
        .accessibilityAddTraits(selected ? [.isSelected] : [])
    }

    @ViewBuilder private var portTaskBody: some View {
        switch model.macPortTask {
        case .convertMod:
            portModTask
        case .convertDLL:
            portDLLTask
        case .sourceAI:
            aiDetails
        case .inspect:
            portInspectTask
        }
    }

    private func portTaskHeading(_ title: String) -> some View {
        Text(title)
            .font(.headline)
            .accessibilityAddTraits(.isHeader)
            .fixedSize(horizontal: false, vertical: true)
    }

    @ViewBuilder private var portZipChip: some View {
        if let zip = model.portZip {
            Text(display((zip as NSString).lastPathComponent))
                .font(.caption).foregroundStyle(.secondary)
                .lineLimit(1).truncationMode(.middle)
                .help(display(zip))
                .contextMenu {
                    Button(tr("复制路径", "Copy path")) { copyToPasteboard(display(zip)) }
                    Button(tr("在 Finder 中显示", "Reveal in Finder")) {
                        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: zip)])
                    }
                }
        }
    }

    private var portModTask: some View {
        VStack(alignment: .leading, spacing: 12) {
            portTaskHeading(tr("把 Windows Mod 包转成 Mac 可安装包", "Turn a Windows mod ZIP into a Mac package"))
            if model.profile == .native {
                HStack(spacing: 8) {
                    conversionActions
                    Text(tr("一步完成选择与导出", "Pick and export in one step"))
                        .font(.caption).foregroundStyle(.secondary)
                }
                if model.portZip != nil {
                    Divider()
                    HStack(spacing: 8) {
                        portZipChip
                        Spacer(minLength: 0)
                        Button(tr("转换已选 ZIP", "Convert selected ZIP")) { Task { await model.packagePort() } }
                            .buttonStyle(.borderedProminent).tint(prominentAccent)
                            .disabled(model.busy != nil)
                    }
                    HStack(spacing: 8) {
                        Button(tr("换个 ZIP…", "Choose another ZIP…")) { model.selectPortZIP() }
                            .disabled(model.busy != nil)
                        Text(tr("想先看包内文件？可切到「检查与验证」。", "Want to look inside first? Switch to Inspect & Test."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                } else {
                    HStack(spacing: 8) {
                        Button(tr("先选择 ZIP 查看内容…", "Choose ZIP to inspect…")) {
                            if model.selectPortZIP() { model.macPortTask = .inspect }
                        }.disabled(model.busy != nil)
                        Text(tr("还没想好？先看看包里有什么，再决定要不要转换。", "Not sure yet? Inspect the package before converting."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
            } else {
                crossoverModTask
            }
        }
    }

    @ViewBuilder private var crossoverModTask: some View {
        Text(tr("当前是 CrossOver 兼容模式：只能检查兼容性、分析接口差异或沿用原手动转换流程，不会使用 Mac 原生插件流程。要转换原生 Mac 插件，请先在设置中切换到「Steam Mac 原生版」。",
                "CrossOver compatibility mode is active: you can check compatibility, compare interfaces or use the legacy manual conversion flow, but native Mac plugins are not used. To convert native Mac plugins, switch to Steam Mac Native in Settings first."))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        Button(tr("前往设置切换版本模式…", "Open Settings to change game mode…")) { model.section = .settings }
        if model.portZip != nil {
            Divider()
            HStack(spacing: 8) {
                portZipChip
                Spacer(minLength: 0)
                Button(tr("转换已选 ZIP", "Convert selected ZIP")) { Task { await model.packagePort() } }
                    .buttonStyle(.borderedProminent).tint(prominentAccent)
                    .disabled(model.busy != nil)
            }
            HStack(spacing: 8) {
                Button(tr("换个 ZIP…", "Choose another ZIP…")) { model.selectPortZIP() }
                    .disabled(model.busy != nil)
                Button(tr("检查 Mod 兼容性", "Check mod compatibility")) { Task { await model.classifyPort() } }
                    .disabled(model.busy != nil || model.portZip == nil)
                Button(tr("分析接口差异", "Compare interfaces")) { Task { await model.analyzePort() } }
                    .disabled(model.busy != nil || model.portZip == nil)
            }
        } else {
            HStack(spacing: 8) {
                Button(tr("选择 Mod ZIP…", "Choose mod ZIP…")) { model.selectPortZIP() }
                    .disabled(model.busy != nil)
                Text(tr("先选 ZIP，再检查兼容性或转换。", "Choose a ZIP first, then check compatibility or convert."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private var portDLLTask: some View {
        VStack(alignment: .leading, spacing: 12) {
            portTaskHeading(tr("处理一个 DLL 或登记已有的 Mac 插件", "Handle one DLL or register a Mac plugin"))
            if model.profile == .native {
                HStack(spacing: 8) {
                    Button { Task { await model.exportMod(full: false) } } label: {
                        Label(tr("导出单个 DLL…", "Port a Single DLL…"), systemImage: "cpu")
                    }
                    .buttonStyle(.borderedProminent).tint(prominentAccent)
                    .disabled(model.busy != nil)
                    Text(tr("选择 DLL，或只含该 DLL 的 ZIP", "Choose a DLL or a ZIP containing only that DLL"))
                        .font(.caption).foregroundStyle(.secondary)
                }
                Divider()
                Text(tr("已有 Mac 版？", "Already have the Mac version?"))
                    .font(.subheadline.weight(.semibold))
                    .accessibilityAddTraits(.isHeader)
                HStack(spacing: 8) {
                    Button(tr("登记 DLL 与 Mac 包…", "Pair DLL with Mac ZIP…")) {
                        Task { await model.registerSingle() }
                    }.disabled(model.busy != nil)
                    Text(tr("优先复用已登记的相同 DLL。只导出 ZIP，不自动安装。", "Reuses registered DLLs with identical content. Exports a ZIP without installing."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            } else {
                Text(tr("单个 DLL 导出与登记配对仅适用于「Steam Mac 原生版」。当前是 CrossOver 兼容模式，请先在设置中切换版本模式，或到「检查与验证」查看包内文件。",
                        "Single-DLL export and pairing require Steam Mac Native. CrossOver compatibility mode is active; switch the game mode in Settings, or use Inspect & Test to look inside the package."))
                    .font(.caption).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Button(tr("前往设置切换版本模式…", "Open Settings to change game mode…")) { model.section = .settings }
            }
            Text(tr("AI 自动移植只适用于完整 Mod ZIP：当 ZIP 含未知 RED4ext DLL 且可解析 REDscript 原生声明时，转换结果才显示「用 AI 自动移植…」入口；裸 DLL 导出不提供。请到「转换 Mod ZIP」选择完整包。",
                    "AI auto-port only applies to a full mod ZIP: the “Port with AI…” entry appears in the conversion result when the ZIP contains an unknown RED4ext DLL with parseable REDscript native declarations. Bare DLL export does not offer it; choose the full package in Convert Mod ZIP."))
                .font(.caption).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var portInspectTask: some View {
        VStack(alignment: .leading, spacing: 12) {
            portTaskHeading(tr("先看清包里有什么，再决定下一步", "See what is inside before you act"))
            VStack(alignment: .leading, spacing: 8) {
                Text(tr("检查 Mod ZIP", "Inspect a mod ZIP"))
                    .font(.subheadline.weight(.semibold))
                    .accessibilityAddTraits(.isHeader)
                HStack(spacing: 8) {
                    Button(tr("选择 Mod ZIP…", "Choose mod ZIP…")) { model.selectPortZIP() }
                        .disabled(model.busy != nil)
                    portZipChip
                }
                HStack(spacing: 8) {
                    Button(model.profile == .native ? tr("查看文件与接口", "Inspect files and interfaces") : tr("检查 Mod 兼容性", "Check mod compatibility")) {
                        Task { await model.classifyPort() }
                    }
                    .disabled(model.busy != nil || model.portZip == nil)
                    Button(tr("分析接口差异", "Compare interfaces")) { Task { await model.analyzePort() } }
                        .disabled(model.busy != nil || model.portZip == nil)
                }
                if model.profile == .native { registerMatchingMacZIPButton }
            }
            Divider()
            dllDetails
        }
    }

    private var portMoreTools: some View {
        DisclosureGroup(tr("更多工具与导出设置", "More tools and export settings")) {
            VStack(alignment: .leading, spacing: 10) {
                Text(tr("导出位置", "Export location"))
                    .font(.subheadline.weight(.semibold))
                    .accessibilityAddTraits(.isHeader)
                portOutputControls
                Divider()
                portProjectControls
                if let result = model.portActionReply {
                    Label(display(result.message), systemImage: result.ok ? "checkmark.circle" : "exclamationmark.triangle")
                        .font(.subheadline)
                        .foregroundStyle(result.ok ? Color.secondary : Color.orange)
                        .textSelection(.enabled)
                    replyNotes(result)
                }
                Divider()
                Text(tr("高级选项", "Advanced options"))
                    .font(.subheadline.weight(.semibold))
                    .accessibilityAddTraits(.isHeader)
                if model.macPortTask == .convertDLL {
                    Text(tr("单个 DLL 任务没有 Mod ZIP 目标。「允许导出未完成的移植材料」仅在「转换 Mod ZIP」「AI 源码移植」或「检查与验证」中可用。",
                            "The Single DLL task has no Mod ZIP target. “Build allowing incomplete output” is available only in Convert Mod ZIP, AI Source Port or Inspect & Test."))
                        .font(.caption).foregroundStyle(.secondary)
                } else if model.portZip != nil {
                    HStack(spacing: 8) {
                        Text(tr("目标 ZIP：", "Target ZIP:"))
                            .font(.caption).foregroundStyle(.secondary)
                        portZipChip
                    }
                }
                VStack(alignment: .leading, spacing: 8) {
                    Button(tr("允许导出未完成的移植材料", "Build allowing incomplete output")) {
                        Task { await model.packagePort(exportPartial: true) }
                    }.disabled(model.busy != nil || model.portZip == nil || model.macPortTask == .convertDLL)
                    HStack {
                        Button(tr("选择移植工具包…", "Choose port kit…")) {
                            let picker = NSOpenPanel()
                            picker.canChooseDirectories = true
                            picker.canChooseFiles = false
                            picker.message = tr("选择可信的源码工具包。生成插件时会运行其中的 CMake 构建脚本。", "Choose a trusted source kit. Building a plugin runs its CMake scripts.")
                            if picker.runModal() == .OK, let folder = picker.url { model.customKit = folder.path }
                        }
                        if let kit = model.customKit {
                            Text(display(URL(fileURLWithPath: kit).lastPathComponent)).lineLimit(1).help(display(kit))
                            Button(tr("使用内置工具包", "Use bundled kit")) { model.customKit = nil }
                        }
                    }.disabled(model.busy != nil)
                }
            }
            .padding(.top, 8)
        }
    }

    private var registerMatchingMacZIPButton: some View {
        Button(tr("登记配套 Mac ZIP…", "Register matching Mac ZIP…")) {
            let picker = NSOpenPanel()
            picker.allowedContentTypes = [.zip]
            picker.message = tr("选择可信发布者为同一 Mod 版本和内置目标版本提供的 Mac ZIP，登记后自动复用。", "Choose a trusted publisher’s Mac ZIP for the same mod version and bundled target build. This pairing will be reused automatically.")
            if picker.runModal() == .OK, let path = picker.url?.path { Task { await model.registerPort(path) } }
        }.disabled(model.busy != nil || model.portZip == nil)
    }

    @ViewBuilder private var portOutputControls: some View {
        Button(tr("选择输出位置…", "Choose output folder…")) { model.choosePortOutput() }
            .disabled(model.busy != nil)
        if let output = model.portOutput {
            Label(display(output), systemImage: "folder")
                .font(.caption).foregroundStyle(.secondary)
                .lineLimit(1).truncationMode(.middle).help(display(output))
                .contextMenu {
                    Button(tr("复制路径", "Copy path")) { copyToPasteboard(display(output)) }
                }
            Button(tr("恢复默认", "Use default")) { model.portOutput = nil }
                .disabled(model.busy != nil)
        } else {
            Text(tr("已选 ZIP 默认导出到来源目录的 mods 文件夹。",
                    "Selected ZIPs default to the mods folder under the source directory."))
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private var portProjectControls: some View {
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

    private var localModelControls: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Label("NightCity Port Lite 0.1", systemImage: "cpu").font(.headline)
                Spacer()
                Label(tr("本机离线", "On device"), systemImage: "lock.shield").foregroundStyle(accent)
            }
            Text(tr("专用微调 · 1.5B · 4 位。仅分析常见 Windows 类型、计时与部分基础调用。无需密钥或本地服务器。不会自动切换到云端。",
                    "Specialized 1.5B · 4-bit. Reviews common Windows types, delays and selected calls. No key, local server or automatic cloud fallback."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            if model.profile == .native {
                Toggle(tr("仅预览源码（无需游戏或 ZIP）", "Source preview only (no game or ZIP required)"),
                       isOn: $model.localSourceOnly)
                    .onChange(of: model.localSourceOnly) { _, _ in model.clearAI() }
                if !model.localSourceOnly {
                    Text(tr("选择与源码匹配的原始 ZIP 和 Mac 游戏目录。核对差异后可手动编译验证。",
                            "Select the matching original ZIP and Mac game folder. Review the diff before building manually."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            HStack {
                Button(tr("在本机生成差异", "Preview local changes")) {
                    Task { await model.localOperation("local-preview") }
                }
                .buttonStyle(.borderedProminent)
                .tint(prominentAccent)
                .disabled(!model.localWeightsPresent || model.aiSource == nil ||
                          (model.profile == .native && !model.localSourceOnly && model.portZip == nil))
                Button(tr("校验模型", "Verify model")) { Task { await model.localOperation("local-model-status") } }
                if !model.localWeightsPresent {
                    Button(tr("下载模型…", "Download model…")) { model.confirmModelDownload = true }
                }
            }
            if let reply = model.localModelReply {
                Text(display(reply.message)).font(.caption).foregroundStyle(reply.localReady == true ? accent : Color.orange)
                replyNotes(reply)
            }
        }
        .padding(12)
        .background(subtleFill, in: RoundedRectangle(cornerRadius: 10))
        .task {
            if model.localModelReply == nil && !model.localWeightsPresent {
                await model.localOperation("local-model-status")
            }
        }
    }

    private var conversionActions: some View {
        Button { Task { await model.exportMod(full: true) } } label: {
            Label(tr("选择 Mod ZIP 并转换…", "Choose Mod ZIP and Convert…"), systemImage: "archivebox")
        }
        .buttonStyle(.borderedProminent).tint(prominentAccent)
        .disabled(model.busy != nil)
    }

    private func conversionResult(_ reply: Reply) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(display(reply.message))
                .font(.subheadline.bold())
                .foregroundStyle(reply.ok ? accent : Color.orange)
                .fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            replyNotes(reply)
            if let lines = reply.details {
                Text(verbatim: display(lines.joined(separator: "\n")))
                    .font(.caption)
                    .textSelection(.enabled)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if reply.needsProjectTrust == true, let label = reply.trustLabel, let digest = reply.trustDigest {
                Text(verbatim: display("\(label) · \(digest.prefix(16))…"))
                    .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if reply.ok, let path = reply.path {
                HStack(spacing: 10) {
                    Button(tr("在访达中显示 ZIP", "Show ZIP in Finder")) {
                        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                    }
                    Button(tr("复制导出路径", "Copy export path")) {
                        copyToPasteboard(display(path))
                    }
                }
            } else if !reply.ok && model.canRetryExport {
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        if reply.inputKind == "mod" {
                            Button(tr("选择配套 Mac ZIP 并重试…", "Retry with Mac ZIP…")) {
                                Task { await model.retryExport(project: false) }
                            }
                        }
                        if reply.needsProjectTrust == true {
                            Button(tr("信任并编译项目…", "Trust and Build Project…")) {
                                Task { await model.retryExport(project: true) }
                            }
                        }
                        if reply.aiPort?.eligible == true {
                            Button(reply.aiPort?.isMultiple == true
                                   ? tr("用 AI 自动移植这些 DLL…", "Port These DLLs with AI…")
                                   : tr("用 AI 自动移植此 DLL…", "Port This DLL with AI…")) {
                                model.requestAI("autoPort")
                            }
                            .disabled(!model.autoPortReady)
                        }
                    }.disabled(model.busy != nil)
                    if reply.aiPort?.eligible == true {
                        if reply.aiPort?.isMultiple == true, let summary = reply.aiPort?.pluginSummary, !summary.isEmpty {
                            let count = reply.aiPort?.items.count ?? 0
                            Text(tr("待自动移植插件（\(count) 个）：\(summary)。将使用你选择的 AI 服务逐个发送对应接口声明、脚本片段和文件布局并在本机编译候选，全部通过后才打包。仅通过静态检查，不代表 Windows 行为或游戏内加载已验证；不会自动安装。",
                                    "Plugins to auto-port (\(count)): \(summary). Uses your chosen AI service to send each plugin's declarations, script excerpts and file layout and compile candidates locally; packages only when all succeed. Static checks only; Windows behavior and in-game loading are not verified. Nothing is installed automatically."))
                                .font(.caption).foregroundStyle(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        } else {
                            Text(tr("将使用你选择的 AI 服务：先发送接口声明、脚本片段和文件布局，再在本机编译候选。仅通过静态检查，不代表 Windows 行为或游戏内加载已验证；不会自动安装。",
                                    "Uses your chosen AI service: declarations, script excerpts and file layout are sent to generate a candidate, then compiled locally. Static checks only; Windows behavior and in-game loading are not verified. Nothing is installed automatically."))
                                .font(.caption).foregroundStyle(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        if !model.autoPortReady {
                            Text(model.profile == .native
                                 ? tr("先确认游戏目录，并在“AI 源码移植”中选择 LM Studio、DeepSeek 或自定义模型并填写模型 ID。",
                                      "First confirm the game folder, then choose LM Studio, DeepSeek or a custom model and set a model ID in AI source porting.")
                                 : tr("自动移植仅适用于「Steam Mac 原生版」。请到「设置」切换版本模式后再试。",
                                      "Auto-port requires Steam Mac Native. Switch the game mode in Settings and try again."))
                                .font(.caption).foregroundStyle(Color.orange)
                        }
                    }
                }
            }
            if let code = reply.recoveredCode {
                Button(tr("导出 C++ 计算片段…", "Export C++ calculations…")) {
                    model.savePatch(code, name: "NightCity-Calculations.cpp")
                }
            }
        }
    }

    private var dllDetails: some View {
        VStack(alignment: .leading, spacing: 9) {
            Text(tr("单个 DLL 快速查看", "Quick DLL review"))
                .font(.subheadline.weight(.semibold))
                .accessibilityAddTraits(.isHeader)
            Text(tr("快速查看导出函数和简单整数计算。不会上传或运行 Windows DLL。",
                    "Quick review shows exports and simple integer calculations. Windows DLLs are never uploaded or executed."))
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack {
                Button(tr("选择 DLL 或 ZIP…", "Choose DLL or ZIP…")) {
                    let picker = NSOpenPanel()
                    picker.allowedContentTypes = [.zip, UTType(filenameExtension: "dll") ?? .data]
                    guard picker.runModal() == .OK, let file = picker.url else { return }
                    Task { await model.reviewDLL(file.path) }
                }
                if let zip = model.portZip {
                    Button(tr("分析已选 ZIP", "Review selected ZIP")) {
                        Task { await model.reviewDLL(zip) }
                    }
                }
            }.disabled(model.busy != nil)
            if model.profile == .native {
                Divider()
                Label(tr("本地行为验证", "Local behavior trial"), systemImage: "testtube.2")
                    .font(.subheadline.weight(.semibold))
                Text(tr("选择一个 DLL 或只含该 DLL 的 ZIP。可测试 Input Loader 0.2.3 的 XML 合并，或核对 Lunar Phases 1.0.5 的部分回调和模拟调度结果。测试只在临时目录运行，不启动游戏，也不生成安装包。",
                        "Choose a DLL or a ZIP containing only that DLL. Test XML merging for Input Loader 0.2.3 or partial callback state and simulated dispatch for Lunar Phases 1.0.5. Tests use a temporary directory. The game stays closed. No package is created."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Button(tr("选择文件并验证行为…", "Choose file and test behavior…")) {
                    let picker = NSOpenPanel()
                    picker.allowedContentTypes = [.zip, UTType(filenameExtension: "dll") ?? .data]
                    guard picker.runModal() == .OK, let file = picker.url else { return }
                    Task { await model.reviewDLL(file.path, trial: true) }
                }.disabled(model.busy != nil)
                Text(tr("需要 Homebrew LLVM 21 和 Xcode 命令行工具。XML 测试还需要本地模型、匹配的 Mac 配置和 RED4ext 0.3.0。",
                        "Requires Homebrew LLVM 21 and Xcode Command Line Tools. XML tests also require local weights, matching Mac configuration and RED4ext 0.3.0."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var aiDetails: some View {
        VStack(alignment: .leading, spacing: 8) {
            portTaskHeading(tr("用 C++ 源码让 AI 生成移植草稿", "Use AI to draft a port from C++ source"))
                HStack(spacing: 8) {
                    Button(tr("选择原始 Mod ZIP…", "Choose original Mod ZIP…")) { model.selectPortZIP() }
                        .disabled(model.busy != nil)
                    if let zip = model.portZip {
                        Text(display(URL(fileURLWithPath: zip).lastPathComponent))
                            .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                            .truncationMode(.middle).help(display(zip))
                    } else if model.onDevice && model.localSourceOnly {
                        Text(tr("仅预览源码时可不选。", "Optional for source-only preview."))
                            .font(.caption).foregroundStyle(.secondary)
                    } else {
                        Text(tr("需要原始 Windows Mod ZIP。", "The original Windows Mod ZIP is required."))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
                Button(tr("用插件名搜索 GitHub 源码", "Search GitHub by plugin name")) {
                    Task { await model.searchSource() }
                }.disabled(model.portZip == nil)
                if let search = model.searchReply {
                    Text(display(search.message))
                    replyNotes(search)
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
                    if let folder = model.aiSource {
                        Text(display(URL(fileURLWithPath: folder).lastPathComponent)).help(display(folder))
                    }
                }
                Picker(tr("模型服务", "Provider"), selection: $model.aiProvider) {
                    Text(tr("NightCity Port Lite（内置）", "NightCity Port Lite (built in)")).tag(Model.localProvider)
                    if model.profile == .native {
                        Text(tr("LM Studio（本机免费）", "LM Studio (free, local)")).tag("LM Studio")
                        Text("DeepSeek").tag("DeepSeek")
                        Text(tr("自定义（OpenAI 兼容）", "Custom (OpenAI compatible)")).tag(Model.customProvider)
                    }
                }.onChange(of: model.aiProvider) { _, provider in
                    model.aiModel = provider == Model.localProvider ? "NightCity Port Lite 0.1" : (provider == "DeepSeek" ? "deepseek-chat" : "")
                    model.aiModels = []
                    model.aiKey = ""
                    model.aiReview = ""
                    model.pendingAIConsent = nil
                    model.clearAI()
                }
                if model.onDevice {
                    localModelControls
                } else {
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
                }
                if let error = model.proposalError {
                    Text(display(error.message)).foregroundStyle(Color.orange).textSelection(.enabled)
                    replyNotes(error)
                }
                if let draft = model.draftReply {
                    Text(display(draft.message)).textSelection(.enabled)
                    if let blocked = draft.blockers, !blocked.isEmpty {
                        DisclosureGroup(tr("需要人工检查（\(blocked.count)）", "Needs review (\(blocked.count))")) {
                            Text(verbatim: display(blocked.joined(separator: "\n"))).font(.caption.monospaced())
                                .textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                        }.foregroundStyle(.orange)
                    }
                    if let patch = draft.details?.joined(separator: "\n"), !patch.isEmpty {
                        ScrollView {
                            Text(verbatim: display(patch))
                                .font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }.frame(height: 160)
                        if model.onDevice {
                            Button(tr("导出补丁…", "Export patch…")) { model.savePatch(patch) }
                        }
                    }
                    if draft.aiDraft != nil {
                        Button(tr("已审阅修改，编译并验证", "Build and verify reviewed changes")) {
                            Task { await model.runAI(build: true) }
                        }
                    }
                }
                if let result = model.buildReply {
                    Text(display(result.message)).textSelection(.enabled)
                    replyNotes(result)
                    if let diagnostics = result.diagnostics {
                        Text(verbatim: display(diagnostics)).font(.caption).textSelection(.enabled)
                    }
                    if result.ok, let path = result.path {
                        Button(tr("在 Finder 显示安装包", "Reveal package in Finder")) {
                            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                        }
                    }
                }
                if !model.onDevice {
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
                        replyNotes(result)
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
                        if let projects = result.portProjects, projects.count > 1 {
                            let joined = projects.joined(separator: " · ")
                            Text(display(tr("移植项目已保存（\(projects.count) 个）：\(joined)",
                                            "Port projects saved (\(projects.count)): \(joined)")))
                                .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                        } else if let project = result.portProject {
                            Text(display(tr("移植项目已保存：\(project)", "Port project saved: \(project)")))
                                .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                        }
                    }
                }
        }.padding(.top, 6).disabled(model.busy != nil)
    }

    @ViewBuilder private var statusDetails: some View {
        if let report = model.doctor?.report {
            Label(display(report.verdictLabel), systemImage: report.verdict == "ok" ? "checkmark.circle" : "exclamationmark.triangle")
                .font(.headline).foregroundStyle(report.verdictColor)
                .textSelection(.enabled)
            if let error = report.error {
                Text(display(error)).font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if let version = report.gameVersion, report.gameUuid != nil {
                Text(display(tr("游戏版本：\(version)", "Game version · \(version)")))
                    .font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if let loader = report.red4extVersion {
                Text(display(tr("RED4ext：\(loader) · 支持游戏 \(report.supportedVersion ?? "未知")",
                                "RED4ext \(loader) · Supports \(report.supportedVersion ?? "unknown")")))
                    .font(.subheadline).foregroundStyle(.secondary).textSelection(.enabled)
            }
            if let note = report.verdictNote {
                Text(display(note)).font(.subheadline).foregroundStyle(report.verdictColor).textSelection(.enabled)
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
            replyNotes(result)
            if let collisions = result.collisions {
                ForEach(collisions) { conflict in
                    VStack(alignment: .leading, spacing: 6) {
                        Label(display(conflict.path), systemImage: "exclamationmark.triangle")
                            .font(.system(.caption, design: .monospaced)).foregroundStyle(.orange).textSelection(.enabled)
                        ForEach(conflict.packages, id: \.self) { path in
                            HStack {
                                Text(verbatim: display(URL(fileURLWithPath: path).lastPathComponent)).help(display(path))
                                Spacer()
                                if let key = model.packages.first(where: { $0.path == path && $0.manageable == true })?.modID {
                                    Button(tr("详情", "Details")) { model.openManager(focus: key) }
                                }
                                Button(tr("记录", "History")) {
                                    model.historySearch = URL(fileURLWithPath: path).lastPathComponent
                                    model.historyFilter = "all"
                                    model.section = .history
                                }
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
                     + tr("如需强制重装，请先在「操作记录」页回退对应记录，再重新预览安装。", " To reinstall, roll back the matching entry in History and preview again."))
                    .font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                    .textSelection(.enabled)
            }
            if let order = result.order {
                Text(tr("安装顺序", "Install order")).font(.subheadline.weight(.semibold))
                Text(display(order.joined(separator: "  →  ")))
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
                    VStack(alignment: .leading, spacing: 2) {
                        if let source = change.source {
                            Text(verbatim: display(source)).font(.caption.weight(.medium)).foregroundStyle(.secondary)
                        }
                        Label(display(change.path), systemImage: change.replace ? "arrow.trianglehead.clockwise" : "plus")
                            .font(.system(size: 11, design: .monospaced))
                            .foregroundStyle(change.replace ? Color.orange : Color.secondary)
                            .textSelection(.enabled)
                    }
                    .contextMenu {
                        Button(tr("复制变更路径", "Copy file path")) {
                            copyToPasteboard(display(change.path))
                        }
                        if let source = change.source {
                            Button(tr("复制来源包名", "Copy source package")) {
                                copyToPasteboard(display(source))
                            }
                        }
                        Button(tr("在操作记录中搜索此文件", "Find file in History")) {
                            model.historySearch = change.path
                            model.historyFilter = "all"
                            model.section = .history
                        }
                    }
                }
            }
        } else {
            emptyResult(tr("在上方勾选 Mod 后点击底部「预览安装」，这里会显示安装顺序、待写入文件及冲突提示。",
                           "Select mods above and click Preview install to inspect install order, file changes, and missing requirements."),
                        icon: "list.bullet.rectangle")
        }
    }

    @ViewBuilder private var frameworkBanner: some View {
        if model.profile == .native, let state = model.frameworkState {
            if !state.missing.isEmpty {
                Label(tr("Mac 前置缺少：\(state.missing.map(frameworkName).joined(separator: listSeparator()))",
                         "Missing Mac frameworks: \(state.missing.map(frameworkName).joined(separator: ", "))"),
                      systemImage: "exclamationmark.triangle")
                    .font(.subheadline).foregroundStyle(Color.orange)
                    .fixedSize(horizontal: false, vertical: true)
            } else if state.needsAttention {
                Label(tr("前置检查有异常，请到「状态检查」查看。", "Some framework checks need attention. Open Status & Health."),
                      systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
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
        if !model.damagedRecords.isEmpty {
            Text(tr("以下备份目录缺少有效记录。请保留目录并从备份恢复原记录，然后重新检查游戏。",
                    "Keep these folders. Restore the original journals from backup, then check the game again."))
                .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            ForEach(model.damagedRecords, id: \.self) { id in
                Button {
                    if let root = model.doctor?.path {
                        let url = URL(fileURLWithPath: root).appendingPathComponent(".cp2077-mod-installer").appendingPathComponent(id)
                        NSWorkspace.shared.activateFileViewerSelecting([url])
                    }
                } label: { Label(id, systemImage: "folder") }
            }
        }
        if !model.historyKnown {
            emptyResult(unknownHistoryText, icon: "exclamationmark.triangle")
        } else if model.records.isEmpty && !model.damagedRecords.isEmpty {
            EmptyView()
        } else if model.records.isEmpty {
            if model.profile == .native, let state = model.frameworkState, !state.needsAttention, !state.installed.isEmpty {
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
                if !model.historySearch.isEmpty {
                    Button {
                        model.historySearch = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(tr("清除记录搜索", "Clear history search"))
                }
                Picker(tr("记录状态", "Record status"), selection: $model.historyFilter) {
                    Text(tr("全部记录", "All records")).tag("all")
                    Text(tr("已安装", "Installed")).tag("installed")
                    Text(tr("已回退", "Rolled back")).tag("rolled-back")
                    Text(tr("未完成", "Interrupted")).tag("unfinished")
                }
                .labelsHidden()
                .fixedSize()
                .accessibilityLabel(tr("记录状态筛选", "Filter by record status"))
            }
            let matches = model.filteredRecords
            if matches.isEmpty {
                emptyResult(tr("没有匹配的安装记录。", "No matching installations."), icon: "magnifyingglass")
            }
            ForEach(matches) { record in
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(verbatim: display(record.title))
                                .font(.headline)
                                .lineLimit(2)
                                .help(display(record.title))
                            Text(tr("\(record.label) · \(record.count) 个文件", "\(record.label) · \(record.count) files"))
                                .font(.subheadline)
                                .foregroundStyle(record.unfinished ? Color.orange : Color.secondary)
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
                    .contentShape(Rectangle())
                    .contextMenu {
                        Button(tr("复制记录摘要", "Copy record summary")) {
                            let summary = "\(display(record.title)) · \(record.label) · \(record.count) · \(record.date)"
                            copyToPasteboard(summary)
                        }
                        Button(tr("复制事务 ID", "Copy transaction ID")) {
                            copyToPasteboard(record.id)
                        }
                        if record.status != "rolled-back" && !(model.needsRecovery && !record.unfinished) {
                            Divider()
                            Button(record.unfinished ? tr("恢复备份…", "Recover…") : tr("回退此记录…", "Roll back…")) {
                                model.pendingRollback = record
                            }.disabled(model.busy != nil)
                        }
                    }

                    DisclosureGroup(tr("查看文件", "Show files")) {
                        LazyVStack(alignment: .leading, spacing: 5) {
                            ForEach(record.files, id: \.path) { file in
                                HStack(alignment: .firstTextBaseline) {
                                    if !record.unfinished {
                                        Text(record.status == "rolled-back"
                                             ? (file.replace ? tr("已还原", "Restored") : tr("已移除", "Removed"))
                                             : (file.removed == true ? tr("已移除", "Removed") : (file.replace ? tr("已替换", "Replaced") : tr("已新增", "Added"))))
                                            .foregroundStyle(.secondary)
                                    }
                                    Text(verbatim: display(file.path)).textSelection(.enabled)
                                }
                                .font(.caption)
                                .contextMenu {
                                    Button(tr("复制文件路径", "Copy file path")) {
                                        copyToPasteboard(display(file.path))
                                    }
                                    Button(tr("搜索涉及此文件的记录", "Search records for this file")) {
                                        model.historySearch = file.path
                                    }
                                    if let gameRoot = model.game ?? model.doctor?.path {
                                        let target = URL(fileURLWithPath: gameRoot).appendingPathComponent(file.path)
                                        if FileManager.default.fileExists(atPath: target.path) {
                                            Button(tr("在 Finder 中显示", "Reveal in Finder")) {
                                                NSWorkspace.shared.activateFileViewerSelecting([target])
                                            }
                                        }
                                    }
                                }
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
                Rectangle().fill(divider).frame(height: 1)
            }
            if model.damagedRecords.isEmpty && !model.needsRecovery && model.historyFilter == "all" && model.historySearch.isEmpty && model.records.contains(where: { $0.status != "rolled-back" }) {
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
            return tr("预览显示所选 Mod 的文件已齐全，无需写入。若想重装，请先在操作记录中回退对应记录。", "All selected files match. To reinstall, roll back the matching history entry first.")
        }
        return tr("将写入 \(model.activeChanges.count) 个文件（已有文件会先备份）。", "Write \(model.activeChanges.count) files and back up existing copies.")
    }

    private var footer: some View {
        HStack(spacing: 10) {
            if let busy = model.busy {
                if let progress = model.progress {
                    VStack(alignment: .leading, spacing: 4) {
                        HStack(spacing: 8) {
                            Text("\(progress.label)  \(progress.completed) / \(progress.total)")
                                .font(.caption).monospacedDigit()
                            elapsedTimeBadge
                        }
                        ProgressView(value: Double(progress.completed), total: Double(progress.total))
                            .progressViewStyle(.linear)
                            .frame(maxWidth: 240)
                            .accessibilityLabel(progress.label)
                            .accessibilityValue("\(progress.completed) / \(progress.total)")
                    }
                    .help(busy)
                } else {
                    ProgressView()
                        .controlSize(.small)
                        .accessibilityLabel(tr("正在执行任务", "Task in progress"))
                    Text(busy)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                        .help(busy)
                    elapsedTimeBadge
                }
                if model.cancelEnabled {
                    Button {
                        model.cancelCurrent()
                    } label: {
                        Label(tr("取消", "Cancel"), systemImage: "stop.circle")
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.small)
                    .accessibilityLabel(tr("取消当前操作", "Cancel current operation"))
                    .help(tr("中止当前操作 (⌘.)，已完成的部分会保留或可回退。",
                             "Stop the current operation (⌘.). Finished parts are kept or can be rolled back."))
                }
            } else if let feedback = model.feedback {
                if feedback.isCancelled && (feedback.warnings ?? []).isEmpty && (feedback.details ?? []).isEmpty {
                    Label(display(feedback.message), systemImage: "stop.circle")
                        .font(.subheadline)
                        .lineLimit(2)
                        .foregroundStyle(Color.secondary)
                } else {
                    let hasWarnings = !(feedback.warnings ?? []).isEmpty
                    let unverifiedExport = hasWarnings && feedback.ok && feedback.path != nil && feedback.path == model.dllReply?.path
                    if !feedback.ok || hasWarnings {
                        Button(tr("详情", "Details")) { model.showError = true }
                    }
                    Label(
                        unverifiedExport ? tr("实验性导出包未在游戏内验证。", "Experimental export: not verified in-game.") : display(feedback.message),
                        systemImage: !feedback.ok
                            ? "exclamationmark.circle"
                            : (hasWarnings ? "exclamationmark.triangle" : "checkmark.circle")
                    )
                    .font(.subheadline)
                    .lineLimit(2)
                    .foregroundStyle(!feedback.ok || hasWarnings ? Color.orange : Color.secondary)
                    .help(display(([feedback.message] + (feedback.warnings ?? []) + (feedback.details ?? [])).joined(separator: "\n")))
                }
            }
            Spacer(minLength: 8)
            Button(tr("启动游戏", "Launch game")) { model.confirmPlay = true }
                .disabled(!model.canModifyGame || model.doctor?.ok != true)
            Button(tr("预览安装", "Preview install")) { Task { await model.prepare() } }
                .disabled(!model.canPrepare)
            Button(installButtonTitle) { model.confirmInstall = true }
                .buttonStyle(.borderedProminent)
                .tint(model.activeChanges.isEmpty && model.preview != nil ? Color.gray : prominentAccent)
                .help(installButtonHelp)
                .disabled(!model.canInstall)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
        .background(sidebar)
    }

    @ViewBuilder private var elapsedTimeBadge: some View {
        if let started = model.operationStartedAt {
            TimelineView(.periodic(from: started, by: 1.0)) { context in
                let seconds = max(0, Int(context.date.timeIntervalSince(started)))
                Text(tr("已用时 \(seconds)s", "Elapsed \(seconds)s"))
                    .font(.caption)
                    .monospacedDigit()
                    .foregroundStyle(.secondary)
            }
        }
    }
}

private struct WelcomeGuide: View {
    @ObservedObject var model: Model
    @AppStorage("hide-local-paths") private var hidePaths = false
    private var step: Int { model.guideStep }
    private var titles: [String] {
        [tr("欢迎使用", "Welcome"), tr("游戏目录", "Game folder"),
         tr("检查前置", "Frameworks"), tr("Mod 来源", "Mod library")]
    }
    private func display(_ value: String) -> String { hidePaths ? model.redact(value) : value }

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack {
                Image(nsImage: NSApplication.shared.applicationIconImage).resizable().frame(width: 44, height: 44)
                VStack(alignment: .leading, spacing: 2) {
                    Text(appName).font(.title2.bold())
                    Text(tr("首次引导", "Setup guide") + "  ·  \(step + 1) / 4")
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Button(tr("跳过", "Skip")) { model.finishGuide(openStatus: false) }
                    .disabled(model.busy != nil)
            }
            HStack(spacing: 8) {
                ForEach(titles.indices, id: \.self) { index in
                    VStack(alignment: .leading, spacing: 7) {
                        Capsule().fill(index <= step ? accent : divider).frame(height: 4)
                        Text(titles[index]).font(.caption.weight(.semibold))
                            .foregroundStyle(index == step ? accent : .secondary)
                    }
                }
            }
            VStack(alignment: .leading, spacing: 14) {
                switch step {
                case 0: preferences
                case 1: gameFolder
                case 2: dependencies
                default: sourceFolder
                }
            }
            .disabled(model.busy != nil)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .padding(20).background(panel, in: RoundedRectangle(cornerRadius: 14))
            HStack {
                if let busy = model.busy {
                    ProgressView().controlSize(.small)
                    Text(busy).font(.caption)
                } else if step > 0 {
                    Button(tr("上一步", "Back")) { model.guideStep -= 1 }
                }
                Spacer()
                Button(step == 3 ? tr("完成，查看状态", "Finish and review status") : tr("下一步", "Continue")) {
                    if step == 3 { model.finishGuide(openStatus: true) }
                    else {
                        if step == 1 && model.doctor == nil { Task { await model.checkGame() } }
                        model.guideStep += 1
                    }
                }
                .keyboardShortcut(.defaultAction)
                .buttonStyle(.borderedProminent).tint(prominentAccent)
                .disabled(model.busy != nil)
            }
        }
        .padding(26).frame(width: 592, height: 462)
        .background(windowBackground)
    }

    private var preferences: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(tr("先选择语言与外观", "Choose a language and appearance")).font(.title3.bold())
            Picker("Language / 语言", selection: Binding(get: { model.language }, set: { value in
                model.language = value
                if model.doctor != nil { Task { await model.refreshForLanguage() } }
            })) {
                Text("English").tag("en")
                Text("简体中文").tag("zh")
            }.pickerStyle(.segmented)
            Picker(tr("外观", "Appearance"), selection: $model.appearance) {
                ForEach(AppAppearance.allCases) { item in Text(item.title).tag(item) }
            }.pickerStyle(.segmented)
            Text(tr("引导只检查文件，配置前置和安装 Mod 都需要另行确认。以后可以从「帮助与反馈」重新打开。",
                    "The guide only checks files. Framework setup and mod installation each require confirmation. Reopen this guide from Help & Feedback."))
                .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }

    private var gameFolder: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(tr("选择你使用的游戏版本", "Choose your game edition")).font(.title3.bold())
            Picker(tr("版本", "Edition"), selection: Binding(get: { model.profile }, set: { value in
                Task { await model.setProfile(value) }
            })) {
                ForEach(Profile.allCases) { mode in Text(mode.title).tag(mode) }
            }.pickerStyle(.segmented).labelsHidden()
            Text(model.profile == .native
                 ? tr("选择包含游戏 App 的 Steam 安装目录。", "Choose the Steam folder containing the game app.")
                 : tr("选择 CrossOver 容器里包含 bin 和 archive 的目录。", "Choose the folder containing bin and archive in the CrossOver bottle."))
            HStack {
                Button(tr("自动检测", "Detect automatically")) { Task { await model.setGame(nil) } }
                Button(tr("选择游戏目录…", "Choose game folder…")) { model.selectFolder(forGame: true) }
            }
            Text(display(model.doctor?.path ?? model.game ?? tr("下一步将自动查找目录。", "Continue to detect the folder automatically.")))
                .foregroundStyle(.secondary).lineLimit(2).truncationMode(.middle)
            if model.doctor == nil, let error = model.feedback, !error.ok {
                Text(display(error.message)).font(.caption).foregroundStyle(.orange).lineLimit(2)
            }
        }
    }

    @ViewBuilder private var dependencies: some View {
        if model.busy != nil {
            Text(tr("正在读取本机状态…", "Reading local status…")).font(.headline)
        } else if model.doctor == nil {
            Label(tr("还没找到游戏目录", "Game folder not found"), systemImage: "folder.badge.questionmark").font(.headline)
            Text(display(model.feedback?.message ?? tr("上一步可手动选择目录。", "Go back to select the folder manually."))).lineLimit(4)
            Text(tr("可以先设置 Mod 来源，稍后再到「设置」选择游戏目录。", "Set up your library now and choose a game folder later in Settings."))
                .foregroundStyle(.secondary)
        } else if model.profile == .native, let state = model.frameworkState {
            Text(tr("Mac 前置概览", "Mac frameworks")).font(.title3.bold())
            VStack(alignment: .leading, spacing: 5) {
                ForEach(state.checks ?? []) { check in
                    HStack {
                        Label(frameworks.first { $0.0 == check.name }?.1 ?? check.name,
                              systemImage: check.attention ? "exclamationmark.circle" : "checkmark.circle")
                            .foregroundStyle(check.attention ? Color.orange : accent)
                        Spacer()
                        Text(check.originTitle).foregroundStyle(.secondary)
                    }
                }
            }
            Text(tr("完成后到「状态检查」核对兼容性并配置前置。在线配置需要能连接 GitHub，也可准备离线 ZIP。",
                    "Review compatibility and configure frameworks in Status & Health after the guide. Online setup needs GitHub access. Offline ZIPs are also supported."))
                .font(.caption).fixedSize(horizontal: false, vertical: true)
        } else {
            Label("CrossOver", systemImage: "shippingbox").font(.title3.bold())
            Text(tr("把 Windows 前置 ZIP 放入来源目录的 frameworks 子目录。安装预览会列出所需的依赖和文件变化。",
                    "Put Windows framework ZIPs in the frameworks subfolder of your source folder. The install preview lists dependencies and file changes."))
            Text(display(model.doctor?.message ?? "")).foregroundStyle(.secondary).lineLimit(3)
        }
    }

    private var sourceFolder: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(tr("选择独立的 Mod 来源目录", "Choose a separate mod library")).font(.title3.bold())
            Text(display(model.source)).foregroundStyle(.secondary).lineLimit(2).truncationMode(.middle)
            Button(tr("选择或新建来源目录…", "Choose or create a source folder…")) { model.selectFolder(forGame: false) }
            Text(model.profile == .native
                 ? tr("普通 ZIP 放在 mods 子目录，离线前置放在 native-setup。也可以直接在文件库添加 ZIP。", "Use mods for mod ZIPs and native-setup for offline frameworks. You can also add a ZIP directly in the library.")
                 : tr("普通 ZIP 放在 mods 子目录，Windows 前置放在 frameworks。也可以直接在文件库添加 ZIP。", "Use mods for mod ZIPs and frameworks for Windows prerequisites. You can also add a ZIP directly in the library."))
            Text(tr("导入列表按游戏模式保存在本机。不会移动原文件。", "Import lists are saved locally per edition. Original files stay in place."))
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

// MARK: - Managed mods

private func operationTitle(_ action: String) -> String {
    switch action {
    case "disable": tr("停用", "Disable")
    case "enable": tr("启用", "Enable")
    case "uninstall": tr("卸载", "Uninstall")
    case "restore": tr("恢复", "Restore")
    case "cleanup": tr("清理备份", "Clean backups")
    default: tr("切换方案", "Switch profile")
    }
}

struct ManagedMod: Decodable, Identifiable {
    let id, name: String
    let active: Bool
    let size: Int64
    let fileCount: Int
    let installed, updated: Double
    let needs: [String]
    var portWarning: String? = nil
}

struct ManagedFile: Decodable, Identifiable {
    let path, status, hash: String
    let owners: [String]
    let replaces: Bool
    let actual: String?
    var id: String { path }
    var label: String {
        switch status {
        case "match": tr("一致", "Matches")
        case "shared": tr("共用", "Shared")
        case "changed": tr("外部修改", "External change")
        case "shadowed": tr("被覆盖", "Overridden")
        case "external": tr("外部文件", "External file")
        default: tr("未写入", "Absent")
        }
    }
}

struct LibraryIssue: Decodable {
    let path, reason: String
    let owners, packages: [String]
    var label: String {
        switch reason {
        case "shared": tr("内容相同，只写入一次", "Identical contents, written once")
        case "script": tr("不同目录有同名脚本，请核对定义", "Same script name in different folders. Check definitions.")
        case "external": tr("安装后被修改或移走", "Changed or missing since installation")
        case "dependency": tr("缺少依赖或前置检查未通过", "Missing dependency or failed framework check")
        case "version": tr("同一前置有多个不同的包，需确认版本", "Multiple builds of the same framework. Check versions.")
        default: tr("同一目标有不同内容", "Different contents at the same path")
        }
    }
}

struct RestorePoint: Decodable, Identifiable {
    let id, name: String
    let time: Double
    let files, names: [String]
    let available: Bool
}

struct FileDelta: Decodable, Identifiable {
    let path, new, source: String
    let old: String?
    var id: String { path }
    var label: String {
        if new == "removed" { return tr("移除", "Remove") }
        return old == nil ? tr("新增", "Add") : tr("替换", "Replace")
    }
}

struct ModNotes: Codable {
    var version = ""
    var author = ""
    var tags = ""
    var note = ""
    var favorite = false
}

struct ProfileEntry: Codable, Identifiable {
    let id, name, version: String
}

struct ModProfile: Codable, Identifiable {
    var id = UUID()
    var format = 1
    var edition, name: String
    var items: [ProfileEntry]
    func valid(for edition: String) -> Bool {
        format == 1 && self.edition == edition && items.count <= 5000 && name.count <= 120 &&
        !name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
        Set(items.map(\.id)).count == items.count && items.allSatisfy {
            $0.id.count == 64 && $0.id.allSatisfy { "0123456789abcdef".contains($0) } &&
            !$0.name.contains("/") && !$0.name.contains("\\") && $0.name.count <= 512 && $0.version.count <= 120
        }
    }
}

@MainActor
final class LibrarySession: ObservableObject {
    @Published var page = "mods"
    @Published var focus: String?
    @Published var search = ""
    @Published var onlyFavorites = false
    @Published var status = ""
    @Published var problem = false
    @Published var details: [ManagedFile] = []
    @Published var issues: [LibraryIssue] = []
    @Published var points: [RestorePoint] = []
    @Published var reclaim: Int64 = 0
    @Published var pointLabel = ""
    @Published var review: Reply?
    @Published var pending: Request?
    @Published var chosen: UUID?
    @Published var draftName = ""
    @Published var draft: [ProfileEntry] = []
    @Published var confirmDelete = false
    @Published var profiles: [ModProfile] = [] {
        didSet {
            if let data = try? JSONEncoder().encode(profiles) {
                UserDefaults.standard.set(data, forKey: "mod-profiles-v1")
            }
        }
    }
    @Published var notes: [String: ModNotes] = [:] {
        didSet {
            if let data = try? JSONEncoder().encode(notes) {
                UserDefaults.standard.set(data, forKey: "mod-notes-v1")
            }
        }
    }

    init() {
        let defaults = UserDefaults.standard
        if let data = defaults.data(forKey: "mod-profiles-v1") {
            profiles = (try? JSONDecoder().decode([ModProfile].self, from: data)) ?? []
        }
        if let data = defaults.data(forKey: "mod-notes-v1") {
            notes = (try? JSONDecoder().decode([String: ModNotes].self, from: data)) ?? [:]
        }
    }

    func entry(_ mod: ManagedMod) -> ProfileEntry {
        ProfileEntry(id: mod.id, name: mod.name, version: notes[mod.id]?.version ?? "")
    }

    func select(_ profile: ModProfile?, fallback: [ManagedMod] = []) {
        chosen = profile?.id
        draftName = profile?.name ?? ""
        draft = profile?.items ?? fallback.filter(\.active).map(entry)
        status = ""
    }

    func inform(_ text: String, error: Bool = false) {
        status = text
        problem = error
    }

    func save(_ edition: String, copy: Bool = false) {
        let title = draftName.trimmingCharacters(in: .whitespacesAndNewlines)
        var value = ModProfile(edition: edition, name: title, items: draft)
        if copy { value.name += tr(" 副本", " copy") }
        guard value.valid(for: edition) else {
            inform(tr("请填写不超过 120 字的方案名并核对清单。", "Check the manifest and enter a name of up to 120 characters."), error: true)
            return
        }
        if !copy, let id = chosen, let index = profiles.firstIndex(where: { $0.id == id }) {
            value.id = id
            profiles[index] = value
        } else {
            profiles.append(value)
        }
        select(value)
        inform(tr("已保存方案。切换前仍需预览。", "Profile saved. Preview before switching."))
    }

    func importProfile(_ edition: String) {
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.json]
        guard picker.runModal() == .OK, let file = picker.url else { return }
        guard let size = try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize, size <= 4_194_304,
              let data = try? Data(contentsOf: file),
              var value = try? JSONDecoder().decode(ModProfile.self, from: data), value.valid(for: edition) else {
            inform(tr("方案格式无效、过大或游戏模式不同。", "The profile is invalid, too large or for a different edition."), error: true)
            return
        }
        value.id = UUID()
        profiles.append(value)
        select(value)
        inform(tr("已导入清单。缺失的 ZIP 需单独添加。", "Manifest imported. Add missing ZIPs separately."))
    }

    func exportProfile(_ edition: String) {
        let value = ModProfile(edition: edition, name: draftName, items: draft)
        guard value.valid(for: edition) else { return }
        let picker = NSSavePanel()
        picker.allowedContentTypes = [.json]
        picker.nameFieldStringValue = "NightCity-Profile.json"
        guard picker.runModal() == .OK, let url = picker.url else { return }
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            try encoder.encode(value).write(to: url, options: .atomic)
            inform(tr("已导出方案清单。", "Profile manifest exported."))
        } catch {
            inform(tr("无法写入，请检查目标目录。", "Could not write the file. Check the destination."), error: true)
        }
    }

    func load(_ model: Model, page: String, focus: String? = nil) async {
        guard model.busy == nil else { return }
        self.page = page
        self.focus = focus
        details = []
        issues = []
        status = ""
        review = nil
        pending = nil
        if page == "profiles" { return }
        if page == "mods" && focus == nil { return }
        guard model.doctor?.path != nil else {
            inform(tr("请先在「状态检查」核对游戏目录。", "Verify the game folder in Status & Health first."), error: true)
            return
        }
        model.busy = tr("正在核对文件", "Checking files")
        defer { model.busy = nil }
        let command = page == "mods" ? "library-info" : (page == "conflicts" ? "library-conflicts" : "library-points")
        var input = model.request(command)
        input.ids = focus.map { [$0] }
        input.files = model.packages.filter { pkg in
            pkg.errors.isEmpty && (focus == nil || pkg.modID == focus)
        }.map(\.path)
        let result = await model.perform(input)
        if result.ok {
            details = result.contents ?? []
            issues = result.issues ?? []
            points = result.points ?? []
            reclaim = result.reclaim ?? 0
        } else {
            inform(result.message, error: true)
        }
    }

    func plan(_ model: Model, _ action: String, ids: [String] = [], point: String? = nil) async {
        guard model.canModifyGame else { return }
        model.busy = tr("正在预检管理操作", "Checking changes")
        defer { model.busy = nil }
        var request = model.request("library-plan")
        request.ids = ids
        request.action = action
        request.point = point
        let keys = Set(ids)
        request.files = model.packages.filter { keys.contains($0.modID ?? "") && $0.manageable == true }.map(\.path)
        let result = await model.perform(request)
        if result.ok {
            review = result
            pending = request
            status = ""
        } else {
            inform(result.message, error: true)
        }
    }

    func apply(_ model: Model, savePoint: Bool = false) async {
        guard model.canModifyGame else { return }
        var request = model.request(savePoint ? "library-save" : "library-apply")
        if savePoint {
            request.label = pointLabel
        } else {
            guard let original = pending, let token = review?.token, original.game == request.game,
                  original.profile == request.profile, review?.issues?.isEmpty == true else { return }
            request.ids = original.ids
            request.action = original.action
            request.point = original.point
            request.files = original.files
            request.token = token
        }
        model.busy = tr("正在应用已确认的变更", "Applying confirmed changes")
        let answer = await model.perform(request, cancellable: false)
        model.busy = nil
        review = nil
        pending = nil
        if savePoint && answer.ok { pointLabel = "" }
        if !savePoint {
            model.resetPreview()
            await model.checkGame(preserveUI: true)
        }
        await load(model, page: page, focus: request.action == "uninstall" ? nil : focus)
        inform(answer.message, error: !answer.ok)
        model.feedback = answer
    }
}


private struct LibraryScreen: View {
    @ObservedObject var model: Model
    @StateObject private var ui = LibrarySession()
    @AppStorage("hide-local-paths") private var hidePaths = false

    private var edition: String { model.profile.rawValue }
    private var catalog: [ManagedMod] {
        var result = model.managed
        var seen = Set(result.map(\.id))
        for package in model.packages where package.manageable == true {
            if let id = package.modID, seen.insert(id).inserted {
                result.append(ManagedMod(id: id, name: URL(fileURLWithPath: package.path).lastPathComponent,
                                         active: false, size: package.size ?? 0, fileCount: package.fileCount ?? 0,
                                         installed: 0, updated: 0, needs: package.needs))
            }
        }
        return result
    }
    private func display(_ text: String) -> String { hidePaths ? model.redact(text) : text }
    private func date(_ time: Double) -> String {
        Date(timeIntervalSince1970: time).formatted(date: .numeric, time: .shortened)
    }
    private func size(_ bytes: Int64) -> String {
        bytes == 0 ? "0 B" : ByteCountFormatter.string(fromByteCount: bytes, countStyle: .file)
    }
    private func fileCount(_ count: Int) -> String {
        tr("\(count) 个文件", count == 1 ? "1 file" : "\(count) files")
    }
    private func state(_ item: ManagedMod) -> String {
        if item.active { return tr("已启用", "Enabled") }
        return item.installed == 0 ? tr("候选包", "Candidate") : tr("已停用", "Disabled")
    }
    private func history(_ value: String) {
        model.historyFilter = "all"
        model.historySearch = value
        model.section = .history
        model.showManager = false
    }
    private func navigate(_ page: String, _ id: String? = nil) {
        Task { await ui.load(model, page: page, focus: id) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Label(tr("Mod 管理", "Mod Manager"), systemImage: "square.stack.3d.up")
                    .font(.title2.bold()).foregroundStyle(accent)
                Text(model.profile.title).font(.callout).foregroundStyle(.secondary)
                Spacer()
                Button(tr("完成", "Done")) { model.showManager = false }
                    .keyboardShortcut(.cancelAction).disabled(model.busy != nil)
            }
            Picker(tr("管理工具", "Management tools"), selection: Binding(get: { ui.page }, set: { navigate($0) })) {
                Text(tr("Mod 详情", "Mod details")).tag("mods")
                Text(tr("配置方案", "Profiles")).tag("profiles")
                Text(tr("冲突检查", "Conflicts")).tag("conflicts")
                Text(tr("恢复点", "Restore points")).tag("points")
            }.labelsHidden().pickerStyle(.segmented).disabled(ui.review != nil || model.busy != nil)

            Group {
                if let result = ui.review { preview(result) }
                else {
                    switch ui.page {
                    case "profiles": profiles
                    case "conflicts": conflicts
                    case "points": backups
                    default: modList
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .padding(14).background(panel, in: RoundedRectangle(cornerRadius: 12))
            .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(divider))
            .disabled(model.busy != nil)
            if let busy = model.busy {
                HStack { ProgressView().controlSize(.small); Text(busy) }
            } else if !ui.status.isEmpty {
                Text(display(ui.status)).foregroundStyle(ui.problem ? Color.orange : accent)
                    .lineLimit(3).textSelection(.enabled)
            } else if !model.canModifyGame {
                Text(tr("请检查游戏目录和操作记录，解决未完成的事务后再应用变更。",
                        "Check the game folder and History. Resolve interrupted transactions before applying changes."))
                    .foregroundStyle(.orange)
            } else {
                Text(tr("仅管理有明确文件归属的普通 Mod。旧版安装、前置和专用运行时仍从操作记录回退。",
                        "Use History for older installs, frameworks and special runtimes. Only tracked mods can be switched individually."))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(20).frame(width: 834, height: 568).background(windowBackground)
        .task {
            ui.select(nil, fallback: model.managed)
            let page = model.managerStart
            await ui.load(model, page: page, focus: model.managerFocus ?? (page == "mods" ? catalog.first?.id : nil))
        }
        .alert(tr("删除此配置方案？", "Delete this profile?"), isPresented: $ui.confirmDelete) {
            Button(tr("取消", "Cancel"), role: .cancel) {}
            Button(tr("删除", "Delete"), role: .destructive) {
                ui.profiles.removeAll { $0.id == ui.chosen }
                ui.select(nil, fallback: model.managed)
            }
        } message: {
            Text(tr("已安装的文件会保留。", "Installed files will be kept."))
        }
    }

    private var modList: some View {
        let all = catalog
        let visible = all.filter { mod in
            let note = ui.notes[mod.id] ?? ModNotes()
            return (!ui.onlyFavorites || note.favorite) && (ui.search.isEmpty ||
                [mod.name, note.tags, note.author, note.note, note.version].contains { $0.localizedCaseInsensitiveContains(ui.search) })
        }
        return HStack(alignment: .top, spacing: 14) {
            VStack(alignment: .leading) {
                HStack {
                    TextField(tr("搜索名称、标签或作者", "Search name, tag or author"), text: $ui.search)
                    Toggle(isOn: $ui.onlyFavorites) {
                        Label(tr("仅收藏", "Favorites only"), systemImage: ui.onlyFavorites ? "star.fill" : "star")
                    }.toggleStyle(.button).labelStyle(.iconOnly)
                }
                ScrollView {
                    LazyVStack(spacing: 5) {
                        ForEach(visible) { item in
                            Button {
                                navigate("mods", item.id)
                            } label: {
                                VStack(alignment: .leading, spacing: 5) {
                                    Text(verbatim: item.name).fontWeight(.medium).lineLimit(2).truncationMode(.middle)
                                    HStack {
                                        if ui.notes[item.id]?.favorite == true { Image(systemName: "star.fill").foregroundStyle(.orange) }
                                        Text(state(item)).foregroundStyle(item.active ? accent : .secondary)
                                        Spacer()
                                        Text(ui.notes[item.id]?.version ?? "").lineLimit(1)
                                        Text(String(item.id.prefix(8))).monospaced().foregroundStyle(.secondary)
                                    }.font(.caption)
                                }
                                .padding(9).frame(maxWidth: .infinity, alignment: .leading)
                                .background(accent.opacity(ui.focus == item.id ? 0.16 : 0.035), in: RoundedRectangle(cornerRadius: 8))
                                .contentShape(Rectangle())
                            }.buttonStyle(.plain)
                        }
                    }
                }
            }.frame(width: 225)
            Divider()
            if let item = all.first(where: { $0.id == ui.focus }) {
                detail(item)
            } else {
                ContentUnavailableView(tr("选择一个 Mod", "Select a mod"), systemImage: "shippingbox",
                    description: Text(tr("先在文件库添加可用 ZIP，或从左侧选择一个已管理的 Mod。",
                                         "Add a compatible ZIP to the library or choose a managed mod on the left.")))
            }
        }
    }

    private func detail(_ item: ManagedMod) -> some View {
        let pkg = model.packages.first { $0.modID == item.id }
        let notes = Binding(get: { ui.notes[item.id] ?? ModNotes() }, set: { ui.notes[item.id] = $0 })
        let related = model.records.filter { $0.affectedIDs?.contains(item.id) == true }
        return VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(verbatim: item.name).font(.headline).lineLimit(2).truncationMode(.middle).textSelection(.enabled)
                Spacer()
                Toggle(isOn: notes.favorite) {
                    Label(tr("收藏", "Favorite"), systemImage: notes.favorite.wrappedValue ? "star.fill" : "star")
                }.toggleStyle(.button).labelStyle(.iconOnly)
            }
            HStack {
                Button(operationTitle(item.active ? "disable" : "enable") + "…") {
                    Task { await ui.plan(model, item.active ? "disable" : "enable", ids: [item.id]) }
                }.buttonStyle(.borderedProminent).tint(prominentAccent).disabled(!model.canModifyGame)
                if item.installed > 0 {
                    Button(tr("卸载…", "Uninstall…")) { Task { await ui.plan(model, "uninstall", ids: [item.id]) } }
                        .disabled(!model.canModifyGame)
                }
                Spacer()
                Button(tr("操作记录", "History")) { history(item.name) }
            }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    Text("\(state(item))  ·  \(size(item.size))  ·  \(fileCount(item.fileCount))").fontWeight(.medium)
                    if let pkg {
                        Text(display(pkg.path)).font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                        let copies = model.packages.filter { $0.modID == item.id }
                        if copies.count > 1 {
                            DisclosureGroup(tr("找到 \(copies.count) 份相同 ZIP", "\(copies.count) identical ZIPs")) {
                                ForEach(copies) { copy in Text(display(copy.path)).textSelection(.enabled).font(.caption) }
                            }
                        }
                    } else {
                        Text(tr("来源 ZIP 未找到。已管理文件可从事务备份恢复。", "Source ZIP missing. Tracked files can be restored from transaction backups."))
                            .foregroundStyle(.secondary)
                    }
                    if let warning = pkg?.portWarning ?? item.portWarning {
                        Text(warning).foregroundStyle(.orange)
                    }
                    if item.installed > 0 {
                        Text(tr("首次安装 \(date(item.installed)) · 上次变更 \(date(item.updated))",
                                "Installed \(date(item.installed)) · Changed \(date(item.updated))")).font(.caption)
                    }
                    Text(tr("依赖  ", "Dependencies  ") + (item.needs.isEmpty ? tr("未识别到", "None detected") : item.needs.joined(separator: ", ")))
                    Text(tr("符合当前模式的文件布局。游戏内兼容性和依赖版本未知。",
                            "Layout matches this edition. In-game compatibility and required versions are unknown."))
                        .font(.caption).foregroundStyle(.secondary)
                    HStack {
                        TextField(tr("版本（未知）", "Version (unknown)"), text: notes.version)
                        TextField(tr("作者（未知）", "Author (unknown)"), text: notes.author)
                    }
                    TextField(tr("标签，以逗号分隔", "Tags, separated by commas"), text: notes.tags)
                    TextField(tr("本地备注", "Private notes"), text: notes.note, axis: .vertical).lineLimit(1...3)
                    Text(tr("元数据可手动填写，修改自动保存在本机。", "Edit metadata here. Changes are saved locally."))
                        .font(.caption).foregroundStyle(.secondary)
                    Divider()
                    Text(tr("文件与归属", "Files and ownership")).font(.headline)
                    LazyVStack(alignment: .leading, spacing: 7) {
                        ForEach(ui.details) { file in
                            VStack(alignment: .leading, spacing: 2) {
                                Text(verbatim: file.path).font(.caption.monospaced()).textSelection(.enabled)
                                Text(([file.label] + (file.replaces ? [tr("覆盖原件", "Original backed up")] : []) + file.owners).joined(separator: " · "))
                                    .font(.caption).foregroundStyle(file.status == "changed" || file.status == "shadowed" ? Color.orange : .secondary)
                                if let actual = file.actual, actual != file.hash {
                                    Text("SHA-256  \(file.hash.prefix(12)) → \(actual.prefix(12))").font(.caption.monospaced())
                                }
                            }
                        }
                    }
                    ForEach(related) { record in
                        Button("\(record.date) · \(record.title) · \(record.label)") { history(record.id) }.buttonStyle(.link)
                    }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }


    private var profiles: some View {
        let all = catalog
        let editionProfiles = ui.profiles.filter { $0.edition == edition }
        let available = Set(all.map(\.id))
        let missing = ui.draft.filter { !available.contains($0.id) }
        let selected = Set(ui.draft.map(\.id))
        return HStack(alignment: .top, spacing: 14) {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text(tr("已保存", "Saved profiles")).font(.headline)
                    Spacer()
                    Button(tr("新建", "New")) { ui.select(nil, fallback: model.managed) }
                }
                ScrollView {
                    LazyVStack(spacing: 6) {
                        ForEach(editionProfiles) { profile in
                            Button { ui.select(profile) } label: {
                                HStack {
                                    Text(verbatim: profile.name).lineLimit(2)
                                    Spacer()
                                    Text("\(profile.items.count)").monospacedDigit()
                                }
                                .padding(9).background(accent.opacity(ui.chosen == profile.id ? 0.18 : 0.04), in: RoundedRectangle(cornerRadius: 7))
                            }.buttonStyle(.plain)
                        }
                    }
                }
                Button(tr("导入 JSON…", "Import JSON…")) { ui.importProfile(edition) }
                Button(tr("导出清单…", "Export manifest…")) { ui.exportProfile(edition) }
                    .disabled(ui.draftName.isEmpty)
                Text(tr("仅分享模式、方案名、包名、版本和 SHA-256。导入不会自动写入游戏。",
                        "Shares edition, profile name, filenames, versions and hashes. Importing leaves game files untouched."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }.frame(width: 204)
            Divider()
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    TextField(tr("方案名称", "Profile name"), text: $ui.draftName)
                    Button(tr("保存", "Save")) { ui.save(edition) }
                    Button(tr("复制", "Duplicate")) { ui.save(edition, copy: true) }.disabled(ui.chosen == nil)
                    Button(tr("删除", "Delete"), role: .destructive) { ui.confirmDelete = true }.disabled(ui.chosen == nil)
                }
                HStack {
                    Text(tr("已选 \(ui.draft.count) 项", "\(ui.draft.count) selected")).fontWeight(.semibold)
                    Spacer()
                    Button(tr("使用当前组合", "Use enabled")) { ui.draft = model.managed.filter(\.active).map(ui.entry) }
                    Button(tr("全部停用", "Disable all")) { ui.draft = [] }
                }
                Divider()
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        ForEach(missing) { entry in
                            HStack {
                                Label(entry.name + " · " + String(entry.id.prefix(10)), systemImage: "exclamationmark.triangle")
                                    .foregroundStyle(.orange)
                                Spacer()
                                Button(tr("移出方案", "Exclude")) { ui.draft.removeAll { $0.id == entry.id } }
                            }
                        }
                        ForEach(all) { item in
                            Toggle(isOn: Binding(get: { selected.contains(item.id) }, set: { value in
                                ui.draft.removeAll { $0.id == item.id }
                                if value { ui.draft.append(ui.entry(item)) }
                            })) {
                                HStack {
                                    Text(verbatim: item.name).lineLimit(2)
                                    Spacer()
                                    Text(ui.draft.first(where: { $0.id == item.id })?.version ?? ui.notes[item.id]?.version ?? "")
                                    Text(String(item.id.prefix(10))).monospaced().foregroundStyle(.secondary)
                                }
                            }
                        }
                    }
                }
                if !missing.isEmpty {
                    Text(tr("请先添加缺失的同版 ZIP，或从方案移除。", "Add the exact missing ZIPs or exclude them from the profile."))
                        .foregroundStyle(.orange).font(.caption)
                }
                HStack {
                    Text(tr("未勾选的已管理 Mod 将停用。", "Unchecked managed mods will be disabled."))
                        .foregroundStyle(.secondary).font(.caption)
                    Spacer()
                    Button(tr("预览切换…", "Preview switch…")) {
                        Task { await ui.plan(model, "switch", ids: ui.draft.map(\.id)) }
                    }.buttonStyle(.borderedProminent).tint(prominentAccent)
                        .disabled(!missing.isEmpty || !model.canModifyGame)
                }
            }
        }
    }

    private func issueRow(_ issue: LibraryIssue) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            Label(issue.label, systemImage: issue.reason == "shared" ? "link" : "exclamationmark.triangle")
                .foregroundStyle(issue.reason == "shared" ? accent : Color.orange)
            Text(verbatim: issue.path).textSelection(.enabled).font(.caption.monospaced())
            ForEach(Array(issue.packages.enumerated()), id: \.offset) { index, name in
                HStack {
                    if issue.owners.indices.contains(index) {
                        Button(name + " · " + issue.owners[index].prefix(10)) {
                            ui.search = ""
                            ui.onlyFavorites = false
                            navigate("mods", issue.owners[index])
                        }.buttonStyle(.link)
                    } else { Text(name) }
                    Spacer()
                    Button(tr("查看记录", "History")) { history(name) }
                }
            }
            Divider()
        }
    }

    private var conflicts: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(tr("对比活动 Mod 与库中所有候选包。不同目录的同名脚本仅提示潜在风险，缺少版本声明时无法断定依赖兼容。",
                    "Compares enabled mods and library candidates. Same-name scripts are a warning. Missing version declarations limit dependency checks."))
                .foregroundStyle(.secondary)
            if ui.issues.isEmpty && model.busy == nil && !ui.problem {
                ContentUnavailableView(tr("未发现已知冲突", "No known conflicts detected"), systemImage: "checkmark.circle")
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 12) {
                        ForEach(Array(ui.issues.enumerated()), id: \.offset) { _, issue in issueRow(issue) }
                    }
                }
            }
        }
    }

    private var backups: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                TextField(tr("恢复点名称", "Restore point name"), text: $ui.pointLabel)
                Button(tr("创建恢复点", "Create restore point")) {
                    Task { await ui.apply(model, savePoint: true) }
                }.disabled(!model.canModifyGame || ui.pointLabel.isEmpty)
            }
            Text(tr("记录已管理 Mod 的组合和文件，引用现有事务备份。回退原事务后对应恢复点可能失效。不包含存档、外部 Mod 或游戏本体。",
                    "Restore points reference managed mods and transaction backups. Rolling back the original transaction can invalidate a point. Saves, external mods and game data are excluded."))
                .font(.caption).foregroundStyle(.secondary)
            Divider()
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 14) {
                    ForEach(ui.points) { point in
                        VStack(alignment: .leading, spacing: 5) {
                            HStack {
                                Text(point.name.isEmpty ? tr("自动恢复点", "Automatic restore point") : point.name).fontWeight(.semibold)
                                Text(date(point.time)).foregroundStyle(.secondary)
                                Spacer()
                                Button(point.available ? tr("预览恢复…", "Preview restore…") : tr("原记录已回退", "Source rolled back")) {
                                    Task { await ui.plan(model, "restore", point: point.id) }
                                }.disabled(!point.available || !model.canModifyGame)
                            }
                            if !point.names.isEmpty { Text(point.names.joined(separator: listSeparator())).lineLimit(2) }
                            DisclosureGroup(fileCount(point.files.count)) {
                                LazyVStack(alignment: .leading) {
                                    ForEach(point.files, id: \.self) { path in Text(verbatim: path).font(.caption.monospaced()) }
                                }
                            }
                        }
                        Divider()
                    }
                }
            }
            HStack {
                Text(tr("可清理的回退备份  \(size(ui.reclaim))", "Reclaimable rollback backups  \(size(ui.reclaim))"))
                Spacer()
                Button(tr("预览清理…", "Preview cleanup…")) { Task { await ui.plan(model, "cleanup") } }
                    .disabled(ui.reclaim == 0 || !model.canModifyGame)
            }
        }
    }

    private func preview(_ reply: Reply) -> some View {
        let rows = reply.delta ?? []
        let issues = reply.issues ?? []
        let affected = reply.affected ?? []
        let action = ui.pending?.action ?? ""
        let hasWork = !rows.isEmpty || !affected.isEmpty
        let keys = Set(ui.pending?.ids ?? [])
        let warnings = Set(reply.warnings ?? []).union(
            model.packages.filter { keys.contains($0.modID ?? "") }.compactMap(\.portWarning))
        return VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(operationTitle(action)).font(.headline)
                Spacer()
                Text(tr("\(rows.count) 项文件变更 · \(issues.count) 项阻塞", "\(rows.count) file changes · \(issues.count) blockers"))
            }
            Text(reply.message).foregroundStyle(.secondary)
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 8) {
                    if !affected.isEmpty { Text(affected.joined(separator: listSeparator())).fontWeight(.medium) }
                    ForEach(warnings.sorted(), id: \.self) { text in Text(text).foregroundStyle(.orange) }
                    ForEach(Array(issues.enumerated()), id: \.offset) { _, issue in issueRow(issue) }
                    if !hasWork && issues.isEmpty {
                        Text(tr("与当前状态一致。", "Already matches the current state."))
                    }
                    ForEach(rows) { row in
                        HStack(alignment: .top) {
                            Text(row.label).frame(width: 65, alignment: .leading).foregroundStyle(row.new == "removed" ? Color.orange : accent)
                            Text(verbatim: display(row.path)).textSelection(.enabled).font(.caption.monospaced())
                            Spacer()
                            Text(verbatim: row.source).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                        }
                    }
                }
            }
            Divider()
            HStack {
                Button(tr("返回", "Back")) { ui.pending = nil; ui.review = nil }
                Text(action == "cleanup" ? tr("清理后无法撤销。", "Cleanup cannot be undone.")
                     : tr("请关闭游戏。变更前将自动保留恢复点。", "Quit the game. A restore point will be kept before changes."))
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button(tr("确认", "Confirm") + " · " + operationTitle(action)) { Task { await ui.apply(model) } }
                    .buttonStyle(.borderedProminent)
                    .tint(action == "cleanup" || action == "uninstall" ? .red : prominentAccent)
                    .disabled(!issues.isEmpty || !hasWork || !model.canModifyGame)
            }
        }
    }
}


@main
struct NightCityApp: App {
    @StateObject private var model = Model()

    var body: some Scene {
        Window(appName, id: "installer") {
            InstallerView(model: model)
        }
        .defaultSize(width: 1120, height: 800)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button(tr("关于 \(appName)", "About \(appName)")) {
                    showAboutPanel()
                }
            }

            CommandGroup(replacing: .appSettings) {
                Button(tr("设置…", "Settings…")) {
                    model.section = .settings
                }
                .keyboardShortcut(",", modifiers: .command)
            }

            CommandGroup(after: .newItem) {
                Button(tr("添加 Mod ZIP…", "Add Mod ZIPs…")) {
                    model.selectZIPs()
                }
                .keyboardShortcut("o", modifiers: .command)
                .disabled(model.busy != nil)

                Button(tr("重新扫描来源", "Rescan Mod Source")) {
                    model.section = .library
                    Task { await model.scan() }
                }
                .keyboardShortcut("r", modifiers: .command)
                .disabled(model.busy != nil)
            }

            CommandGroup(after: .textEditing) {
                Divider()
                Button(tr("筛选文件库…", "Filter Mod Library…")) {
                    model.focusLibrarySearch()
                }
                .keyboardShortcut("f", modifiers: .command)
            }

            CommandGroup(after: .toolbar) {
                Divider()
                ForEach(Array(SidebarSection.allCases.enumerated()), id: \.element) { index, item in
                    Button(item.title) {
                        model.section = item
                    }
                    .keyboardShortcut(KeyEquivalent(Character("\(index + 1)")), modifiers: .command)
                }
                Divider()
                Menu(tr("外观", "Appearance")) {
                    Picker(tr("外观", "Appearance"), selection: $model.appearance) {
                        ForEach(AppAppearance.allCases) { mode in
                            Text(mode.title).tag(mode)
                        }
                    }
                }
            }

            CommandMenu(tr("操作", "Actions")) {
                Button(tr("检查游戏", "Check Game")) {
                    Task { await model.checkGame() }
                }
                .keyboardShortcut("g", modifiers: [.command, .shift])
                .disabled(model.busy != nil)

                Button(tr("预览安装", "Preview Install")) {
                    Task { await model.prepare() }
                }
                .keyboardShortcut("p", modifiers: [.command, .shift])
                .disabled(!model.canPrepare)

                Button(tr("安装已预览变更…", "Install Previewed Changes…")) {
                    model.confirmInstall = true
                }
                .keyboardShortcut("i", modifiers: [.command, .shift])
                .disabled(!model.canInstall)

                Divider()

                Button(tr("取消当前操作", "Cancel Current Operation")) {
                    model.cancelCurrent()
                }
                .keyboardShortcut(".", modifiers: .command)
                .disabled(model.busy == nil || !model.cancelEnabled)
            }

            CommandGroup(replacing: .help) {
                Button(tr("使用说明与快捷键", "Quick Start & Shortcuts")) {
                    model.section = .help
                }
                .keyboardShortcut("?", modifiers: .command)
                Divider()
                if let readmeURL = URL(string: repoBaseURL + "#readme") {
                    Link(tr("在线文档 (README)", "Online Documentation (README)"), destination: readmeURL)
                }
                if let issuesURL = URL(string: repoBaseURL + "/issues/new/choose") {
                    Link(tr("前往 GitHub 反馈问题", "Report an Issue on GitHub"), destination: issuesURL)
                }
                Divider()
                Button(tr("打开应用内 Licenses 目录", "Show Bundled Licenses")) {
                    openBundledLicenses()
                }
            }
        }
    }
}
