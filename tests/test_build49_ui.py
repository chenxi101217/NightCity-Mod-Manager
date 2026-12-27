"""Build 49 UI guardrails: explicit AI auto-port offer for unknown DLLs.

Static source assertions only. The Swift compiler check remains in
``test_build47_ui.SwiftTypecheckTest`` and the full suite runs it too.
"""
import unittest
from pathlib import Path

try:
    from test_build47_ui import block_after, function_block
except ImportError:  # when run as tests.test_build49_ui from the repo root
    from tests.test_build47_ui import block_after, function_block

ROOT = Path(__file__).resolve().parents[1]
SWIFT_PATH = ROOT / "app/NightCity.swift"


class AutoPortUIGuardrailTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SWIFT_PATH.read_text(encoding="utf-8")

    def test_reply_decodes_ai_port_offer_and_state_tracks_readiness(self):
        offer = block_after(self.source, "struct AutoPort: Decodable")
        for field in ("let eligible: Bool", "let reason: String?", "let plugin: String?",
                      "let dll: String?", "let interfaces: Int?", "let zipSha256: String?",
                      "let dlls: [AutoPortDLL]?"):
            self.assertIn(field, offer)
        item = block_after(self.source, "struct AutoPortDLL:")
        for field in ("let plugin: String", "let dll: String", "let interfaces: Int"):
            self.assertIn(field, item)
        self.assertIn("var portProjects: [String]? = nil", self.source)
        req = block_after(self.source, "struct Request: Encodable")
        self.assertIn("var zipSha256: String? = nil", req)
        self.assertIn("var expectedDlls: [AutoPortDLL]? = nil", req)
        self.assertIn("var aiPort: AutoPort? = nil", self.source)
        ready = block_after(self.source, "var autoPortReady: Bool")
        for token in ("!onDevice", "customEndpointReady", "!aiModel.isEmpty",
                      'aiProvider != "DeepSeek" || !aiKey.isEmpty',
                      '!(doctor?.path ?? game ?? "").isEmpty'):
            self.assertIn(token, ready)

    def test_explicit_consent_covers_auto_port(self):
        consent = block_after(self.source, "var aiConsentMessage: String")
        self.assertIn('["generate", "autoPort"].contains(pendingAIConsent)', consent)
        self.assertIn("不会上传 DLL 或资源文件本身", consent)
        dispatch = function_block(self.source, "private func dispatchAI(_ action: String)")
        self.assertIn('case "autoPort": Task { await runAutoPort() }', dispatch)

    def test_run_auto_port_uses_pending_export_and_adopts_success(self):
        run = function_block(self.source, "func runAutoPort() async")
        for token in (
            "let pending = pendingExport", "let zip = pending.zip",
            "dllReply?.aiPort?.eligible == true", "let zipSha256 = offer.zipSha256",
            "guard autoPortReady else",
            'var input = request("ai-generate")', "input.zip = zip",
            "input.zipSha256 = zipSha256", "input.expectedDlls = offer.items",
            "input.provider = aiProvider", "input.aiModel = aiModel",
            "input.output = pending.output ?? portOutput",
            "var answer = await perform(input)", "answer.includeWarnings",
            "answer.blockers", "feedback = Reply(",
            "lastPortProject = answer.portProject", "pendingExport = nil",
            "dllReply = answer", "await adoptExport(path)",
            "failure.aiPort = previous?.aiPort", 'failure.inputKind = "mod"',
            "dllReply = failure", "busy = nil",
        ):
            self.assertIn(token, run, f"runAutoPort lost {token}")

    def test_conversion_result_offers_ai_only_for_eligible_reply(self):
        result = block_after(self.source, "private func conversionResult(_ reply: Reply) -> some View")
        self.assertIn("reply.aiPort?.eligible == true", result)
        self.assertIn('model.requestAI("autoPort")', result)
        self.assertIn('tr("用 AI 自动移植此 DLL…", "Port This DLL with AI…")', result)
        self.assertIn('tr("用 AI 自动移植这些 DLL…", "Port These DLLs with AI…")', result)
        self.assertIn("reply.aiPort?.isMultiple == true", result)
        self.assertIn("model.autoPortReady", result)
        self.assertIn(".disabled(!model.autoPortReady)", result)
        self.assertIn("仅通过静态检查", result)
        self.assertIn("不会自动安装", result)
        self.assertGreaterEqual(result.count("reply.aiPort?.eligible == true"), 2)
        # Existing fallback buttons and gating stay intact.
        self.assertIn("model.retryExport(project: false)", result)
        self.assertIn("model.retryExport(project: true)", result)
        self.assertIn("model.canRetryExport", result)

    def test_run_export_still_keeps_pending_request_for_retry(self):
        run = block_after(self.source, "func runExport(_ input: Request) async")
        self.assertIn("if !reply.ok { pendingExport = input }", run)
        self.assertIn("dllReply = reply", run)
        self.assertIn("if reply.ok, let path = reply.path", run)
        # The AI path must not add automatic installation or launch calls.
        auto = function_block(self.source, "func runAutoPort() async")
        for forbidden in ("install(", "confirmInstall", "play()", "setupNative"):
            self.assertNotIn(forbidden, auto)


if __name__ == "__main__":
    unittest.main()
