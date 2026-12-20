"""Build 52 UI guardrails: task-first Mac porting and AI page.

The page now starts with a four-way task chooser instead of showing every
advanced control at once. These static checks pin the navigation contract and
the placement of the primary actions.
"""
import unittest
from pathlib import Path

try:
    from test_build47_ui import block_after
except ImportError:  # when run as tests.test_build52_ui from the repo root
    from tests.test_build47_ui import block_after

ROOT = Path(__file__).resolve().parents[1]
SWIFT_PATH = ROOT / "app/NightCity.swift"


class PortTaskChooserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")

    def test_four_tasks_and_default_state(self):
        task_enum = block_after(self.source, "enum MacPortTask: String, CaseIterable, Identifiable")
        self.assertIn("case convertMod, convertDLL, sourceAI, inspect", task_enum)
        for title in ('tr("转换 Mod ZIP", "Convert Mod ZIP")',
                      'tr("单个 DLL", "Single DLL")',
                      'tr("AI 源码移植", "AI Source Port")',
                      'tr("检查与验证", "Inspect & Test")'):
            self.assertIn(title, task_enum)
        self.assertIn("@Published var macPortTask: MacPortTask = .convertMod", self.source)
        self.assertNotIn("@State private var portTask", self.source)

    def test_chooser_is_the_primary_navigation(self):
        chooser = block_after(self.source, "private var portTaskChooser: some View")
        self.assertIn("LazyVGrid", chooser)
        self.assertIn("ForEach(MacPortTask.allCases)", chooser)
        self.assertIn("portTaskCard(task)", chooser)
        self.assertIn('tr("你想做什么？", "What do you want to do?")', chooser)

        card = block_after(self.source, "private func portTaskCard(_ task: MacPortTask) -> some View")
        self.assertIn("model.macPortTask == task", card)
        self.assertIn("model.macPortTask = task", card)
        self.assertIn(".buttonStyle(.plain)", card)
        self.assertIn('accessibilityValue(Text(selected ? task.detail + " · " + tr("已选择", "Selected") : task.detail))', card)

    def test_task_body_switches_all_four_tasks(self):
        body = block_after(self.source, "private var portTaskBody: some View")
        for token in ("case .convertMod", "portModTask",
                      "case .convertDLL", "portDLLTask",
                      "case .sourceAI", "aiDetails",
                      "case .inspect", "portInspectTask"):
            self.assertIn(token, body, f"task switch lost {token}")

    def test_port_details_only_opens_the_selected_task(self):
        details = block_after(self.source, "private var portDetails: some View")
        self.assertIn("portTaskChooser", details)
        self.assertIn("portTaskBody", details)
        self.assertIn("conversionResult(reply)", details)
        self.assertIn("portMoreTools", details)
        # Advanced setting blocks are not in the top-level page body.
        self.assertNotIn("portOutputControls", details)
        self.assertNotIn("portProjectControls", details)
        self.assertNotIn("dllDetails", details)
        self.assertNotIn("aiDetails", details)
        # The old all-at-once section headings are gone.
        self.assertNotIn("Offline conversion", self.source)
        self.assertNotIn("快速分析与仅验证模式", self.source)
        self.assertNotIn("AI 源码移植（实验功能）", self.source)

    def test_convert_mod_task_has_one_primary_action_and_inspect_fallback(self):
        mod = block_after(self.source, "private var portModTask: some View")
        self.assertIn("conversionActions", mod)
        self.assertIn("model.packagePort()", mod)
        self.assertIn("model.selectPortZIP()", mod)
        self.assertIn("model.macPortTask = .inspect", mod)
        self.assertIn('tr("转换已选 ZIP", "Convert selected ZIP")', mod)
        self.assertIn('tr("先选择 ZIP 查看内容…", "Choose ZIP to inspect…")', mod)
        actions = block_after(self.source, "private var conversionActions: some View")
        self.assertIn("model.exportMod(full: true)", actions)
        self.assertIn('tr("选择 Mod ZIP 并转换…", "Choose Mod ZIP and Convert…")', actions)

    def test_single_dll_task_offers_export_and_pairing(self):
        dll = block_after(self.source, "private var portDLLTask: some View")
        self.assertIn("model.exportMod(full: false)", dll)
        self.assertIn("model.registerSingle()", dll)
        self.assertIn('tr("导出单个 DLL…", "Port a Single DLL…")', dll)
        self.assertIn('tr("登记 DLL 与 Mac 包…", "Pair DLL with Mac ZIP…")', dll)
        self.assertIn("AI 自动移植", dll)
        self.assertNotIn("model.packagePort()", dll)

    def test_inspect_task_and_collapsed_more_tools(self):
        inspect = block_after(self.source, "private var portInspectTask: some View")
        for token in ("model.selectPortZIP()", "model.classifyPort()", "model.analyzePort()",
                      "registerMatchingMacZIPButton", "dllDetails"):
            self.assertIn(token, inspect, f"inspect task lost {token}")

        more = block_after(self.source, "private var portMoreTools: some View")
        self.assertIn('DisclosureGroup(tr("更多工具与导出设置", "More tools and export settings"))', more)
        for token in ("portOutputControls", "portProjectControls",
                      "packagePort(exportPartial: true)", "model.customKit"):
            self.assertIn(token, more, f"more tools lost {token}")

    def test_ai_details_is_a_plain_task_view_not_a_disclosure(self):
        ai = block_after(self.source, "private var aiDetails: some View")
        self.assertNotIn("isExpanded: $model.showLocalAI", ai)
        self.assertNotIn("showLocalAI", ai)
        self.assertNotIn('DisclosureGroup(tr("AI 源码移植', ai)
        self.assertIn("portTaskHeading", ai)
        self.assertIn('model.requestAI("draft")', ai)
        self.assertIn('model.requestAI("generate")', ai)
        self.assertIn("model.runAI(build: true)", ai)
        self.assertIn("Model.localProvider", ai)

    def test_page_subtitle_announces_the_task_choice(self):
        page = block_after(self.source, "private var portAIPage: some View")
        self.assertIn("先选你想做的事", page)
        self.assertIn("portDetails", page)


if __name__ == "__main__":
    unittest.main()
