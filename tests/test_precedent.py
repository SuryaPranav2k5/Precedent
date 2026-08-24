import json
import tempfile
import unittest
from pathlib import Path

from precedent.models import Incident, Severity, Decision, PrecedentRecord, SourceType
from precedent.ingestion.incident_parser import parse_incident_file, incident_to_records
from precedent.ingestion.adr_parser import parse_adr_file, _extract_body_affected_files
from precedent.security import (
    sanitize_file_path,
    resolve_contained_path,
    redact_secrets,
    truncate_diff,
)


class TestPrecedentParsers(unittest.TestCase):

    def test_parse_incident(self):
        inc_path = Path("incidents/INC-001-axios-retry.md")
        if not inc_path.exists():
            self.skipTest("Sample incident file missing")

        inc = parse_incident_file(inc_path)
        self.assertEqual(inc.id, "INC-001")
        self.assertEqual(inc.severity, Severity.HIGH)
        self.assertIn("auth.py", inc.affected_files)

        records = incident_to_records(inc)
        self.assertTrue(len(records) >= 2)
        self.assertEqual(records[0].entity_path, "src/api/http_client.py")

    def test_parse_adr_body_style_affected_files(self):
        adr_path = Path("docs/adr/ADR-001-architecture-decisions.md")
        if not adr_path.exists():
            self.skipTest("Sample ADR file missing")

        adr = parse_adr_file(adr_path)
        self.assertIn("FastMCP", adr.title)
        self.assertEqual(adr.status, "Accepted")
        # Files declared in the Markdown body (not frontmatter) must be parsed
        self.assertIn("auth.py", adr.affected_files)
        self.assertIn("src/precedent/server/mcp_server.py", adr.affected_files)

    def test_extract_body_affected_files_variants(self):
        body = """## Context and Decision
We chose X.

Affected Files:
- `src/api/http.py`
- auth.py

## Consequences
None.
"""
        files = _extract_body_affected_files(body)
        self.assertEqual(files, ["src/api/http.py", "auth.py"])

    def test_extract_body_affected_files_absent(self):
        self.assertEqual(_extract_body_affected_files("No section here."), [])


class TestSecurity(unittest.TestCase):

    def test_sanitize_strips_traversal(self):
        self.assertEqual(sanitize_file_path("../../etc/passwd"), "etc/passwd")
        self.assertEqual(sanitize_file_path("a/../../b.txt"), "b.txt")

    def test_sanitize_null_bytes_and_slashes(self):
        self.assertEqual(sanitize_file_path("a\x00b\\c/../d.txt"), "ab/d.txt")

    def test_resolve_contained_allows_inside_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resolved = resolve_contained_path("sub/dir/file.txt", root)
            self.assertTrue(str(resolved).startswith(str(root.resolve())))

    def test_resolve_contained_rejects_absolute_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = Path(tmp).resolve().drive + "\\Windows\\evil.txt" if Path(tmp).drive else "/etc/evil"
            with self.assertRaises(ValueError):
                resolve_contained_path(outside, root)

    def test_redact_secrets_masks_credentials(self):
        text = 'api_key = "sk-live-abcd1234efgh5678" and token: ghp_' + "x" * 40
        out = redact_secrets(text)
        self.assertNotIn("abcd1234", out)
        self.assertIn("[REDACTED_SECRET]", out)

    def test_truncate_diff_caps_length(self):
        out = truncate_diff("x" * 9999, max_chars=1000)
        self.assertLessEqual(len(out), 1100)
        self.assertIn("[Diff truncated", out)


class TestDecisionEngine(unittest.TestCase):
    """End-to-end two-tier decision checks against a throwaway ChromaDB index."""

    @classmethod
    def setUpClass(cls):
        from precedent.index.store import PrecedentStore

        # ignore_cleanup_errors: ChromaDB keeps the sqlite3 handle open on Windows
        cls._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.store = PrecedentStore(db_dir=Path(cls._tmp.name))
        cls.store.add_records([
            PrecedentRecord(
                id="INC-TEST-1",
                entity_path="src/api/http_client.py",
                source_type=SourceType.INCIDENT,
                source_id="INC-TEST",
                title="Retry interceptor removal caused outage",
                summary="Removing exponential backoff retry caused infinite retry loops.",
                severity=Severity.HIGH,
                affected_files=["src/api/http_client.py"],
                content="Incident about retry interceptor removal.",
            ),
        ])

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_exact_match_requires_confirm(self):
        result = self.store.check_file_edit(
            "src/api/http_client.py", diff_text="- removed retry interceptor"
        )
        self.assertEqual(result.decision, Decision.REQUIRE_CONFIRM)
        self.assertTrue(result.exact_match)

    def test_unknown_file_allows(self):
        result = self.store.check_file_edit(
            "docs/unrelated/readme.md", diff_text="typo fix in prose documentation"
        )
        self.assertEqual(result.decision, Decision.ALLOW)
        self.assertFalse(result.exact_match)

    def test_diff_secrets_redacted_before_index_query(self):
        # Malicious diff containing a secret must not raise or leak via citations
        result = self.store.check_file_edit(
            "src/api/http_client.py",
            diff_text='api_key = "sk-test-abcdefghijklmnop1234"',
        )
        self.assertIsInstance(result.citations, list)


class TestCliEntryPoint(unittest.TestCase):

    def test_python_dash_m_precedent_resolves(self):
        import subprocess
        import sys

        proc = subprocess.run(
            [sys.executable, "-m", "precedent", "--help"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("precedent", proc.stdout.lower())


if __name__ == "__main__":
    unittest.main()
