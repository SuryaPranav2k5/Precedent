# Precedent — Product Requirements Document

**Status:** Draft v0.1
**Owner:** solo developer / single-founder project
**Date:** 2026-08-04
**Working name:** "Precedent" (placeholder — rename freely)

---

## 1. Problem statement

AI coding agents (Claude Code, Cursor, Copilot, and similar) now routinely edit production
codebases with no awareness of *why* a piece of code looks the way it does. When that code
exists because of a past incident, a rejected alternative, or an explicit architectural
decision, the agent can silently reintroduce a bug that was already paid for once — sometimes
expensively. Existing mitigations are either generic (unstructured agent "memory"), narrowly
scoped (security-only guardrails), or manual discipline (developers writing ADRs consistently,
which they don't).

**Precedent** is an MCP server backed by a retrieval index that gives coding agents grounded,
citable answers to "has this broken before, and why does it look like this?" *before* they
make a change — not a lint pass after the fact.

---

## 2. Goals (v1 / MVP)

- G1: Detect when an agent is about to modify code linked to a past incident or a documented
  architectural decision, and surface that context to the agent mid-task.
- G2: Every flagged response cites its source (incident ID, ADR file, commit) — no
  unattributed claims.
- G3: Installable by a single developer on a single repo in under 30 minutes.
- G4: Built entirely on free / open-source components for the MVP; no paid infrastructure
  required to run a pilot.
- G5: Works with at least one AI coding agent that speaks MCP (Claude Code first).

## 3. Non-goals (explicitly out of scope for v1)

- NG1: Not a general-purpose "AI agent memory" product (conversation recall, task history).
- NG2: Not a security/vulnerability scanner (that's Heeler's lane — don't rebuild it).
- NG3: Not a full incident-management or ADR-authoring tool — Precedent *consumes* incidents
  and ADRs, it doesn't replace the tools that create them.
- NG4: No multi-repo / org-wide rollup dashboard in v1 — single-repo scope only.
- NG5: No auto-fix or auto-generated ADRs in v1 — Precedent informs, it doesn't decide.

---

## 4. Target user & buyer

- **Primary user:** a developer or platform engineer whose team already uses an AI coding
  agent and has been burned at least once by a regression in code with undocumented history.
- **Buyer (later, not v1):** engineering leads / platform teams at mid-size+ orgs running
  agentic coding at scale, particularly in regulated or incident-sensitive domains (payments,
  infra, healthcare) where a self-hosted, data-never-leaves-premises story matters.
- v1 is built for **one persona only**: a solo/small-team developer installing this on their
  own repo. Don't design for the enterprise buyer yet — design for the person who will actually
  use it first.

---

## 5. User stories

- As a developer, when my AI agent is about to edit a file, I want it to know if that file has
  a linked incident, so the agent doesn't reintroduce a bug I've already paid for.
- As a developer, I want to see *why* an edit was flagged (which incident, which ADR, which
  commit) so I can decide whether to override it, not just get told "no."
- As a platform engineer, I want to point Precedent at our GitHub repo, our incident tool, and
  our `/docs/adr` folder, and have it build the index without hand-tagging every file.
- As a team, I want a way to know when our codebase has drifted from what our ADRs say, so the
  documentation doesn't quietly become fiction.

---

## 6. Functional requirements

### FR1 — Ingestion pipeline
- FR1.1: Pull git history (commits, diffs, blame, PR/issue discussion) from a GitHub repo via
  the GitHub API.
- FR1.2: Ingest incident postmortems from a local folder of self-authored files (markdown or
  JSON), one file per incident, with fields: title, date, root_cause, affected_files, severity.
  No live incident-tool integration in v1 — that's a v2 connector once the format is proven.
- FR1.3: Ingest ADRs from a configurable markdown folder in the repo.
- FR1.4: Re-index incrementally on new commits/incidents/ADRs (not full re-ingest every time).
- FR1.5: Every ingested chunk must retain: source type, source ID, file path(s)/function(s) it
  relates to, and a link back to the original artifact.
- FR1.6: File-to-incident linking in v1 is **manual** — the author of each incident file lists
  the affected file paths directly in that file (`affected_files:` field). The ingestion code
  must be structured so a future automatic linker (e.g. inferring affected files from the
  commit that fixed the incident) can be swapped in later without changing the index schema.

### FR2 — Why-index
- FR2.1: Store embeddings + metadata in a vector store, queryable by file path, function name,
  or free-text.
- FR2.2: Metadata schema (minimum): `entity_path`, `source_type` (incident | adr | commit),
  `source_id`, `severity` (if incident), `summary`, `last_verified_at`.
- FR2.3: Retrieval must return the source citation alongside any match — no answer without an
  attributable source.

### FR3 — MCP guardrail server
- FR3.1: Expose a `check_before_edit(file_path, diff)` tool that returns one of
  `ALLOW / REQUIRE_CONFIRM / BLOCK` plus the supporting context (if any).
- FR3.2: Expose a `search_precedent(query)` tool for the agent (or developer) to ask
  free-text questions ("why does auth.py handle retries this way?").
- FR3.3: p95 response latency under ~2 seconds so it doesn't stall the agent's flow.
- FR3.4: Every REQUIRE_CONFIRM / BLOCK response is logged with timestamp, file, rationale, and
  source citation — this log is the audit trail.

### FR4 — Drift detection
- FR4.1: Scheduled job compares the current codebase state against what each ADR claims, and
  flags divergence.
- FR4.2: Output is a report (not an automatic action) — a human decides whether to update the
  code or update the ADR.

### FR5 — Configuration
- FR5.1: Per-repo config file specifying: GitHub repo, incident webhook endpoint, ADR folder
  path, and default policy (fail-open vs fail-closed — see open questions).
- FR5.2: No hardcoded credentials — config references environment variables / secrets.

---

## 7. Non-functional requirements

- **NFR1 — Cost:** MVP must run entirely on free-tier or self-hosted open-source components
  (vector store, embeddings, MCP SDK). The LLM used to summarize a match into a natural-language
  explanation must be configurable between: (a) Google Gemini Flash free API tier (no credit
  card, ongoing free quota, not just trial credits), or (b) a local Ollama model, fully offline.
  Anthropic's Claude API is **not** used for this — it has no ongoing free tier. Provider choice
  is a config setting, not hardcoded, so it can move to Ollama later without a rewrite.
- **NFR2 — Privacy/data residency:** no code or incident data leaves the user's infrastructure
  unless they explicitly opt into a hosted mode. This is a core value prop, not an afterthought.
- **NFR3 — Reliability:** the guardrail server must never become a hard dependency that blocks
  all development if it's down (see open question on fail-open/fail-closed default).
- **NFR4 — Auditability:** every block/warn decision must be traceable to a specific source
  artifact, retrievable later.
- **NFR5 — Setup time:** a new user should get from "clone repo" to "first flagged edit" in
  under 30 minutes, with no manual tagging of files required.

---

## 8. MVP scope vs. later phases

| Included in v1 (MVP) | Deferred to v2+ |
|---|---|
| Single GitHub repo | Multi-repo / org-wide index |
| Generic incident webhook ingestion | Native integrations (PagerDuty, Rootly, incident.io, Jira) |
| Markdown ADR ingestion | ADR authoring assistance / auto-drafting |
| Claude Code as the tested agent | Cursor, Copilot, other MCP clients |
| CLI/config-file setup | Hosted dashboard, org admin UI |
| Drift report (manual review) | Auto-suggested ADR or code updates |

---

## 9. Success metrics (for the pilot, not vanity metrics)

- At least one real instance, during a design-partner pilot, where Precedent flags an edit that
  a developer confirms *would* have reintroduced a past problem.
- Retrieval precision on a hand-built eval set (you write ~20 "should trigger" and ~20
  "should not trigger" test cases before calling retrieval "good enough").
- Setup-to-first-flag time under 30 minutes for a new pilot user.
- False-positive rate low enough that developers don't start ignoring or disabling the tool
  (this is the metric most likely to kill adoption if ignored).

---

## 10. Decisions (resolved 2026-08-09)

1. **Fail behavior:** neither pure fail-open nor fail-closed. Default policy is **ASK** — if the
   guardrail can't respond, the calling agent reports the failure to the developer in chat and
   waits for a human decision to proceed or not. If the guardrail *is* up but uncertain, it uses
   MCP's elicitation feature to ask the developer directly before finishing the check.
2. **Incident source:** self-authored files (v1 has no live incident-tool integration). The
   developer writes realistic incident files by hand in `/incidents/`, one file per incident.
3. **Model provider:** free only. Configurable between Google Gemini Flash (free API tier) and
   local Ollama. Claude API excluded from v1 due to no ongoing free tier.
4. **Incident-to-code linking:** minimal (manual) approach ships in v1 — authors tag affected
   files directly. Ingestion code is structured to support an automatic linker as a later,
   separate addition, not built now.

## 11. Key risks

- Retrieval quality is the entire product — a wrong or missed citation is worse than no tool at
  all, because it erodes trust fast.
- Adjacent tools (e.g. security-focused MCP guardrails) are one scope-expansion away from
  building this exact feature.
- Data staleness: an index that isn't kept current becomes actively misleading.
