"""Static guardrails for the Build 52 review follow-up fixes."""
import re
import unittest
from pathlib import Path

try:
    from test_build47_ui import block_after
except ImportError:  # when run as tests.test_build52_review_fixes from the repo root
    from tests.test_build47_ui import block_after

ROOT = Path(__file__).resolve().parents[1]
SWIFT_PATH = ROOT / "app/NightCity.swift"


def normalize(text):
    return re.sub(r"\s+", " ", text)


class ReplyTaskIsolationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.details = block_after(cls.source, "private var portDetails: some View")
        cls.card = block_after(
            cls.source, "private func portTaskCard(_ task: MacPortTask) -> some View")
        cls.methods = {
            name: block_after(cls.source, f"func {name}(")
            for name in (
                "runExport", "registerSingle", "reviewDLL", "runAutoPort", "analyzePort",
                "classifyPort", "registerPort", "packagePort", "adoptDirectOriginal",
                "probeDirectInstall",
            )
        }

    def test_conversion_result_and_reports_are_gated_by_the_producing_task(self):
        self.assertIn(
            "if let reply = model.dllReply, model.dllReplyTask == model.macPortTask { conversionResult(reply) }",
            self.details)
        self.assertIn(
            "if model.portReplyTask == model.macPortTask, let result = model.portReply?.port {",
            self.details)
        self.assertIn(
            "} else if model.portReplyTask == model.macPortTask, let result = model.portReply {",
            self.details)
        self.assertIn(
            "if model.portReplyTask == model.macPortTask, let reply = model.portReply { replyNotes(reply) }",
            self.details)
        self.assertEqual(self.details.count("model.dllReplyTask == model.macPortTask"), 1)
        self.assertEqual(self.details.count("model.portReplyTask == model.macPortTask"), 3)
        self.assertEqual(self.details.count("conversionResult("), 1)

    def test_switching_tasks_does_not_clear_replies_or_inputs(self):
        self.assertIn("model.macPortTask = task", self.card)
        for token in ("dllReplyTask", "portReplyTask", "clearReplies", "pendingExport",
                      "portZip", "dllReply", "portReply"):
            self.assertNotIn(token, self.card, f"task card must not clear or touch {token}")

    def test_reply_sites_record_the_originating_task(self):
        self.assertIn(
            'dllReplyTask = input.command == "dll-export" ? .convertDLL : .convertMod',
            self.methods["runExport"])
        self.assertIn("dllReplyTask = .convertDLL", self.methods["registerSingle"])
        self.assertIn("dllReplyTask = .inspect", self.methods["reviewDLL"])
        auto = self.methods["runAutoPort"]
        self.assertIn("let originTask = dllReplyTask ?? .convertMod", auto)
        self.assertGreaterEqual(auto.count("dllReplyTask = originTask"), 2)
        for name in ("analyzePort", "registerPort", "packagePort"):
            self.assertIn("let task = macPortTask", self.methods[name], name)
            self.assertIn("portReplyTask = task", self.methods[name], name)
        classify = self.methods["classifyPort"]
        self.assertIn("dllReplyTask = task", classify)
        self.assertIn("portReplyTask = task", classify)
        self.assertIn("dllReplyTask = .convertMod", self.methods["adoptDirectOriginal"])
        self.assertIn("dllReplyTask = .convertMod", self.methods["probeDirectInstall"])
        self.assertNotIn("replyTask", self.source)

    def test_dll_and_port_reply_owners_are_separate_fields(self):
        self.assertIn("@Published var dllReplyTask: MacPortTask? = nil", self.source)
        self.assertIn("@Published var portReplyTask: MacPortTask? = nil", self.source)
        self.assertIn("dllReplyTask = nil", self.source)
        self.assertIn("portReplyTask = nil", self.source)

    def test_auto_port_inherits_the_offering_reply_task(self):
        auto = self.methods["runAutoPort"]
        self.assertIn("let originTask = dllReplyTask ?? .convertMod", auto)
        self.assertNotIn("dllReplyTask = .convertMod", auto)


class ProfileSwitchPruningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.set_profile = block_after(cls.source, "func setProfile(")
        cls.retry = block_after(cls.source, "func retryExport(")

    def test_can_retry_and_retry_require_native_profile(self):
        self.assertIn("var canRetryExport: Bool { profile == .native && pendingExport != nil }",
                      self.source)
        self.assertIn("guard busy == nil, profile == .native, var input = pendingExport else { return }",
                      self.retry)

    def test_set_profile_clears_pending_export_and_reply_state(self):
        self.assertIn("pendingExport = nil", self.set_profile)
        self.assertIn("clearReplies()", self.set_profile)
        self.assertIn("clearAI()", self.set_profile)
        self.assertLess(self.set_profile.index("pendingExport = nil"),
                        self.set_profile.index("clearReplies()"))


class ProfileGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.mod = normalize(block_after(cls.source, "private var portModTask: some View"))
        cls.dll = normalize(block_after(cls.source, "private var portDLLTask: some View"))
        cls.crossover = normalize(
            block_after(cls.source, "private var crossoverModTask: some View"))
        cls.more = normalize(block_after(cls.source, "private var portMoreTools: some View"))
        cls.ready = block_after(cls.source, "var autoPortReady: Bool")

    def test_mod_task_keeps_native_conversion_inside_native_profile(self):
        self.assertIn("if model.profile == .native {", self.mod)
        self.assertIn("conversionActions", self.mod)
        self.assertIn("} else { crossoverModTask }", self.mod)
        self.assertIn("private var crossoverModTask", self.source)
        for token in ("model.classifyPort()", "model.analyzePort()", "model.packagePort()",
                      "model.selectPortZIP()", "model.section = .settings"):
            self.assertIn(token, self.crossover, token)
        self.assertNotIn("conversionActions", self.crossover)
        self.assertNotIn("exportMod(", self.crossover)

    def test_dll_task_keeps_native_actions_and_explains_crossover_limit(self):
        self.assertIn("if model.profile == .native {", self.dll)
        self.assertIn("model.exportMod(full: false)", self.dll)
        self.assertIn("model.registerSingle()", self.dll)
        self.assertIn("当前是 CrossOver 兼容模式", self.dll)
        self.assertIn("model.section = .settings", self.dll)

    def test_single_dll_copy_no_longer_promises_ai_auto_port(self):
        self.assertIn("AI 自动移植只适用于完整 Mod ZIP", self.dll)
        self.assertNotIn("找不到匹配的 Mac 插件", self.dll)
        self.assertNotIn("转换结果会提供「用 AI 自动移植", self.dll)

    def test_autoport_requires_native_profile(self):
        self.assertTrue(
            normalize(self.ready).lstrip("{ ").startswith("profile == .native &&"), self.ready)
        method = normalize(block_after(self.source, "func runAutoPort("))
        self.assertIn("profile == .native", method)
        self.assertIn("自动移植仅适用于「Steam Mac 原生版」", method)

    def test_more_tools_names_the_target_and_blocks_dll_task(self):
        self.assertIn("目标 ZIP：", self.more)
        self.assertIn("model.macPortTask == .convertDLL", self.more)
        self.assertIn("model.busy != nil || model.portZip == nil || model.macPortTask == .convertDLL",
                      self.more)
        self.assertIn("AI 源码移植", self.more)
        self.assertIn("仅在「转换 Mod ZIP」「AI 源码移植」或「检查与验证」中可用", self.more)


class UiFollowupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")
        cls.card = block_after(
            cls.source, "private func portTaskCard(_ task: MacPortTask) -> some View")
        cls.port = block_after(cls.source, "func selectPortZIP() -> Bool")

    def test_select_port_zip_reports_success_and_is_busy_guarded(self):
        self.assertIn("@discardableResult", self.source[self.source.index("func selectPortZIP() -> Bool") - 60:self.source.index("func selectPortZIP() -> Bool")])
        self.assertIn("guard busy == nil else { return false }", self.port)
        self.assertIn("guard picker.runModal() == .OK, let path = picker.url?.path else { return false }", self.port)
        self.assertIn("if model.selectPortZIP() { model.macPortTask = .inspect }", self.source)

    def test_card_accessibility_announces_badge_selection_and_checkmark(self):
        self.assertIn('Image(systemName: "checkmark.circle.fill")', self.card)
        self.assertIn(
            r'.accessibilityLabel(Text(task.badge.map { "\(task.title) · \($0)" } ?? task.title))',
            self.card)
        self.assertIn(".accessibilityAddTraits(selected ? [.isSelected] : [])", self.card)
        self.assertIn(".accessibilityValue(Text(selected ? task.detail", self.card)

    def test_ai_zip_row_truncates_and_has_help(self):
        ai = block_after(self.source, "private var aiDetails: some View")
        self.assertIn("选择原始 Mod ZIP…", ai)
        row_start = ai.index("选择原始 Mod ZIP…")
        row = ai[max(0, row_start - 300):row_start + 800]
        self.assertIn(".truncationMode(.middle)", row)
        self.assertIn(".help(display(zip))", row)


class LegacyBackendCopyTest(unittest.TestCase):
    def test_dll_trial_prompt_uses_current_task_name(self):
        backend = (ROOT / "installer/mod_export.py").read_text(encoding="utf-8")
        self.assertNotIn("转换完整 Mod ZIP", backend)
        self.assertIn("「转换 Mod ZIP」", backend)
        english = (ROOT / "installer/messages.en.json").read_text(encoding="utf-8")
        self.assertIn("Open Convert Mod ZIP and choose it", english)
        self.assertNotIn("Choose Convert Full Mod ZIP", english)


if __name__ == "__main__":
    unittest.main()
