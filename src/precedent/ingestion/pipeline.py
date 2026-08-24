from pathlib import Path
from typing import List
from precedent.config import Config
from precedent.models import PrecedentRecord
from precedent.ingestion.incident_parser import parse_incident_directory, incident_to_records
from precedent.ingestion.adr_parser import parse_adr_directory, adr_to_records
from precedent.ingestion.git_parser import parse_git_history


def run_ingestion_pipeline(config: Config, repo_root: Path = Path(".")) -> List[PrecedentRecord]:
    """Orchestrate ingestion across incidents, ADRs, and Git commits."""
    all_records: List[PrecedentRecord] = []

    # 1. Ingest Incidents
    inc_dir = repo_root / config.incident_dir
    incidents = parse_incident_directory(inc_dir)
    for inc in incidents:
        all_records.extend(incident_to_records(inc))

    # 2. Ingest ADRs
    adr_dir = repo_root / config.adr_dir
    adrs = parse_adr_directory(adr_dir)
    for adr in adrs:
        all_records.extend(adr_to_records(adr))

    # 3. Ingest Git Commits
    git_records = parse_git_history(repo_root)
    all_records.extend(git_records)

    return all_records
