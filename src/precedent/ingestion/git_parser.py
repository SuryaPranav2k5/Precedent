from pathlib import Path
from typing import List, Optional
import git

from precedent.models import PrecedentRecord, SourceType, Severity


def parse_git_history(repo_path: Path = Path("."), max_commits: int = 50) -> List[PrecedentRecord]:
    """Parse recent git commits to extract historical decision context & fixes."""
    records = []
    try:
        repo = git.Repo(repo_path, search_parent_directories=True)
    except Exception as e:
        print(f"Warning: Not a git repository or git error: {e}")
        return records

    try:
        commits = list(repo.iter_commits(max_count=max_commits))
    except Exception as e:
        print(f"Warning: Could not fetch git commits: {e}")
        return records

    for commit in commits:
        msg = commit.message.strip()
        # Look for commits that represent fixes, reverts, or decision rationale
        is_fix_or_revert = any(
            kw in msg.lower() for kw in ["fix", "revert", "bug", "issue", "incident", "breaking", "refactor", "adr"]
        )
        if not is_fix_or_revert:
            continue

        try:
            stats = commit.stats.files
            changed_files = list(stats.keys())
        except Exception:
            changed_files = []

        summary_line = msg.splitlines()[0] if msg else ""

        for file_path in changed_files:
            norm_path = file_path.replace("\\", "/").strip().lstrip("./")
            records.append(
                PrecedentRecord(
                    id=f"commit_{commit.hexsha[:8]}_{norm_path}",
                    entity_path=norm_path,
                    source_type=SourceType.COMMIT,
                    source_id=commit.hexsha[:8],
                    title=f"Git Commit {commit.hexsha[:7]}: {summary_line}",
                    summary=f"Author: {commit.author.name} | Date: {commit.committed_datetime.strftime('%Y-%m-%d')}\nMessage: {summary_line}",
                    root_cause=None,
                    severity=Severity.LOW,
                    affected_files=changed_files,
                    last_verified_at=commit.committed_datetime.strftime("%Y-%m-%d"),
                    content=f"Commit: {commit.hexsha}\nAuthor: {commit.author.name} <{commit.author.email}>\nDate: {commit.committed_datetime}\nAffected File: {norm_path}\nMessage:\n{msg}",
                )
            )

    return records
