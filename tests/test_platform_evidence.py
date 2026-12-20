"""Offline fixtures for bounded observations and conservative evidence handling."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "installer"), str(ROOT / "evaluation")]
from platform_evidence import MAX_FILE, recorded_events, routing

CONTEXT = 'InputContextFile = "cache\\inputContexts.xml"'
MAPPING = 'InputMappingFile = r6/cache/inputUserMappings.xml'
SETTINGS = "\n".join(("[Player/Input]", CONTEXT, MAPPING))
TRACE = "\n".join(f"1234 {phase} {state}"
                  for state in ("BaseInitialization", "Initialization", "Running", "Shutdown")
                  for phase in ("ENTER", "EXIT"))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = self.root / "red4ext/logs/milestones.log"
        self.log.parent.mkdir(parents=True)
        self.platform = self.root / "engine/config/platform/mac"
        self.platform.mkdir(parents=True)
        self.config = self.platform / "probe.ini"

    def test_recorded_events_are_allowlisted(self):
        self.log.write_text("42 heartbeat\n" + TRACE + "\n")
        self.assertEqual(recorded_events(self.root), ("00","02","10","12","20","22","30","32"))

    def test_incomplete_or_malformed_trace(self):
        self.assertFalse(recorded_events(self.root))
        for data in (TRACE + "\n" + TRACE, TRACE.split("\n", 1)[1], TRACE.replace("EXIT", "ENTER", 1),
                     TRACE.replace("Running", "Unknown"), TRACE + "\n1 EXIT Other extra", TRACE + "\0"):
            with self.subTest(data=data[:18]):
                self.log.write_text(data)
                self.assertFalse(recorded_events(self.root))

    def test_oversized_and_linked_trace(self):
        self.log.write_bytes(b"x" * (MAX_FILE + 1))
        self.assertFalse(recorded_events(self.root))
        self.log.unlink()
        self.config.write_text(TRACE)
        self.log.symlink_to(self.config)
        self.assertFalse(recorded_events(self.root))

    def test_hints_never_verify_consumption(self):
        self.config.write_text("\ufeff" + SETTINGS)
        self.assertEqual(routing(self.root), {"status": "referenced", "files_checked": 1,
                                            "consumption_verified": False})
        (self.platform / "other.ini").write_text(SETTINGS)
        self.assertEqual(routing(self.root)["status"], "ambiguous")

    def test_wrong_platform_comments_and_unrelated_section(self):
        pc = self.platform.with_name("pc")
        pc.mkdir()
        (pc / "valid.ini").write_text(SETTINGS)
        self.config.write_text("[Other]\n" + CONTEXT + "\n[Player/Input]\n;" + MAPPING + "\n#" + CONTEXT)
        self.assertEqual(routing(self.root)["status"], "absent")
        self.config.write_text("[Player/Input]\n" + CONTEXT)
        self.assertEqual(routing(self.root)["status"], "partial")
        (self.platform / "second.INI").write_text("[Player/Input]\n" + MAPPING)
        self.assertEqual(routing(self.root)["status"], "referenced")

    def test_conflicts_do_not_grant_a_match(self):
        for path in ("../cache/inputContexts.xml", "cache/inputContexts.xml.bak",
                     "cache/inputUserMappings.xml", "/cache/inputContexts.xml"):
            self.config.write_text(SETTINGS.replace("cache\\inputContexts.xml", path))
            self.assertEqual(routing(self.root)["status"], "ambiguous")

    def test_unsafe_or_incomplete_read(self):
        for data in (b"\xff", b"\0", b"x" * (MAX_FILE + 1)):
            self.config.write_bytes(data)
            self.assertEqual(routing(self.root)["status"], "unreadable")
        self.config.unlink()
        self.config.symlink_to(self.root / "absent")
        self.assertEqual(routing(self.root)["status"], "unreadable")

    def test_directory_limit(self):
        for i in range(129):
            (self.platform / f"{i}.ini").touch()
        self.assertEqual(routing(self.root)["status"], "unreadable")
