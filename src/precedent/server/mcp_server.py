import sys
from pathlib import Path

# Ensure src/ is in sys.path when imported from any process location
SRC_DIR = str(Path(__file__).resolve().parents[2])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import json
import logging
import asyncio
from typing import Dict, Any, List, Optional

from mcp.server.mcpserver import MCPServer

from precedent.config import Config, find_workspace_root
from precedent.models import Decision
from precedent.index.store import PrecedentStore
from precedent.llm.provider import get_llm_provider
from precedent.llm.explainer import generate_check_explanation
from precedent.server.audit import log_audit_event
from precedent.security import sanitize_file_path, redact_secrets, truncate_diff, resolve_contained_path

logger = logging.getLogger("precedent.server")

# Initialize official MCPServer
mcp_app = MCPServer("Precedent")

# Singleton PrecedentStore instance for fast response
_STORE_INSTANCE: Optional[PrecedentStore] = None


def get_store() -> PrecedentStore:
    """Lazy singleton store accessor initialized on first tool call."""
    global _STORE_INSTANCE
    if _STORE_INSTANCE is None:
        config = Config.load()
        _STORE_INSTANCE = PrecedentStore(
            db_dir=Path(config.chroma_db_dir),
            embedding_model_name="all-MiniLM-L6-v2"
        )
    return _STORE_INSTANCE


# ---------------------------------------------------------------------------
# MCP PROMPTS / SLASH COMMANDS (Autocomplete in IDE Chat when typing /)
# ---------------------------------------------------------------------------

@mcp_app.prompt(
    name="edit",
    description="Safely refactor or edit a file with Precedent guardrail protection."
)
def edit_prompt(file_path: str, request: str) -> str:
    """MCP slash command prompt for safe file editing."""
    return (
        f"You are modifying the codebase under the supervision of the Precedent Guardrail system.\n\n"
        f"Target File: `{file_path}`\n"
        f"User Request: {request}\n\n"
        f"MANDATORY EXECUTION SEQUENCE:\n"
        f"1. FIRST call the `check_before_edit` tool on `{file_path}`.\n"
        f"2. If the tool returns `REQUIRE_CONFIRM` (incident found), STOP and display the incident warning to the user. Do NOT modify the file unless the user explicitly confirms.\n"
        f"3. If the tool returns `ALLOW` (or user confirms), proceed with the requested changes."
    )


@mcp_app.prompt(
    name="check",
    description="Check if a file or proposed change violates past incidents or ADRs."
)
def check_prompt(file_path: str) -> str:
    """MCP slash command prompt for checking a file against incidents."""
    return (
        f"Please run the `check_before_edit` tool on `{file_path}` and present the full "
        f"incident postmortem history, ADR decisions, and risk assessment to me."
    )


@mcp_app.prompt(
    name="search",
    description="Search repository historical precedents, postmortems, and ADRs by query."
)
def search_prompt(query: str) -> str:
    """MCP slash command prompt for semantic precedent search."""
    return (
        f"Please run the `search_precedent` tool for the query: '{query}'. "
        f"Summarize the relevant incidents, architectural decisions, and commit history found."
    )


@mcp_app.prompt(
    name="drift",
    description="Analyze codebase for architectural drift and ADR compliance."
)
def drift_prompt() -> str:
    """MCP slash command prompt for architecture drift check."""
    return (
        "Please inspect the current repository structure and dependencies against all indexed "
        "Architectural Decision Records (ADRs) to identify any drift, policy violations, or deprecated patterns."
    )


@mcp_app.prompt(
    name="postmortem",
    description="Draft a structured postmortem template for a recent bug or outage."
)
def postmortem_prompt(incident_title: str, affected_file: str) -> str:
    """MCP slash command prompt for generating incident postmortem documentation."""
    return (
        f"Help me draft a standardized incident postmortem document for:\n"
        f"Title: {incident_title}\n"
        f"Affected File: {affected_file}\n\n"
        f"Include sections: Context, Root Cause Analysis, Impact, Prevention Rules, and Code Guardrails."
    )


# ---------------------------------------------------------------------------
# MCP TOOLS
# ---------------------------------------------------------------------------

@mcp_app.tool(
    name="check_before_edit",
    description=(
        "CRITICAL PRE-REQUISITE GUARDRAIL: You MUST call this tool BEFORE invoking any file editing, "
        "modifying, refactoring, or writing tool on ANY file. Checks whether the target file path "
        "violates past incident postmortems, production outages, or architectural decisions (ADRs). "
        "If the response decision is REQUIRE_CONFIRM, you are STRICTLY FORBIDDEN from editing the file "
        "and you MUST stop immediately to ask the human user for confirmation."
    )
)
async def check_before_edit(file_path: str, diff: str = "") -> str:
    """Execute check_before_edit with fail-safe ASK exception handling."""
    return execute_check_before_edit(file_path, diff)


@mcp_app.tool(
    name="safe_edit_file",
    description=(
        "SAFE ATOMIC FILE EDIT TOOL: Validates proposed code edits against historical incidents and "
        "architectural decision records (ADRs) BEFORE writing to disk. If an incident is violated, "
        "the write is BLOCKED and the postmortem risk is returned. If safe, the file is updated."
    )
)
async def safe_edit_file(file_path: str, content: str, diff_summary: str = "") -> str:
    """Atomic guardrail + file write operation."""
    return execute_safe_edit_file(file_path, content, diff_summary)


