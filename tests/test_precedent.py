import unittest
from pathlib import Path
from precedent.models import Incident, Severity, Decision
from precedent.ingestion.incident_parser import parse_incident_file, incident_to_records
from precedent.ingestion.adr_parser import parse_adr_file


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

    def test_parse_adr(self):
        adr_path = Path("docs/adr/ADR-001-architecture-decisions.md")
        if not adr_path.exists():
            self.skipTest("Sample ADR file missing")

        adr = parse_adr_file(adr_path)
        self.assertIn("FastMCP", adr.title)
        self.assertEqual(adr.status, "Accepted")
        self.assertIn("auth.py", adr.affected_files)


if __name__ == "__main__":
    unittest.main()
