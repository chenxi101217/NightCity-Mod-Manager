"""Build 52 independent review guardrails (test-engineer).

Read-only static checks over app/NightCity.swift. They pin the task-first layout
boundaries that tests/test_build52_ui.py leaves open:

* every pre-existing Mac-port action is reachable from exactly one task body
  (or from the collapsed "More tools" disclosure), and no helper is orphaned;
* the new AI source "Choose original Mod ZIP..." row is wired, busy-guarded and
  keeps the on-device source-only optional hint vs. required-ZIP hint correct;
* task switching only mutates Model.macPortTask and never clears portZip/AI state;
* every new primary control is disabled while model.busy is set;
* the new enum/copy is bilingual and the block extractor stays reliable on the
  new blocks.

These are deterministic source checks: no app launch, network, game or save
access. They intentionally do not weaken any existing assertion.
"""
import re
import unittest
from pathlib import Path

try:
    from test_build47_ui import block_after
except ImportError:  # when run as tests.test_build52_review from the repo root
    from tests.test_build47_ui import block_after

ROOT = Path(__file__).resolve().parents[1]
SWIFT_PATH = ROOT / "app/NightCity.swift"
TASK_BLOCKS = ("portModTask", "portDLLTask", "portInspectTask", "aiDetails")
HELPER_BLOCKS = (
    "portDetails", "portTaskChooser", "portTaskBody", "portModTask", "portDLLTask",
    "portInspectTask", "portMoreTools", "conversionActions", "portProjectControls",
    "portOutputControls", "dllDetails", "localModelControls", "portZipChip", "aiDetails",
)
TASK_CARD_MARKER = "private func portTaskCard(_ task: MacPortTask) -> some View"
TASK_HEADING_MARKER = "private func portTaskHeading(_ title: String) -> some View"


def normalize(text):
    return re.sub(r"\s+", " ", text)


def button_slice(block, action_token, occurrence=0):
    """Return the source slice of the Button owning action_token.

    Starts at the nearest preceding `Button` and ends before the next `Button`,
    so modifier chains such as `.disabled(...)` stay inside the slice.
    """
    position = -1
    for _ in range(occurrence + 1):
        position = block.index(action_token, position + 1)
    start = block.rfind("Button", 0, position)
    if start == -1:
        start = position
    following = block.find("Button", position + len(action_token))
    return block[start:following if following != -1 else len(block)]


class PortTaskReachabilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.blocks = {
            name: block_after(cls.source, f"private var {name}: some View")
            for name in HELPER_BLOCKS
        }
        cls.blocks["portTaskCard"] = block_after(cls.source, TASK_CARD_MARKER)
        cls.blocks["portTaskHeading"] = block_after(cls.source, TASK_HEADING_MARKER)

    def test_every_helper_used_by_the_port_page_is_declared(self):
        for name in (*TASK_BLOCKS, "portDetails", "portTaskChooser", "portTaskBody",
                     "portMoreTools", "conversionActions", "portProjectControls",
                     "portOutputControls", "dllDetails", "localModelControls", "portZipChip",
                     "registerMatchingMacZIPButton"):
            self.assertRegex(
                self.source, rf"private\s+var\s+{name}\b", f"{name} is referenced but not declared")
        for name in ("portTaskCard", "portTaskHeading"):
            self.assertRegex(
                self.source, rf"private\s+func\s+{name}\b", f"{name} is referenced but not declared")
        # The old inline action row is gone; every legacy button must live in a task block now.
        self.assertNotIn("portManualActionButtons", self.source)

    def test_conversion_actions_live_in_their_intended_task_only(self):
        actions = self.blocks["conversionActions"]
        self.assertIn("model.exportMod(full: true)", actions)
        self.assertNotIn("exportMod(full: false)", actions)
        self.assertNotIn("registerSingle()", actions)
        # Full-ZIP conversion: only the Mod ZIP task, and only through conversionActions.
        self.assertIn("conversionActions", self.blocks["portModTask"])
        for name in TASK_BLOCKS:
            if name != "portModTask":
                self.assertNotIn("conversionActions", self.blocks[name], name)
        for name in TASK_BLOCKS:
            self.assertNotIn("exportMod(full: true)", self.blocks[name], name)
        # Single DLL export and pairing: only the Single DLL task.
        dll = self.blocks["portDLLTask"]
        self.assertIn("model.exportMod(full: false)", dll)
        self.assertIn("model.registerSingle()", dll)
        for name in ("portModTask", "portInspectTask", "aiDetails"):
            self.assertNotIn("exportMod(full: false)", self.blocks[name], name)
            self.assertNotIn("registerSingle()", self.blocks[name], name)
        # Inspect / compare / DLL review: only the Inspect & Test task.
        inspect = self.blocks["portInspectTask"]
        for token in ("model.selectPortZIP()", "model.classifyPort()", "model.analyzePort()", "dllDetails"):
            self.assertIn(token, inspect, token)
        for name in ("portModTask", "portDLLTask", "aiDetails"):
            self.assertNotIn("classifyPort()", self.blocks[name], name)
            self.assertNotIn("analyzePort()", self.blocks[name], name)
            self.assertNotIn("dllDetails", self.blocks[name], name)
        dll_details = self.blocks["dllDetails"]
        self.assertIn("model.reviewDLL(file.path)", dll_details)
        self.assertIn("model.reviewDLL(zip)", dll_details)
        self.assertIn("model.reviewDLL(file.path, trial: true)", dll_details)
        self.assertIn("if model.profile == .native {", dll_details)
        # Selected-ZIP conversion is offered in the Mod ZIP task; advanced partial
        # export is only in the collapsed More tools disclosure.
        self.assertIn("model.packagePort()", self.blocks["portModTask"])
        for name in ("portDLLTask", "portInspectTask", "aiDetails"):
            self.assertNotIn("packagePort()", self.blocks[name], name)
        self.assertIn("model.packagePort(exportPartial: true)", self.blocks["portMoreTools"])
        for name in TASK_BLOCKS:
            self.assertNotIn("packagePort(exportPartial: true)", self.blocks[name], name)

    def test_secondary_tools_are_confined_to_more_tools(self):
        more = self.blocks["portMoreTools"]
        self.assertIn("portOutputControls", more)
        self.assertIn("portProjectControls", more)
        self.assertIn("model.customKit", more)
        self.assertIn("model.choosePortOutput()", self.blocks["portOutputControls"])
        self.assertIn("model.portOutput = nil", self.blocks["portOutputControls"])
        self.assertIn("model.importPort(path)", self.blocks["portProjectControls"])
        self.assertIn("model.exportPort()", self.blocks["portProjectControls"])
        for name in TASK_BLOCKS:
            block = self.blocks[name]
            for token in ("portOutputControls", "portProjectControls", "choosePortOutput",
                          "importPort", "exportPort", "customKit", "portActionReply"):
                self.assertNotIn(token, block, f"{name} leaks advanced control {token}")
        # The output/project controls are only rendered from the disclosure, not portDetails directly.
        for token in ("portOutputControls", "portProjectControls"):
            self.assertNotIn(token, self.blocks["portDetails"])

    def test_native_only_controls_keep_their_profile_gate_inside_the_task(self):
        inspect = normalize(self.blocks["portInspectTask"])
        self.assertRegex(
            inspect,
            r"if model\.profile == \.native \{ registerMatchingMacZIPButton \}",
            "Register matching Mac ZIP must stay native-only in Inspect & Test")
        dll_details = normalize(self.blocks["dllDetails"])
        self.assertIn(
            'if model.profile == .native { Divider() Label(tr("本地行为验证", "Local behavior trial")',
            dll_details,
            "Local behavior trial must stay native-only")


class BusyGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.blocks = {
            name: block_after(cls.source, f"private var {name}: some View")
            for name in HELPER_BLOCKS
        }
        cls.blocks["registerMatchingMacZIPButton"] = block_after(
            cls.source, "private var registerMatchingMacZIPButton: some View")

    def assert_disabled(self, block, token, expected, occurrence=0):
        slice_text = normalize(button_slice(block, token, occurrence))
        self.assertIn(
            f".disabled({expected})", slice_text,
            f"control using {token} (#{occurrence}) must be disabled by: {expected}\n{slice_text[:400]}")

    def test_mod_zip_task_controls_are_busy_guarded(self):
        self.assert_disabled(self.blocks["conversionActions"], "model.exportMod(full: true)", "model.busy != nil")
        mod = self.blocks["portModTask"]
        # selected-ZIP action
        self.assert_disabled(mod, "model.packagePort()", "model.busy != nil")
        # "Choose another ZIP…" and "Choose ZIP to inspect…" are the two selectPortZIP occurrences
        self.assertEqual(mod.count("model.selectPortZIP()"), 2)
        for occurrence in (0, 1):
            self.assert_disabled(mod, "model.selectPortZIP()", "model.busy != nil", occurrence)

    def test_single_dll_and_inspect_controls_are_busy_guarded(self):
        dll = self.blocks["portDLLTask"]
        self.assert_disabled(dll, "model.exportMod(full: false)", "model.busy != nil")
        self.assert_disabled(dll, "model.registerSingle()", "model.busy != nil")
        inspect = self.blocks["portInspectTask"]
        self.assert_disabled(inspect, "model.selectPortZIP()", "model.busy != nil")
        self.assert_disabled(inspect, "model.classifyPort()", "model.busy != nil || model.portZip == nil")
        self.assert_disabled(inspect, "model.analyzePort()", "model.busy != nil || model.portZip == nil")
        dll_details = normalize(self.blocks["dllDetails"])
        self.assertIn(".disabled(model.busy != nil)", dll_details)
        self.assert_disabled(self.blocks["dllDetails"], "model.reviewDLL(file.path, trial: true)", "model.busy != nil")

    def test_more_tools_controls_are_busy_guarded(self):
        more = self.blocks["portMoreTools"]
        self.assert_disabled(more, "model.packagePort(exportPartial: true)",
                             "model.busy != nil || model.portZip == nil || model.macPortTask == .convertDLL")
        self.assertIn("目标 ZIP：", more)
        self.assertIn("model.macPortTask == .convertDLL", more)
        self.assert_disabled(self.blocks["portProjectControls"], "model.importPort(path)", "model.busy != nil")
        self.assert_disabled(self.blocks["portProjectControls"], "model.exportPort()",
                             "model.busy != nil || model.lastPortProject == nil")
        self.assert_disabled(self.blocks["portOutputControls"], "model.choosePortOutput()", "model.busy != nil")
        self.assert_disabled(self.blocks["portOutputControls"], "model.portOutput = nil", "model.busy != nil")
        card = normalize(self.blocks["registerMatchingMacZIPButton"])
        self.assertIn(".disabled(model.busy != nil || model.portZip == nil)", card)

    def test_ai_source_controls_are_busy_guarded(self):
        ai = self.blocks["aiDetails"]
        self.assert_disabled(ai, "model.selectPortZIP()", "model.busy != nil")
        self.assert_disabled(ai, "model.searchSource()", "model.portZip == nil")
        draft = normalize(button_slice(ai, 'model.requestAI("draft")'))
        for guard in ("model.portZip == nil", "model.aiSource == nil", "model.aiModel.isEmpty",
                      '(model.aiProvider == "DeepSeek" && model.aiKey.isEmpty)', "!model.customEndpointReady"):
            self.assertIn(guard, draft, f"cloud draft button lost guard {guard}")
        generate = normalize(button_slice(ai, 'model.requestAI("generate")'))
        for guard in ("model.portZip == nil", "model.aiModel.isEmpty",
                      '(model.aiProvider == "DeepSeek" && model.aiKey.isEmpty)', "!model.customEndpointReady"):
            self.assertIn(guard, generate, f"experimental draft button lost guard {guard}")
        # Whole AI task is also disabled while busy (covers pickers, editors, consent buttons).
        self.assertRegex(normalize(ai), r"\.padding\(\.top, 6\)\.disabled\(model\.busy != nil\) \}$")
        local = normalize(block_after(self.source, "private var localModelControls: some View"))
        self.assertIn("Button(tr(\"在本机生成差异\", \"Preview local changes\"))", local)


class AiSourceTaskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.ai = block_after(cls.source, "private var aiDetails: some View")
        cls.norm = normalize(cls.ai)
        cls.local = block_after(cls.source, "private var localModelControls: some View")

    def test_new_zip_picker_row_is_wired(self):
        self.assertIn(
            'Button(tr("选择原始 Mod ZIP…", "Choose original Mod ZIP…")) { model.selectPortZIP() } '
            '.disabled(model.busy != nil)',
            self.norm)
        # Row sits between the task heading and the GitHub source search.
        self.assertLess(self.norm.index('portTaskHeading('), self.norm.index("选择原始 Mod ZIP…"))
        self.assertLess(self.norm.index("选择原始 Mod ZIP…"), self.norm.index("用插件名搜索 GitHub 源码"))

    def test_row_hints_cover_selected_optional_and_required_states(self):
        selected = self.norm.index('if let zip = model.portZip { Text(display(URL(fileURLWithPath: zip).lastPathComponent))')
        optional = self.norm.index(
            'else if model.onDevice && model.localSourceOnly { Text(tr("仅预览源码时可不选。", "Optional for source-only preview."))')
        required = self.norm.index(
            'else { Text(tr("需要原始 Windows Mod ZIP。", "The original Windows Mod ZIP is required."))')
        self.assertLess(selected, optional)
        self.assertLess(optional, required)
        self.assertIn('.font(.caption).foregroundStyle(.secondary).lineLimit(1)', self.norm)
        self.assertLess(self.norm.index("选择原始 Mod ZIP…"), selected)

    def test_cloud_vs_local_zip_and_source_contract(self):
        # Cloud providers stay hidden outside the native profile; the picker only offers local there.
        picker = block_after(self.ai, 'Picker(tr("模型服务", "Provider")')
        self.assertIn('.tag(Model.localProvider)', normalize(picker))
        native = block_after(picker, "if model.profile == .native")
        for token in ('"LM Studio (free, local)"', '"DeepSeek"', '"Custom (OpenAI compatible)"'):
            self.assertIn(token, native)
        self.assertNotIn("LM Studio", normalize(picker).replace(normalize(native), ""))
        # Cloud draft needs BOTH the original ZIP and the source folder; generate needs the ZIP.
        draft = normalize(button_slice(self.ai, 'model.requestAI("draft")'))
        self.assertRegex(draft, r"\.disabled\(model\.portZip == nil \|\| model\.aiSource == nil")
        generate = normalize(button_slice(self.ai, 'model.requestAI("generate")'))
        self.assertRegex(generate, r"\.disabled\(model\.portZip == nil \|\| model\.aiModel\.isEmpty")
        # Experimental no-source generation is not offered by the on-device model.
        self.assertRegex(
            self.norm,
            r"if !model\.onDevice \{ Divider\(\) Text\(tr\(\"无源码时生成实验性草稿\"")
        # Local preview: source folder always required; ZIP only required on native when not source-only.
        local = normalize(self.local)
        self.assertIn(
            ".disabled(!model.localWeightsPresent || model.aiSource == nil || "
            "(model.profile == .native && !model.localSourceOnly && model.portZip == nil))", local)
        self.assertIn("if model.profile == .native { Toggle(tr(\"仅预览源码（无需游戏或 ZIP）\"", local)


class TaskStateBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.card = block_after(cls.source, TASK_CARD_MARKER)
        cls.body = block_after(cls.source, "private var portTaskBody: some View")
        cls.chooser = block_after(cls.source, "private var portTaskChooser: some View")

    def test_mac_port_task_is_published_model_state_defaulting_to_convert_mod(self):
        model_at = self.source.index("final class Model: ObservableObject")
        task_at = self.source.index("@Published var macPortTask: MacPortTask = .convertMod")
        installer_at = self.source.index("struct InstallerView: View")
        self.assertLess(model_at, task_at)
        self.assertLess(task_at, installer_at)
        self.assertNotIn("@State private var macPortTask", self.source)
        self.assertNotIn("@AppStorage", self.source[task_at - 200:task_at + 80])

    def test_every_task_mutation_is_explicit_and_bounded(self):
        assignments = re.findall(r"macPortTask(?:\s*:\s*MacPortTask)?\s*=\s*([A-Za-z0-9_.]+)", self.source)
        self.assertEqual(
            sorted(assignments), sorted([".convertMod", "task", ".inspect"]),
            "unexpected macPortTask writes; review state boundaries before adding resets")

    def test_card_tap_only_switches_the_task_and_keeps_existing_inputs(self):
        card = normalize(self.card)
        self.assertIn("model.macPortTask = task", card)
        self.assertIn("let selected = model.macPortTask == task", card)
        for side_effect in ("selectPortZIP", "model.portZip =", "clearAI", "portReply =", "portZip = nil",
                            "packagePort", "exportMod", "macPortTask = .convertMod"):
            self.assertNotIn(side_effect, card, f"card tap must not perform {side_effect}")

    def test_chooser_offers_all_cases_and_body_is_exhaustive(self):
        self.assertIn("ForEach(MacPortTask.allCases)", self.chooser)
        self.assertRegex(self.body, r"switch model\.macPortTask \{")
        for case, view in (("convertMod", "portModTask"), ("convertDLL", "portDLLTask"),
                           ("sourceAI", "aiDetails"), ("inspect", "portInspectTask")):
            self.assertRegex(self.body, rf"case \.{case}:\s*{re.escape(view)}\b")
        self.assertNotIn("default:", self.body)

    def test_each_task_view_has_a_heading_and_no_stale_disclosure_bindings(self):
        for name, marker in (("portModTask", "private var portModTask: some View"),
                             ("portDLLTask", "private var portDLLTask: some View"),
                             ("portInspectTask", "private var portInspectTask: some View"),
                             ("aiDetails", "private var aiDetails: some View")):
            block = block_after(self.source, marker)
            self.assertIn("portTaskHeading(", block, f"{name} lost its task heading")
        self.assertNotIn("showLocalAI", self.source)

    def test_selecting_a_zip_keeps_the_task_choice(self):
        function = block_after(self.source, "func selectPortZIP()")
        self.assertIn("guard busy == nil else { return false }", function)
        self.assertIn("guard picker.runModal() == .OK, let path = picker.url?.path else { return false }", function)
        self.assertIn("portZip = path", function)
        self.assertIn("portReply = nil", function)
        self.assertNotIn("macPortTask", function)
        # portZip observer clears dependent replies/AI state; it must not touch task selection.
        observer = self.source[self.source.index("@Published var portZip"):]
        observer = observer[:observer.index("\n", observer.index("@Published var portZip"))]
        self.assertIn("pendingExport = nil", observer)
        self.assertIn("dllReply = nil", observer)
        self.assertIn("clearAI()", observer)
        self.assertNotIn("macPortTask", observer)


class AccessibilityAndCopyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.card = block_after(cls.source, TASK_CARD_MARKER)
        cls.enum = block_after(cls.source, "enum MacPortTask: String, CaseIterable, Identifiable")
        cls.norm_card = normalize(cls.card)

    def test_card_announces_title_detail_and_selection(self):
        self.assertIn(r'.accessibilityLabel(Text(task.badge.map { "\(task.title) · \($0)" } ?? task.title))', self.norm_card)
        self.assertIn(".accessibilityAddTraits(selected ? [.isSelected] : [])", self.norm_card)
        self.assertIn('Image(systemName: "checkmark.circle.fill")', self.norm_card)
        self.assertIn(
            '.accessibilityValue(Text(selected ? task.detail + " · " + tr("已选择", "Selected") : task.detail))',
            self.norm_card)
        self.assertIn(".buttonStyle(.plain)", self.norm_card)
        self.assertIn(".contentShape(RoundedRectangle(cornerRadius: 10))", self.norm_card)
        self.assertNotIn(".accessibilityHint(", self.norm_card)

    def test_task_titles_and_details_are_bilingual_and_complete(self):
        expected_titles = (
            'tr("转换 Mod ZIP", "Convert Mod ZIP")',
            'tr("单个 DLL", "Single DLL")',
            'tr("AI 源码移植", "AI Source Port")',
            'tr("检查与验证", "Inspect & Test")',
        )
        expected_details = (
            'tr("把 Windows Mod ZIP 转成 Mac 可安装包", "Turn a Windows mod ZIP into a Mac package")',
            'tr("处理一个 DLL，或登记已有的 Mac 插件", "Handle one DLL or register an existing Mac plugin")',
            'tr("用 C++ 源码让 AI 生成移植草稿", "Draft a port from C++ source with AI")',
            'tr("查看包内文件与接口，或做本地行为验证", "Inspect files and interfaces, or run a local behavior test")',
        )
        for pair in (*expected_titles, *expected_details,
                     'tr("最常用", "Most common")', 'tr("实验", "Experimental")'):
            self.assertIn(pair, self.enum, pair)
        cjk = re.compile(r"[\u4e00-\u9fff]")
        pairs = re.findall(r'tr\(\s*"([^"]*)",\s*"([^"]*)"\s*\)', self.enum)
        self.assertGreaterEqual(len(pairs), 10)
        for chinese, english in pairs:
            self.assertTrue(chinese.strip() and english.strip())
            self.assertIsNone(cjk.search(english), f"untranslated English copy for {chinese}")
        # Every string literal in the enum belongs to a bilingual tr() pair.
        literals = re.findall(r'"([^"]*)"', self.enum)
        icons = set(re.findall(r'"([^"]*)"', block_after(self.enum, "var icon: String")))
        self.assertEqual(icons, {"shippingbox", "cpu", "sparkles", "checkmark.seal"})
        literals = [literal for literal in literals if literal not in icons]
        translated = [text for pair in pairs for text in pair]
        self.assertEqual(sorted(literals), sorted(translated),
                         "raw (untranslated) string literal found in MacPortTask")

    def test_new_task_copy_uses_tr_pairs(self):
        ai = normalize(block_after(self.source, "private var aiDetails: some View"))
        for pair in ('tr("选择原始 Mod ZIP…", "Choose original Mod ZIP…")',
                     'tr("仅预览源码时可不选。", "Optional for source-only preview.")',
                     'tr("需要原始 Windows Mod ZIP。", "The original Windows Mod ZIP is required.")'):
            self.assertIn(pair, ai)
        mod = normalize(block_after(self.source, "private var portModTask: some View"))
        for pair in ('tr("转换已选 ZIP", "Convert selected ZIP")',
                     'tr("换个 ZIP…", "Choose another ZIP…")',
                     'tr("先选择 ZIP 查看内容…", "Choose ZIP to inspect…")'):
            self.assertIn(pair, mod)
        dll = normalize(block_after(self.source, "private var portDLLTask: some View"))
        for pair in ('tr("导出单个 DLL…", "Port a Single DLL…")',
                     'tr("登记 DLL 与 Mac 包…", "Pair DLL with Mac ZIP…")'):
            self.assertIn(pair, dll)
        more = normalize(block_after(self.source, "private var portMoreTools: some View"))
        self.assertIn('DisclosureGroup(tr("更多工具与导出设置", "More tools and export settings"))', more)


class BlockIntegrityTest(unittest.TestCase):
    """The static tests rely on test_build47_ui.block_after; keep it honest for Build 52 code."""

    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")

    def test_new_blocks_do_not_swallow_neighboring_members(self):
        markers = [f"private var {name}: some View" for name in HELPER_BLOCKS]
        markers += [TASK_CARD_MARKER, TASK_HEADING_MARKER]
        for marker in markers:
            block = block_after(self.source, marker)
            self.assertTrue(block.startswith("{") and block.endswith("}"), marker)
            nested = re.search(r"\n    (?:@ViewBuilder\s+)?private (?:var|func) ", block)
            self.assertIsNone(nested, f"{marker} extraction swallowed the next member")

    def test_extractor_assumptions_hold_for_new_ui_blocks(self):
        # block_at() only understands simple strings and comments; triple-quoted
        # literals or escaped quotes inside interpolation would desync it.
        self.assertNotIn('"""', self.source)
        markers = [f"private var {name}: some View" for name in HELPER_BLOCKS]
        markers += [TASK_CARD_MARKER, TASK_HEADING_MARKER]
        for marker in markers:
            block = block_after(self.source, marker)
            self.assertIsNone(re.search(r'\\\([^)]*\\"', block), marker)
            self.assertEqual(block.count("{"), block.count("}"), marker)


if __name__ == "__main__":
    unittest.main()