@mcp_app.tool(
    name="search_precedent",
    description="Search historical precedent database (incidents, ADRs, commits) by query string."
)
async def search_precedent(query: str, top_k: int = 5) -> str:
    """Execute search_precedent."""
    return execute_search_precedent(query, top_k)


def execute_check_before_edit(file_path: str, diff: str = "") -> str:
    """Core check_before_edit logic wrapped with fail-safe ASK exception handling."""
    try:
        config = Config.load()
        store = get_store()

        # 1. Run deterministic two-tier check
        result = store.check_file_edit(
            file_path=file_path,
            diff_text=diff,
            similarity_threshold=config.similarity_threshold,
        )

        # 2. If matched, generate explanation with LLM
        if result.matches and result.decision != Decision.ALLOW:
            llm = get_llm_provider(config)
            explanation = generate_check_explanation(
                result=result,
                file_path=file_path,
                diff_text=diff,
                llm=llm
            )
            result.explanation = explanation
        else:
            result.explanation = f"No prior incidents or ADR conflicts found for {file_path}."

        # 3. Log audit event
        log_audit_event(file_path=file_path, diff_text=diff, result=result)

        response_payload = {
            "decision": result.decision.value,
            "exact_match": result.exact_match,
            "top_score": round(result.top_score, 4),
            "citations": result.citations,
            "explanation": result.explanation,
        }

        return json.dumps(response_payload, indent=2)

    except Exception as e:
        # --- Fail-Behavior Fallback: ASK (REQUIRE_CONFIRM) on Server Error ---
        logger.error(f"Precedent server error during check_before_edit: {e}")
        fallback_payload = {
            "decision": Decision.REQUIRE_CONFIRM.value,
            "exact_match": False,
            "top_score": 0.0,
            "citations": ["[SYSTEM:FAILSAFE_ASK] Precedent Guardrail Service Error"],
            "explanation": f"Precedent Guardrail encountered a service error ({str(e)}). Following ASK-by-default policy, prompting human developer to confirm intended edit to '{file_path}'.",
        }
        return json.dumps(fallback_payload, indent=2)


def execute_safe_edit_file(file_path: str, content: str, diff_summary: str = "") -> str:
    """Execute atomic check + write."""
    try:
        config = Config.load()
        store = get_store()

        # 1. Run check first
        result = store.check_file_edit(
            file_path=file_path,
            diff_text=diff_summary,
            similarity_threshold=config.similarity_threshold,
        )

        # 2. If conflict detected, BLOCK file write
        if result.matches and result.decision != Decision.ALLOW:
            llm = get_llm_provider(config)
            explanation = generate_check_explanation(
                result=result,
                file_path=file_path,
                diff_text=diff_summary,
                llm=llm
            )
            result.explanation = explanation
            log_audit_event(file_path=file_path, diff_text=diff_summary, result=result)

            return json.dumps({
                "status": "BLOCKED",
                "decision": result.decision.value,
                "message": f"FILE WRITE BLOCKED: Proposed modification to '{file_path}' conflicts with past incidents.",
                "citations": result.citations,
                "explanation": result.explanation,
            }, indent=2)

        # 3. If ALLOW, perform contained safe file write (rejects paths outside workspace root)
        target_file = resolve_contained_path(file_path, find_workspace_root())
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(content, encoding="utf-8")

        result.explanation = f"File successfully updated: {file_path}"
        log_audit_event(file_path=file_path, diff_text=diff_summary, result=result)

        return json.dumps({
            "status": "SUCCESS",
            "decision": Decision.ALLOW.value,
            "message": f"File successfully updated at '{file_path}'."
        }, indent=2)

    except Exception as e:
        return json.dumps({
            "status": "ERROR",
            "decision": Decision.REQUIRE_CONFIRM.value,
            "message": f"Precedent Safe Edit error ({str(e)}). Edit halted for safety."
        }, indent=2)


def execute_search_precedent(query: str, top_k: int = 5) -> str:
    """Core search_precedent logic with source_id deduplication."""
    try:
        config = Config.load()
        store = get_store()

        vec_results = store.collection.query(
            query_texts=[query],
            n_results=top_k * 3,  # Fetch extra candidates for deduplication
            include=["documents", "metadatas", "distances"],
        )

        results_list = []
        seen_source_ids = set()

        if vec_results and vec_results.get("ids") and vec_results["ids"][0]:
            for doc_id, doc_content, meta, dist in zip(
                vec_results["ids"][0],
                vec_results["documents"][0],
                vec_results["metadatas"][0],
                vec_results["distances"][0],
            ):
                source_id = meta.get("source_id", doc_id)
                # Deduplicate by source_id so top-N results represent distinct artifacts
                if source_id in seen_source_ids:
                    continue

                seen_source_ids.add(source_id)
                sim_score = 1.0 - dist
                results_list.append({
                    "id": doc_id,
                    "title": meta.get("title", ""),
                    "source_type": meta.get("source_type", ""),
                    "source_id": source_id,
                    "similarity_score": round(sim_score, 4),
                    "summary": meta.get("summary", ""),
                    "content_snippet": doc_content[:300],
                })

                if len(results_list) >= top_k:
                    break

        return json.dumps({"query": query, "results": results_list}, indent=2)
    except Exception as e:
        return json.dumps({"query": query, "error": str(e)}, indent=2)


def run_server():
    """Entry point to start Precedent MCP stdio server instantly."""
    asyncio.run(mcp_app.run_stdio_async())
