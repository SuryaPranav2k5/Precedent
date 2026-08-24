import json
import re
from pathlib import Path
from typing import List, Dict, Any, Tuple
import yaml
from precedent.models import Incident, Severity, PrecedentRecord, SourceType


def extract_frontmatter(content: str) -> Tuple[Dict[str, Any], str]:
    """Extract YAML frontmatter between --- blocks if present, or parse JSON header."""
    content = content.strip()
    if content.startswith("---"):
        parts = re.split(r"^---\s*$", content, flags=re.MULTILINE)
        if len(parts) >= 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
                body = "---".join(parts[2:]).strip()
                return meta, body
            except yaml.YAMLError:
                pass

    if content.startswith("{"):
        # Attempt JSON parse up to first closing brace or blank line
        try:
            meta = json.loads(content)
            return meta, ""
        except json.JSONDecodeError:
            pass

    # Default fallback: extract key fields via regex headers
    meta = {}
    title_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if title_match:
        meta["title"] = title_match.group(1).strip()
    
    return meta, content


def parse_incident_file(file_path: Path) -> Incident:
    """Parse a single incident postmortem file (.md or .json)."""
    with open(file_path, "r", encoding="utf-8") as f:
        text = f.read()

    file_id = file_path.stem

    if file_path.suffix == ".json":
        data = json.loads(text)
        return Incident(
            id=data.get("id", file_id),
            title=data.get("title", file_id),
            date=data.get("date"),
            root_cause=data.get("root_cause", ""),
            affected_files=data.get("affected_files", []),
            severity=Severity(data.get("severity", "medium").lower()),
            summary=data.get("summary", data.get("root_cause", "")),
            content=text,
        )

    meta, body = extract_frontmatter(text)

    # Resolve severity
    sev_str = str(meta.get("severity", "medium")).lower()
    try:
        severity = Severity(sev_str)
    except ValueError:
        severity = Severity.MEDIUM

    affected = meta.get("affected_files", [])
    if isinstance(affected, str):
        affected = [f.strip() for f in affected.split(",")]

    root_cause = meta.get("root_cause", meta.get("summary", body[:200]))

    return Incident(
        id=meta.get("id", file_id),
        title=meta.get("title", file_id),
        date=str(meta.get("date")) if meta.get("date") else None,
        root_cause=root_cause,
        affected_files=affected,
        severity=severity,
        summary=meta.get("summary", root_cause),
        content=body or text,
    )


def parse_incident_directory(directory_path: Path) -> List[Incident]:
    """Scan a directory for all .md and .json incident files."""
    incidents = []
    if not directory_path.exists():
        return incidents

    for p in sorted(directory_path.glob("*")):
        if p.suffix.lower() in [".md", ".json"]:
            try:
                incidents.append(parse_incident_file(p))
            except Exception as e:
                print(f"Warning: Failed to parse incident file {p}: {e}")
    return incidents


def incident_to_records(incident: Incident) -> List[PrecedentRecord]:
    """Convert an Incident into PrecedentRecord items for vector indexing."""
    records = []

    # If explicit affected_files exist, create an entry for each path
    for filepath in incident.affected_files:
        norm_path = filepath.replace("\\", "/").strip().lstrip("./")
        records.append(
            PrecedentRecord(
                id=f"incident_{incident.id}_{norm_path}",
                entity_path=norm_path,
                source_type=SourceType.INCIDENT,
                source_id=incident.id,
                title=incident.title,
                summary=incident.summary,
                root_cause=incident.root_cause,
                severity=incident.severity,
                affected_files=incident.affected_files,
                last_verified_at=incident.date,
                content=f"Incident {incident.id}: {incident.title}\nAffected File: {norm_path}\nSeverity: {incident.severity.value}\nRoot Cause: {incident.root_cause}\nSummary: {incident.summary}\n\nFull Details:\n{incident.content}",
            )
        )

    # General record for overall semantic query match
    records.append(
        PrecedentRecord(
            id=f"incident_{incident.id}_general",
            entity_path="*",
            source_type=SourceType.INCIDENT,
            source_id=incident.id,
            title=incident.title,
            summary=incident.summary,
            root_cause=incident.root_cause,
            severity=incident.severity,
            affected_files=incident.affected_files,
            last_verified_at=incident.date,
            content=f"Incident {incident.id}: {incident.title}\nAffected Files: {', '.join(incident.affected_files)}\nSeverity: {incident.severity.value}\nRoot Cause: {incident.root_cause}\nSummary: {incident.summary}\n\nFull Details:\n{incident.content}",
        )
    )

    return records
