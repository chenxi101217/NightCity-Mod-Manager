"""Build 47 UI / native-experience guardrails (static + compiler verification).

These tests verify the delivered SwiftUI structure and wiring without launching the
app or touching the real game/saves. They read app/NightCity.swift and, for the
compiler check, invoke `xcrun swiftc -typecheck` on a build-free pass.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SWIFT_PATH = ROOT / "app/NightCity.swift"
SECTIONS = ("overview", "library", "portAI", "status", "history", "storage", "help", "settings")


def swift_source():
    return SWIFT_PATH.read_text(encoding="utf-8")


def block_after(source, marker, occurrence=0):
    """Return the first `{...}` block following `marker`, skipping literals/comments."""
    marker = marker.rstrip()
    if marker.endswith("{"):
        marker = marker[:-1].rstrip()
    index = -1
    for _ in range(occurrence + 1):
        index = source.index(marker, index + 1)
    start = source.index("{", index + len(marker))
    return block_at(source, start)


def block_at(source, start):
    """Return the balanced `{...}` block beginning at `start`."""
    depth = 0
    i = start
    in_string = False
    in_line_comment = False
    in_block_comment = False
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_string:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_string = False
        elif ch == "/" and nxt == "/":
            in_line_comment = True
            i += 1
        elif ch == "/" and nxt == "*":
            in_block_comment = True
            i += 1
        elif ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
        i += 1
    raise AssertionError(f"unbalanced block at offset {start}")


def function_block(source, marker):
    """Return the body following `marker`, skipping default-argument closures.

    For functions whose signature contains `= { _ in }`, the first `{` is a default
    closure, so anchor on the first `{` after the return type's `async ->`/`->` clause.
    """
    index = source.index(marker)
    signature_end = source.index(")", source.index("(", index))
    # Walk the parameter list to its matching close paren, then find the body brace.
    depth = 0
    i = source.index("(", index)
    while i < len(source):
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
            if depth == 0:
                signature_end = i
                break
        i += 1
    start = source.index("{", signature_end)
    return block_at(source, start)


def assert_regex(test, pattern, text, msg=None, flags=re.S):
    test.assertRegex(text, re.compile(pattern, flags), msg or f"missing pattern: {pattern}")


class SwiftTypecheckTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("xcrun"), "xcrun is unavailable on this platform")
    def test_app_typechecks(self):
        result = subprocess.run(
            ["xcrun", "swiftc", "-target", "arm64-apple-macos26.0",
             "-parse-as-library", "-typecheck", str(SWIFT_PATH)],
            capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])


class SidebarNavigationTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()

    def test_sidebar_section_has_eight_cases(self):
        block = block_after(self.source, "enum SidebarSection")
        self.assertIn("CaseIterable", self.source[self.source.index("enum SidebarSection"):self.source.index("enum SidebarSection") + 120])
        cases = re.findall(r"\bcase\s+(\w+)\s*$", block, re.M)
        self.assertEqual(cases, list(SECTIONS))
        self.assertIn("var id: Self { self }", block)
        titles = block_after(block, "var title: String")
        icons = block_after(block, "var icon: String")
        for section in SECTIONS:
            assert_regex(self, rf"case \.{section}:", titles, f"missing title for {section}")
            assert_regex(self, rf"case \.{section}:", icons, f"missing icon for {section}")
        # Every section has a bilingual title and a non-empty SF Symbol.
        self.assertEqual(len(re.findall(r'case \.\w+:\s*tr\(', titles)), 8)
        self.assertEqual(len(re.findall(r'case \.\w+:\s*"\w[\w.]*"', icons)), 8)

    def test_navigation_split_view_covers_all_sections(self):
        self.assertIn("NavigationSplitView {", self.source)
        nav_start = self.source.index("NavigationSplitView")
        window = self.source[nav_start:self.source.index(".task { await model.start() }", nav_start)]
        assert_regex(self, r"List\(\s*SidebarSection\.allCases\s*,\s*selection:\s*sidebarSelection\s*\)", window)
        self.assertIn("detailSectionView", window)
        self.assertIn(".tag(item)", window)
        self.assertIn(".listStyle(.sidebar)", window)
        assert_regex(self, r"navigationSplitViewColumnWidth\(min:\s*185", window)
        assert_regex(self, r"\.frame\(minWidth:\s*860,\s*minHeight:\s*600\)", window)

        detail = block_after(self.source, "private var detailSectionView: some View")
        assert_regex(self, r"switch model\.section", detail)
        mapping = dict(re.findall(r"case \.(\w+):\s*(\w+)", detail))
        self.assertEqual(set(mapping), set(SECTIONS))
        for section, page in mapping.items():
            self.assertNotEqual(section, page)
            assert_regex(self, rf"private var {page}: some View", self.source, f"page {page} for {section} missing")
        sidebar_binding = block_after(self.source, "private var sidebarSelection: Binding<SidebarSection?>")
        self.assertIn("get: { model.section }", sidebar_binding)
        assert_regex(self, r"set:\s*\{ if let target = \$0 \{ model\.section = target \} \}", sidebar_binding)

    def test_every_section_page_exists_and_is_reachable(self):
        for page in ("overviewPage", "libraryPage", "portAIPage", "statusPage",
                     "historyPage", "storagePage", "helpPage", "settingsPage"):
            assert_regex(self, rf"private var {page}: some View", self.source)
        # Old main-tab destinations remain selectable through navigation cross-links and commands.
        self.assertIn("model.section = .status", self.source)
        self.assertIn("model.section = .history", self.source)
        self.assertIn("model.section = .storage", self.source)
        self.assertIn("model.section = .help", self.source)
        self.assertIn("model.section = .settings", self.source)
        self.assertIn("model.section = .library", self.source)


class AppearanceTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()

    def test_appearance_enum_supports_system_dark_light(self):
        header = self.source[self.source.index("enum AppAppearance"):self.source.index("enum AppAppearance") + 100]
        self.assertIn("String, CaseIterable, Identifiable", header)
        block = block_after(self.source, "enum AppAppearance")
        cases = re.findall(r"^\s*case\s+(.+)$", block, re.M)
        self.assertEqual([c.strip() for c in cases[:1]], ["system, dark, light"])
        scheme = block_after(block, "var colorScheme: ColorScheme?")
        self.assertIn("case .system: nil", scheme)
        self.assertIn("case .dark: .dark", scheme)
        self.assertIn("case .light: .light", scheme)
        nsa = block_after(block, "var nsAppearance: NSAppearance?")
        self.assertIn("case .system: nil", nsa)
        self.assertIn("NSAppearance(named: .darkAqua)", nsa)
        self.assertIn("NSAppearance(named: .aqua)", nsa)
        apply = block_after(block, "func apply()")
        self.assertIn("NSApplication.shared.appearance = nsAppearance", apply)

    def test_appearance_is_applied_and_persisted(self):
        model = block_after(self.source, "@Published var appearance: AppAppearance")
        assert_regex(self, r'UserDefaults\.standard\.set\(appearance\.rawValue,\s*forKey:\s*"app-appearance"\)', model)
        self.assertIn("appearance.apply()", model)
        assert_regex(self, r'AppAppearance\(rawValue:.*?\)\s*\?\?\s*\.system', self.source)
        root = self.source[self.source.index("NavigationSplitView"):]
        root = root[:root.index(".task { await model.start() }") + 34]
        assert_regex(self, r"\.preferredColorScheme\(model\.appearance\.colorScheme\)", root)
        assert_regex(self, r"\.onAppear\s*\{\s*model\.appearance\.apply\(\)\s*\}", root)

    def test_no_hardcoded_color_scheme_override(self):
        for literal in (".preferredColorScheme(.dark)", ".preferredColorScheme(.light)",
                        ".preferredColorScheme(.system)"):
            self.assertNotIn(literal, self.source)
        self.assertEqual(self.source.count(".preferredColorScheme("), 1)

    def test_dynamic_adaptive_palette(self):
        helper = block_after(self.source, "private func adaptiveColor(light: NSColor, dark: NSColor) -> Color")
        self.assertIn("NSColor(name: nil)", helper)
        assert_regex(self, r"appearance\.bestMatch\(from:\s*\[\.darkAqua,\s*\.aqua\]\)\s*==\s*\.darkAqua\s*\?\s*dark\s*:\s*light", helper)
        self.assertGreaterEqual(len(re.findall(r"=\s*adaptiveColor\(", self.source)), 8)


class CommandsTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()
        self.commands = block_after(self.source, ".commands {")

    def test_app_scene_commands(self):
        assert_regex(self, r"Window\(appName,\s*id:\s*\"installer\"\)", self.source)
        assert_regex(self, r"\.defaultSize\(width:\s*1120,\s*height:\s*800\)", self.source)
        self.assertIn("CommandGroup(replacing: .appInfo)", self.commands)
        self.assertIn("CommandGroup(replacing: .appSettings)", self.commands)
        self.assertIn("CommandGroup(replacing: .help)", self.commands)
        self.assertIn("CommandMenu(", self.commands)

    def test_standard_about_panel(self):
        assert_regex(self, r"func showAboutPanel\(\)", self.source)
        about = block_after(self.source, "func showAboutPanel()")
        self.assertIn("orderFrontStandardAboutPanel(options: options)", about)
        self.assertIn(".applicationName: appName", about)
        self.assertIn(".applicationVersion: releaseVersionString", about)
        assert_regex(self, r"showAboutPanel\(\)", self.commands)
        assert_regex(self, r"func openBundledLicenses\(\)", self.source)

    def test_settings_and_help_menu_commands(self):
        settings_group = block_after(self.commands, "CommandGroup(replacing: .appSettings)")
        self.assertIn("model.section = .settings", settings_group)
        assert_regex(self, r'\.keyboardShortcut\(",\s*",\s*modifiers:\s*\.command\)', settings_group)
        help_group = block_after(self.commands, "CommandGroup(replacing: .help)")
        self.assertIn("model.section = .help", help_group)
        self.assertIn("repoBaseURL", help_group)
        self.assertIn("openBundledLicenses()", help_group)
        assert_regex(self, r'\.keyboardShortcut\("\?",\s*modifiers:\s*\.command\)', help_group)

    def test_sidebar_number_shortcuts_cover_1_through_8(self):
        toolbar = block_after(self.commands, "CommandGroup(after: .toolbar)")
        self.assertIn("Array(SidebarSection.allCases.enumerated())", toolbar)
        assert_regex(self, r'KeyEquivalent\(Character\("\\\(index \+ 1\)"\)\),\s*modifiers:\s*\.command', toolbar)
        self.assertIn("model.section = item", toolbar)
        appearance = block_after(toolbar, "Menu(tr(\"外观\"")
        self.assertIn("Picker(", appearance)
        self.assertIn("ForEach(AppAppearance.allCases)", appearance)
        self.assertIn("$model.appearance", appearance)

    def test_primary_shortcuts_present(self):
        def shortcut(key, modifiers=".command"):
            return rf'\.keyboardShortcut\("{re.escape(key)}",\s*modifiers:\s*(?:\[[^\]]*\]|{re.escape(modifiers)})\)'
        new_item = block_after(self.commands, "CommandGroup(after: .newItem)")
        assert_regex(self, shortcut("o"), new_item)
        assert_regex(self, shortcut("r"), new_item)
        text_edit = block_after(self.commands, "CommandGroup(after: .textEditing)")
        assert_regex(self, shortcut("f"), text_edit)
        self.assertIn("model.focusLibrarySearch()", text_edit)
        actions = block_after(self.commands, "CommandMenu(")
        self.assertIn("model.checkGame()", actions)
        self.assertIn("model.prepare()", actions)
        self.assertIn("model.confirmInstall = true", actions)
        self.assertIn("model.cancelCurrent()", actions)
        assert_regex(self, rf'\.keyboardShortcut\("g",\s*modifiers:\s*\[\.command,\s*\.shift\]\)', actions)
        assert_regex(self, rf'\.keyboardShortcut\("p",\s*modifiers:\s*\[\.command,\s*\.shift\]\)', actions)
        assert_regex(self, rf'\.keyboardShortcut\("i",\s*modifiers:\s*\[\.command,\s*\.shift\]\)', actions)
        assert_regex(self, r'\.keyboardShortcut\("\.",\s*modifiers:\s*\.command\)', actions)

    def test_help_page_lists_the_shortcuts(self):
        help_page = block_after(self.source, "private var helpPage: some View")
        for keys in ("⌘1 – ⌘8", "⌘,", "⌘O", "⌘R", "⌘F", "⇧⌘P", "⇧⌘I", "⌘."):
            self.assertIn(f'shortcutRow("{keys}"', help_page, f"help page misses shortcut {keys}")


class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()
        self.auth = block_after(self.source, "private func requestSystemNotificationAuthorization()")
        self.notify = block_after(self.source, "private func postBackgroundCompletionNotification(ok: Bool)")

    def test_authorization_request_is_bundle_guarded(self):
        assert_regex(self, r"guard Bundle\.main\.bundleIdentifier != nil else\s*\{\s*model\.notificationUnavailable\(forCompletion: false\)\s*return", self.auth)
        assert_regex(self, r"UNUserNotificationCenter\.current\(\)\.requestAuthorization\(options:\s*\[\.alert,\s*\.sound\]\)", self.auth)
        assert_regex(self, r"if granted != true && systemNotify\s*\{ model\.notificationUnavailable\(forCompletion: false\) \}", self.auth)

    def test_completion_notification_and_fallbacks(self):
        assert_regex(self, r"guard Bundle\.main\.bundleIdentifier != nil else\s*\{\s*notificationUnavailable\(forCompletion: true\)\s*return", self.notify)
        self.assertIn("await center.notificationSettings()", self.notify)
        assert_regex(self, r"settings\.authorizationStatus == \.authorized \|\| settings\.authorizationStatus == \.provisional", self.notify)
        self.assertIn("UNMutableNotificationContent()", self.notify)
        self.assertIn("content.title = appName", self.notify)
        self.assertIn("content.sound = .default", self.notify)
        self.assertIn('tr("后台操作已完成。"', self.notify)
        self.assertIn('"Background operation finished."', self.notify)
        self.assertIn('tr("后台操作未完成，请返回应用查看详情。"', self.notify)
        assert_regex(self, r"UNNotificationRequest\(identifier:\s*UUID\(\)\.uuidString,\s*content:\s*content,\s*trigger:\s*nil\)", self.notify)
        self.assertIn("center.add(request)", self.notify)
        self.assertNotIn("requestUserAttention", self.notify)
        self.assertEqual(self.notify.count("notificationUnavailable(forCompletion: true"), 3)
        fallback = block_after(self.source, "func notificationUnavailable(")
        self.assertIn('defaults.set(false, forKey: "notify-system")', fallback)
        assert_regex(self, r'if forCompletion && defaults\.bool\(forKey: "notify-in-dock"\) && !NSApp\.isActive\s*\{\s*NSApp\.requestUserAttention\(\.informationalRequest\)', fallback)

    def test_notification_toggle_and_perform_wiring(self):
        assert_regex(self, r'@AppStorage\("notify-system"\)\s+private var systemNotify\s*=\s*false', self.source)
        assert_regex(self, r'@AppStorage\("notify-in-dock"\)\s+private var dockAlert\s*=\s*false', self.source)
        settings = block_after(self.source, "private var settingsPage: some View")
        assert_regex(self, r'Toggle\(tr\("后台任务结束时发送系统通知",\s*"Send a macOS notification when background tasks finish"\),\s*isOn:\s*\$systemNotify\)', settings)
        toggle = block_after(settings, "isOn: $systemNotify")
        tail = settings[settings.index("isOn: $systemNotify"):]
        assert_regex(self, r"\.onChange\(of:\s*systemNotify\)", tail[:500])
        self.assertIn("requestSystemNotificationAuthorization()", tail[:500])
        assert_regex(self, r'Toggle\(tr\("后台任务结束时在程序坞提醒",\s*"Request Dock attention when background tasks finish"\),\s*isOn:\s*\$dockAlert\)', settings)

        perform = block_after(self.source, "func perform(_ request: Request, cancellable: Bool = true) async -> Reply")
        self.assertIn("!NSApp.isActive", perform)
        assert_regex(self, r'UserDefaults\.standard\.bool\(forKey:\s*"notify-system"\)', perform)
        self.assertIn("postBackgroundCompletionNotification(ok: reply.ok)", perform)
        assert_regex(self, r'UserDefaults\.standard\.bool\(forKey:\s*"notify-in-dock"\)', perform)
        self.assertIn("NSApp.requestUserAttention(.informationalRequest)", perform)
        for command in ("install", "setup-native", "rollback", "reset", "port", "ai-generate", "ai-build"):
            self.assertIn(f'"{command}"', perform)


class FooterProgressTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()
        self.perform = block_after(self.source, "func perform(_ request: Request, cancellable: Bool = true) async -> Reply")
        self.footer = block_after(self.source, "private var footer: some View")

    def test_operation_timing_and_progress_state(self):
        assert_regex(self, r"@Published var operationStartedAt: Date\?\s*=\s*nil", self.source)
        self.assertIn("operationStartedAt = Date()", self.perform)
        self.assertIn("operationStartedAt = nil", self.perform)
        self.assertIn("progress = nil", self.perform)
        self.assertIn("self.progress = event", self.perform)
        self.assertIn("self.operationID == id", self.perform)
        assert_regex(self, r'if event\.phase == "commit" \|\| event\.phase == "restore" \{ self\.cancelEnabled = false \}', self.perform)
        assert_regex(self, r"cancelEnabled = false", self.perform)

    def test_footer_renders_real_progress_elapsed_and_cancel(self):
        self.assertIn("if let busy = model.busy", self.footer)
        assert_regex(self, r"if let progress = model\.progress", self.footer)
        assert_regex(self, r"progress\.label", self.footer)
        self.assertIn("progress.completed", self.footer)
        self.assertIn("progress.total", self.footer)
        assert_regex(self, r"ProgressView\(value: Double\(progress\.completed\),\s*total: Double\(progress\.total\)\)", self.footer)
        assert_regex(self, r"ProgressView\(\)\s*\n\s*\.controlSize\(\.small\)", self.footer)
        elapsed = self.footer.index("elapsedTimeBadge")
        self.assertLess(elapsed, self.footer.index("if model.cancelEnabled"))
        cancel = block_after(self.footer, "if model.cancelEnabled")
        self.assertIn("model.cancelCurrent()", cancel)
        self.assertIn('systemImage: "stop.circle"', cancel)
        assert_regex(self, r'accessibilityLabel\(tr\("取消当前操作",\s*"Cancel current operation"\)\)', cancel)

    def test_elapsed_time_badge_ticks_every_second(self):
        badge = block_after(self.source, "private var elapsedTimeBadge: some View")
        self.assertIn("if let started = model.operationStartedAt", badge)
        assert_regex(self, r"TimelineView\(\.periodic\(from:\s*started,\s*by:\s*1\.0\)\)", badge)
        assert_regex(self, r"Int\(context\.date\.timeIntervalSince\(started\)\)", badge)
        assert_regex(self, r'tr\("已用时 \\\(seconds\)s",\s*"Elapsed \\\(seconds\)s"\)', badge)
        self.assertIn(".monospacedDigit()", badge)

    def test_cancel_current_stops_running_backend(self):
        cancel = block_after(self.source, "func cancelCurrent()")
        self.assertIn("guard busy != nil && cancelEnabled else { return }", cancel)
        self.assertIn("cancelEnabled = false", cancel)
        self.assertIn("cancellation.cancel()", cancel)
        backend = function_block(self.source, "static func call(")
        assert_regex(self, r"if cancellation\?\.cancelled == true && process\.terminationReason == \.uncaughtSignal", backend)
        assert_regex(self, r'return Reply\(ok: false, message: tr\("已取消操作",\s*"Operation cancelled"\), cancelled: true\)', backend)


class BackendErrorLayeringTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()
        self.call = function_block(self.source, "static func call(")
        self.failure = block_after(self.source, "guard process.terminationStatus == 0 else")
        self.panel = block_after(self.source, "private var errorPanel: some View")

    def test_nonzero_exit_decodes_json_before_friendly_fallback(self):
        decode_index = self.failure.index("if var decoded = try? JSONDecoder().decode(Reply.self, from: data)")
        friendly_index = self.failure.index('message: tr("操作未能完成。请点击「详情」展开技术详情查看日志。",')
        self.assertLess(decode_index, friendly_index)
        decoded = self.failure[decode_index:friendly_index]
        assert_regex(self, r"if !errorText\.isEmpty\s*\{\s*decoded\.details = \(decoded\.details \?\? \[\]\) \+ \[String\(errorText\.suffix\(1600\)\)\]\s*\}", decoded)
        assert_regex(self, r"return decoded", decoded)

    def test_fallback_keeps_friendly_message_and_technical_details(self):
        friendly_index = self.failure.index('message: tr("操作未能完成。请点击「详情」展开技术详情查看日志。",')
        fallback = self.failure[friendly_index:]
        self.assertNotRegex(fallback, r'message:\s*[^,\n]*\\\((?:raw|errorText|data)')
        self.assertIn('"The operation failed. Click Details to inspect the technical log."', fallback)
        self.assertIn("let raw = (errorText.isEmpty ? String(decoding: data, as: UTF8.self) : errorText)", self.failure[:friendly_index])
        assert_regex(self, r'let exitLine = tr\("子进程退出状态：\\\(process\.terminationStatus\)",\s*"Subprocess exit status: \\\(process\.terminationStatus\)"\)', self.failure)
        assert_regex(self, r"let details = raw\.isEmpty \? \[exitLine\] : \[exitLine, String\(raw\.suffix\(1600\)\)\]", self.failure)
        assert_regex(self, r"details:\s*details", fallback)
        # Spawn / decode failures also stay friendly with technical details attached.
        catch = self.call[self.call.rindex("} catch {"):]
        assert_regex(self, r'tr\("无法运行后台操作。请点击「详情」查看技术原因。",\s*"Could not run the operation\. Click Details for technical information\."\)', catch)
        assert_regex(self, r"details:\s*\[error\.localizedDescription\]", catch)

    def test_success_path_and_budget_guard(self):
        tail = self.call[self.call.rindex("return try JSONDecoder().decode(Reply.self, from: data)"):]
        self.assertTrue(tail.startswith("return try JSONDecoder().decode(Reply.self, from: data)"))
        self.assertIn("guard process.terminationStatus == 0 else", self.call)
        self.assertIn("if !errorText.isEmpty", self.failure)

    def test_technical_details_collapsed_by_default(self):
        assert_regex(self, r"@Published var showTechnicalDetails = false", self.source)
        show_error = block_after(self.source, "@Published var showError = false")
        assert_regex(self, r"if showError \{ showTechnicalDetails = false \}", show_error)
        assert_regex(self, r'DisclosureGroup\(tr\("技术详情",\s*"Technical details"\),\s*isExpanded:\s*\$model\.showTechnicalDetails\)', self.panel)
        assert_regex(self, r"Text\(verbatim: display\(details\.joined\(separator:\s*\"\\n\"\)\)\)", self.panel)
        assert_regex(self, r'Button\(tr\("复制并隐藏常用路径",\s*"Copy with common paths hidden"\)\)\s*\{\s*copyToPasteboard\(redact\(combined\)\)\s*\}', self.panel)
        assert_regex(self, r"\.sheet\(isPresented:\s*\$model\.showError\)\s*\{\s*errorPanel\s*\}", self.source)
        # Footer surfaces Details only for failures/warnings; the panel defaults collapsed.
        footer = block_after(self.source, "private var footer: some View")
        assert_regex(self, r'if !feedback\.ok \|\| hasWarnings\s*\{\s*Button\(tr\("详情",\s*"Details"\)\)\s*\{\s*model\.showError = true\s*\}\s*\}', footer)


class FeatureEntryPointsTest(unittest.TestCase):
    def setUp(self):
        self.source = swift_source()

    def test_model_actions_exist(self):
        for signature in (
            r"func selectZIPs\(\)", r"func scan\(switchToPreview: Bool = true, keepFeedback: Bool = false\) async",
            r"func prepare\(\) async", r"func install\(replace: Bool\) async", r"func rollback\(_ record: Record\) async",
            r"func checkGame\(preserveUI: Bool = false\) async", r"func refreshStatus\(\) async",
            r"func refreshStorage\(clear: Bool = false\) async", r"func localOperation\(_ command: String\) async",
            r"func analyzePort\(\) async", r"func classifyPort\(\) async", r"func packagePort\(exportPartial: Bool = false\) async",
            r"func importPort\(_ path: String\) async", r"func exportPort\(\) async",
            r"func runGenerate\(\) async", r"func runAI\(build: Bool\) async", r"func requestAI\(_ action: String\)",
            r"func cancelCurrent\(\)", r"func play\(\) async", r"func resetAll\(\) async",
        ):
            assert_regex(self, signature, self.source)

    def test_pages_surface_existing_capabilities(self):
        library = block_after(self.source, "private var libraryPage: some View")
        self.assertIn("model.scan()", library)
        self.assertIn("model.selectZIPs()", library)
        self.assertIn("$model.filter", library)
        self.assertIn("libraryActions", library)

        port = block_after(self.source, "private var portAIPage: some View")
        self.assertIn("portDetails", port)
        port_details = block_after(self.source, "private var portDetails: some View")
        for token in ("portTaskChooser", "portTaskBody", "portMoreTools"):
            self.assertIn(token, port_details, f"port page lost {token}")
        chooser = block_after(self.source, "private var portTaskChooser: some View")
        self.assertIn("MacPortTask.allCases", chooser)
        self.assertIn("portTaskCard(task)", chooser)
        body = block_after(self.source, "private var portTaskBody: some View")
        for token in ("case .convertMod", "portModTask", "case .convertDLL", "portDLLTask",
                      "case .sourceAI", "aiDetails", "case .inspect", "portInspectTask"):
            self.assertIn(token, body, f"port task switch lost {token}")
        mod_task = block_after(self.source, "private var portModTask: some View")
        for token in ("conversionActions", "model.packagePort()", "model.selectPortZIP()"):
            self.assertIn(token, mod_task, f"Mod ZIP task lost {token}")
        inspect_task = block_after(self.source, "private var portInspectTask: some View")
        for token in ("model.selectPortZIP()", "model.classifyPort()", "model.analyzePort()",
                      "registerMatchingMacZIPButton", "dllDetails"):
            self.assertIn(token, inspect_task, f"Inspect task lost {token}")
        more_tools = block_after(self.source, "private var portMoreTools: some View")
        for token in ("portProjectControls", "portOutputControls",
                      "packagePort(exportPartial: true)", "model.customKit"):
            self.assertIn(token, more_tools, f"More tools lost {token}")
        project_controls = block_after(self.source, "private var portProjectControls: some View")
        self.assertIn("model.importPort(path)", project_controls)
        self.assertIn("model.exportPort()", project_controls)
        ai_details = block_after(self.source, "private var aiDetails: some View")
        self.assertIn('model.requestAI("draft")', ai_details)
        self.assertIn('model.requestAI("generate")', ai_details)
        self.assertIn("model.runAI(build: true)", ai_details)
        self.assertIn("Model.localProvider", ai_details)
        conversion = block_after(self.source, "private var conversionActions: some View")
        self.assertIn("model.exportMod(full: true)", conversion)
        local_model = block_after(self.source, "private var localModelControls: some View")
        self.assertIn('model.localOperation("local-preview")', local_model)
        self.assertIn('model.localOperation("local-model-status")', local_model)

        status = block_after(self.source, "private var statusPage: some View")
        self.assertIn("model.checkGame()", status)
        self.assertIn("model.refreshStatus()", status)
        self.assertIn("doctorDetails", status)
        self.assertIn("statusDetails", status)

        history = block_after(self.source, "private var historyPage: some View")
        self.assertIn("historyDetails", history)
        history_details = block_after(self.source, "private var historyDetails: some View")
        self.assertIn("$model.historySearch", history_details)
        self.assertIn("$model.historyFilter", history_details)
        # Row action stages the record; the confirmation alert performs the rollback.
        self.assertIn("model.pendingRollback = record", history_details)
        self.assertIn("model.rollback(record)", self.source)
        self.assertIn("model.confirmReset = true", history_details)

        storage = block_after(self.source, "private var storagePage: some View")
        self.assertIn("model.refreshStorage()", storage)
        self.assertIn("model.confirmClear = true", storage)
        self.assertIn("model.confirmClear = true", self.source)
        assert_regex(self, r'model\.refreshStorage\(clear:\s*true\)', self.source)

        overview = block_after(self.source, "private var overviewPage: some View")
        for token in ("model.selectZIPs()", "model.scan(switchToPreview: false)", "model.showRecovery()",
                      "model.refreshStorage()", "quickActionButtons",
                      "model.section = .status", "model.section = .history",
                      "model.section = .storage", "model.section = .help", "model.section = .portAI",
                      "model.section = .library"):
            self.assertIn(token, overview, f"overview lost entry {token}")
        quick_actions = block_after(self.source, "private var quickActionButtons: some View")
        self.assertIn("model.section = .library", quick_actions)
        self.assertIn("model.section = .portAI", quick_actions)
        self.assertIn("model.section = .status", quick_actions)
        self.assertIn("model.section = .help", quick_actions)

    def test_footer_keeps_preview_install_and_launch(self):
        footer = block_after(self.source, "private var footer: some View")
        self.assertIn("model.confirmPlay = true", footer)
        self.assertIn("model.prepare()", footer)
        self.assertIn("model.confirmInstall = true", footer)
        self.assertIn("installButtonTitle", footer)
        self.assertIn("prominentAccent", footer)

    def test_help_diagnostics_and_privacy_controls(self):
        help = block_after(self.source, "private var helpPage: some View")
        self.assertIn("diagnosticSummary", help)
        self.assertIn("saveDiagnostics()", help)
        self.assertIn("copyToPasteboard(diagnosticSummary)", help)
        self.assertIn("helpLinksContent", help)
        summary = block_after(self.source, "private var diagnosticSummary: String")
        for key in ('"Appearance = \\(model.appearance.rawValue)"', '"Compatibility = \\(status)"',
                    '"Transactions = \\(model.records.count)"', '"Interrupted = '):
            self.assertIn(key, summary)
        self.assertIn("Export only known fields", self.source)
        save = block_after(self.source, "private func saveDiagnostics()")
        self.assertIn("NSSavePanel()", save)
        self.assertIn('panel.nameFieldStringValue = "NightCity-diagnostics.txt"', save)
        self.assertIn(".plainText", save)
        self.assertIn("diagnosticSummary.write(to: url, atomically: true, encoding: .utf8)", save)

        assert_regex(self, r'@AppStorage\("hide-local-paths"\)\s+private var hidePaths\s*=\s*false', self.source)
        settings = block_after(self.source, "private var settingsPage: some View")
        assert_regex(self, r'Toggle\(tr\("隐藏常用本机路径（截图时使用）",\s*"Hide common local paths for screenshots"\),\s*isOn:\s*\$hidePaths\)', settings)
        assert_regex(self, r"private func display\(_ text: String\) -> String \{ hidePaths \? redact\(text\) : text \}", self.source)
        # Privacy redaction covers configured roots, API key, home paths and token-like strings.
        redact = block_after(self.source, "func redact(_ text: String) -> String")
        self.assertIn("root, with: \"…\"", redact)
        self.assertIn("replacingOccurrences(of: aiKey, with: \"[redacted]\")", redact)
        self.assertIn(r'"/Users/[^/\s]+"', redact)
        self.assertIn(r'"(?i)(bearer\s+|sk-)[a-z0-9._\-]+"', redact)
        # Hide-paths is applied broadly across the interface, not only one label.
        self.assertGreaterEqual(len(re.findall(r"display\(", self.source)), 50)

    def test_old_show_tools_modal_is_gone(self):
        self.assertNotIn(".sheet(isPresented: $model.showTools", self.source)
        self.assertNotIn("showTools: $model.showTools", self.source)
        self.assertEqual(len(re.findall(r"\bshowTools\b", self.source)), 3)
        block = block_after(self.source, "@Published var showTools = false")
        assert_regex(self, r"if showTools\s*\{\s*section = \.settings\s*showTools = false\s*\}", block)
        self.assertNotIn("TabView", self.source)

    def test_new_copy_is_bilingual(self):
        cjk = re.compile(r"[\u4e00-\u9fff]")
        pairs = re.findall(r'tr\(\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+),\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)\)', self.source)
        self.assertGreater(len(pairs), 150)
        for chinese_part, english_part in pairs:
            english = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', english_part))
            self.assertTrue(english.strip(), chinese_part)
            self.assertIsNone(cjk.search(english), chinese_part)


if __name__ == "__main__":
    unittest.main()
