from precedent.models import CheckResult, Decision
from precedent.llm.provider import BaseLLMProvider
from precedent.security import redact_secrets, truncate_diff


def generate_check_explanation(
    result: CheckResult,
    file_path: str,
    diff_text: str,
    llm: BaseLLMProvider
) -> str:
    """Generate a readable natural-language summary citing matched precedents."""
    if not result.matches or result.decision == Decision.ALLOW:
        return f"No precedent conflicts or prior incidents found for `{file_path}`."

    # Sanitize and redact sensitive credentials from diff before passing to LLM
    safe_diff = truncate_diff(redact_secrets(diff_text))

    # Build context prompt with matched incident/ADR summaries
    context_blocks = []
    for m in result.matches:
        rec = m.record
        match_type = "EXACT FILE MATCH" if m.is_exact_path_match else f"SIMILARITY MATCH (score: {m.score:.2f})"
        block = f"- [{rec.source_type.value.upper()}:{rec.source_id}] {rec.title} ({match_type})\n"
        if rec.root_cause:
            block += f"  Root Cause: {rec.root_cause}\n"
        block += f"  Summary: {rec.summary}\n"
        context_blocks.append(block)

    joined_context = "\n".join(context_blocks)

    prompt = f"""You are Precedent, an AI safety guardrail for codebases.
An AI coding agent is attempting to modify the file `{file_path}`.

Proposed Diff / Context:
{safe_diff or '(No diff provided; checking file path)'}

Matching Past Incidents / ADRs found in repository index:
{joined_context}

The deterministic risk decision is: {result.decision.value}

Write a concise 2-3 sentence warning/explanation to the developer and AI agent explaining:
1. Which past incident/ADR was matched (citing the ID).
2. Why this edit might reintroduce a past bug or violate an architectural decision.
3. What specific precaution or backoff retry policy should be preserved.
Keep it direct, professional, and clear.
"""
    return llm.generate_text(prompt)
