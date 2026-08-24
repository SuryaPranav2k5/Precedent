# ADR 001: Modular FastMCP Guardrail Architecture

## Status
Accepted

## Date
2026-08-04

## Context and Decision
We decided to build Precedent using Python 3.10+, FastMCP stdio transport, ChromaDB for local vector indexing, and sentence-transformers for offline semantic embeddings.

Affected Files:
- `src/precedent/server/mcp_server.py`
- `src/precedent/index/store.py`
- `auth.py`

## Consequences
- Zero-cost infrastructure running locally on developer workstations.
- Deterministic two-tier matching ensures high confidence and low false-positive rate.
