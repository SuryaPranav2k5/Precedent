import re
from pathlib import Path
from typing import List, Tuple, Dict, Any
from precedent.models import ADR, PrecedentRecord, SourceType
from precedent.ingestion.incident_parser import extract_frontmatter


def _extract_body_affected_files(body: str) -> List[str]:
    """Extract affected file paths from a Markdown body 'Affected Files:' list section."""
    files: List[str] = []
    section_match = re.search(
        r"^\s*Affected\s+Files?:\s*$\n((?:^[ \t]*[-*][ \t]+.+$\n?)*)",
        body,
        re.IGNORECASE | re.MULTILINE,
    )
    if not section_match:
        return files

    for line in section_match.group(1).splitlines():
        item = re.match(r"^[ \t]*[-*][ \t]+`?([^`\n]+)`?\s*$", line.strip())
        if not item:
            continue
        candidate = item.group(1).strip()
        if candidate and ("/" in candidate or "." in candidate):
            files.append(candidate)
    return files


def parse_adr_file(file_path: Path) -> ADR:
    """Parse a single Markdown Architectural Decision Record (ADR)."""
    with open(file_path, "r", encoding="utf-8") as f:
        text = f.read()

    file_id = file_path.stem
    meta, body = extract_frontmatter(text)

    # Extract title from H1 if missing in frontmatter
    title = meta.get("title")
    if not title:
        title_match = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
        title = title_match.group(1).strip() if title_match else file_id

    # Extract Status
    status = meta.get("status")
    if not status:
        status_match = re.search(r"##\s*Status\s*\n+([^\n#]+)", body, re.IGNORECASE)
        status = status_match.group(1).strip() if status_match else "Accepted"

    # Extract Context & Decision section
    decision = meta.get("decision", "")
    if not decision:
        dec_match = re.search(r"##\s*(?:Context and )?Decision[s]?\s*\n+(.*?)(?=\n##|\Z)", body, re.IGNORECASE | re.DOTALL)
        decision = dec_match.group(1).strip() if dec_match else body[:300]

    # Extract Consequences
    consequences = meta.get("consequences")
    if not consequences:
        cons_match = re.search(r"##\s*Consequences\s*\n+(.*?)(?=\n##|\Z)", body, re.IGNORECASE | re.DOTALL)
        consequences = cons_match.group(1).strip() if cons_match else ""

    affected = meta.get("affected_files", [])
    if isinstance(affected, str):
        affected = [f.strip() for f in affected.split(",")]
    if not affected:
        affected = _extract_body_affected_files(body)

    return ADR(
        id=str(meta.get("id", file_id)),
        title=title,
        status=status,
        date=str(meta.get("date")) if meta.get("date") else None,
        decision=decision,
        consequences=consequences,
        affected_files=affected,
        content=body or text,
    )


def parse_adr_directory(directory_path: Path) -> List[ADR]:
    """Scan a directory for all .md ADR files."""
    adrs = []
    if not directory_path.exists():
        return adrs

    for p in sorted(directory_path.glob("*.md")):
        try:
            adrs.append(parse_adr_file(p))
        except Exception as e:
            print(f"Warning: Failed to parse ADR file {p}: {e}")
    return adrs


def adr_to_records(adr: ADR) -> List[PrecedentRecord]:
    """Convert an ADR into PrecedentRecord items for vector indexing."""
    records = []

    # Record per affected file
    for filepath in adr.affected_files:
        norm_path = filepath.replace("\\", "/").strip().lstrip("./")
        records.append(
            PrecedentRecord(
                id=f"adr_{adr.id}_{norm_path}",
                entity_path=norm_path,
                source_type=SourceType.ADR,
                source_id=adr.id,
                title=adr.title,
                summary=f"ADR {adr.id}: {adr.title} (Status: {adr.status})\nDecision: {adr.decision[:200]}",
                root_cause=None,
                severity=None,
                affected_files=adr.affected_files,
                last_verified_at=adr.date,
                content=f"Architectural Decision Record {adr.id}: {adr.title}\nStatus: {adr.status}\nAffected File: {norm_path}\n\nDecision:\n{adr.decision}\n\nConsequences:\n{adr.consequences}\n\nFull Record:\n{adr.content}",
            )
        )

    # General record
    records.append(
        PrecedentRecord(
            id=f"adr_{adr.id}_general",
            entity_path="*",
            source_type=SourceType.ADR,
            source_id=adr.id,
            title=adr.title,
            summary=f"ADR {adr.id}: {adr.title} (Status: {adr.status})\nDecision: {adr.decision[:200]}",
            root_cause=None,
            severity=None,
            affected_files=adr.affected_files,
            last_verified_at=adr.date,
            content=f"Architectural Decision Record {adr.id}: {adr.title}\nStatus: {adr.status}\nAffected Files: {', '.join(adr.affected_files)}\n\nDecision:\n{adr.decision}\n\nConsequences:\n{adr.consequences}\n\nFull Record:\n{adr.content}",
        )
    )

    return records
