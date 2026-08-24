import json
from datetime import datetime
from pathlib import Path
from typing import Optional
from precedent.models import CheckResult
from precedent.security import redact_secrets, truncate_diff, sanitize_file_path


def log_audit_event(
    file_path: str,
    diff_text: str,
    result: CheckResult,
    audit_log_path: Path = Path(".precedent/audit.log")
) -> None:
    """Log check_before_edit decision and citations to JSONL audit log with secret redaction."""
    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    
    clean_path = sanitize_file_path(file_path)
    safe_diff = truncate_diff(redact_secrets(diff_text), max_chars=1000)

    event = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "file_path": clean_path,
        "decision": result.decision.value,
        "exact_match": result.exact_match,
        "top_score": round(result.top_score, 4),
        "citations": result.citations,
        "explanation": result.explanation,
        "diff_snippet": safe_diff,
    }

    with open(audit_log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")
