# Precedent 🛡️

**Precedent** is an open-source MCP (Model Context Protocol) guardrail server backed by a local vector retrieval index. It provides AI coding agents (such as Claude Code or Copilot) with grounded, citable context about past incidents, architectural decision records (ADRs), and Git history *before* the agent modifies code — preventing expensive bug reintroductions.

---

## Key Features

- **Mid-Task Guardrail (`check_before_edit`):** Checks proposed file edits and diffs against repository history *before* changes are committed.
- **Deterministic Two-Tier Decision Engine:**
  - **Tier 1 (Exact Entity Path Match):** Matches explicit file references in past incidents/ADRs $\rightarrow$ `REQUIRE_CONFIRM` or `BLOCK`.
  - **Tier 2 (Vector Similarity Search):** Uses ChromaDB + `sentence-transformers` for semantic similarity matches $\rightarrow$ `REQUIRE_CONFIRM` if score $\ge$ threshold.
- **Swappable LLM Explanation Provider:**
  - **Google Gemini Flash API** (Free API Tier via `google-genai` SDK).
  - **Ollama** (100% local & offline models like `llama3.2` or `qwen2.5-coder`).
- **Multi-Source Ingestion:** Ingests self-authored incident postmortems (`/incidents`), Markdown ADRs (`/docs/adr`), and local Git commit history (`GitPython`).
- **Architecture Drift Detection (`precedent drift`):** Flags divergence between current repository files and documented ADR decisions.

---

## Quickstart

### 1. Installation

```bash
# Clone the repository
git clone https://github.com/your-org/precedent.git
cd precedent

# Install in editable mode
pip install -e .
```

### 2. Initialize Precedent in Your Repository

```bash
precedent init
```

This creates a `precedent.toml` configuration file and sample `/incidents` and `/docs/adr` directories.

### 3. Add Incidents & ADRs

#### Sample Incident File (`incidents/INC-001-axios-retry.md`):
```markdown
---
id: INC-001
title: "Axios Request Interceptor Crash on Retry"
date: "2026-08-01"
severity: "high"
affected_files:
  - "auth.py"
  - "src/api/http_client.py"
root_cause: "Removing exponential backoff retry interceptor caused cascading failures under network timeouts."
summary: "Deleting exponential backoff retry in http_client/auth.py caused infinite retry loops and rate limiting during outage."
---
```

### 4. Build the Index

```bash
precedent index
```

---

## Connecting to AI Coding Agents (MCP Setup)

Add Precedent to your MCP client configuration (e.g. `claude_desktop_config.json` or `.mcp/config.json`):

```json
{
  "mcpServers": {
    "precedent": {
      "command": "precedent",
      "args": ["serve"],
      "env": {
        "GEMINI_API_KEY": "YOUR_GEMINI_API_KEY"
      }
    }
  }
}
```

---

## Configuration (`precedent.toml`)

```toml
[precedent]
adr_dir = "docs/adr"
incident_dir = "incidents"
chroma_db_dir = ".precedent/chroma"
llm_provider = "gemini" # Options: "gemini" or "ollama"
gemini_model = "gemini-3.5-flash"
ollama_model = "llama3.2"
ollama_base_url = "http://localhost:11434"
default_policy = "ASK"
similarity_threshold = 0.50
```

---

## CLI Commands

| Command | Description |
|---|---|
| `precedent init` | Creates default `precedent.toml` and sample directories. |
| `precedent index` | Ingests incidents, ADRs, and Git commits into ChromaDB. |
| `precedent serve` | Starts the FastMCP stdio guardrail server. |
| `precedent drift` | Generates `.precedent/drift_report.md` summarizing ADR drift. |

---

## License

MIT License.
