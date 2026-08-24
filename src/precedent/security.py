import re
from pathlib import Path

# Common patterns for sensitive secrets (API keys, JWTs, private tokens, passwords)
SECRET_PATTERNS = [
    # Generic API Keys / Tokens (e.g. sk_live_..., ghp_..., AIzaSy...)
    (re.compile(r'(?i)(api[_-]?key|secret|token|password|auth|bearer)\s*[:=]\s*["\']?([a-zA-Z0-9_\-\.]{16,})["\']?'), r'\1="[REDACTED_SECRET]"'),
    # GitHub Tokens
    (re.compile(r'gh[pousr]_[A-Za-z0-9_]{36,255}'), '[REDACTED_GITHUB_TOKEN]'),
    # OpenAI / Anthropic / Gemini API Keys
    (re.compile(r'sk-[a-zA-Z0-9]{32,}'), '[REDACTED_API_KEY]'),
    (re.compile(r'AIzaSy[A-Za-z0-9_\-]{33}'), '[REDACTED_GOOGLE_API_KEY]'),
    # JWT Tokens (3 base64 segments)
    (re.compile(r'eyJ[a-zA-Z0-9_\-]+\.eyJ[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+'), '[REDACTED_JWT_TOKEN]'),
]


def sanitize_file_path(file_path: str) -> str:
    """Normalize file path and neutralize path traversal attempts (e.g. ../../)."""
    if not file_path:
        return ""
    # Strip null bytes and non-printable chars
    clean_path = file_path.replace("\x00", "").strip()
    # Normalize slashes and clean relative jumps
    norm = clean_path.replace("\\", "/")
    # Prevent path traversal outside project root
    parts = []
    for part in norm.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def resolve_contained_path(file_path: str, workspace_root: Path) -> Path:
    """Resolve a file path against the workspace root and guarantee containment.

    Raises ValueError if the resolved path escapes the workspace root
    (absolute paths, traversal, or symlink escape). Returns an absolute Path.
    """
    root = workspace_root.resolve()
    candidate = Path(sanitize_file_path(file_path))
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ValueError(f"Path escapes workspace root and was rejected: {file_path}")
    return resolved


def redact_secrets(text: str) -> str:
    """Mask high-entropy secrets and credential tokens to prevent leakage in logs/LLMs."""
    if not text:
        return ""
    redacted = text
    for pattern, replacement in SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def truncate_diff(diff_text: str, max_chars: int = 4000) -> str:
    """Truncate oversized diffs to protect memory and LLM context limits."""
    if not diff_text:
        return ""
    if len(diff_text) <= max_chars:
        return diff_text
    return diff_text[:max_chars] + f"\n... [Diff truncated to {max_chars} characters for security & performance]"
