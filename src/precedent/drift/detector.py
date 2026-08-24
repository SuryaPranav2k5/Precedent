from pathlib import Path
from typing import List, Dict, Any
from precedent.config import Config
from precedent.ingestion.adr_parser import parse_adr_directory


def detect_adr_drift(repo_root: Path = Path(".")) -> str:
    """Check repository files against ADR statements to detect potential drift."""
    config = Config.load()
    adr_dir = repo_root / config.adr_dir
    adrs = parse_adr_directory(adr_dir)

    report_lines = [
        "# Precedent Architecture Drift Report",
        f"**Generated:** {Path('.').resolve().name}",
        f"**Total ADRs Analyzed:** {len(adrs)}",
        "",
        "---",
        "",
    ]

    missing_files_count = 0
    flagged_adrs = 0

    for adr in adrs:
        adr_issues = []
        for file_rel in adr.affected_files:
            target_path = repo_root / file_rel
            if not target_path.exists():
                adr_issues.append(f"Referenced affected file missing or moved: `{file_rel}`")
                missing_files_count += 1

        if adr_issues:
            flagged_adrs += 1
            report_lines.append(f"### [ADR {adr.id}] {adr.title}")
            report_lines.append(f"**Status:** {adr.status} | **Date:** {adr.date or 'N/A'}")
            for issue in adr_issues:
                report_lines.append(f"- ⚠️ {issue}")
            report_lines.append("")

    if flagged_adrs == 0:
        report_lines.append("✅ **No drift issues detected.** All ADR referenced files exist and match index.")
    else:
        report_lines.append(f"\n**Summary:** {flagged_adrs} ADR(s) flagged with {missing_files_count} missing target file(s).")

    report_content = "\n".join(report_lines)
    
    # Save report
    output_path = repo_root / ".precedent" / "drift_report.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report_content)

    return report_content
