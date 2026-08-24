import sys
import json
import subprocess
from pathlib import Path

# Ensure src/ is in sys.path when running cli.py directly from any working directory
SRC_DIR = str(Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import typer
from precedent.config import Config
from precedent.models import Decision
from precedent.ingestion.pipeline import run_ingestion_pipeline
from precedent.index.store import PrecedentStore
from precedent.drift.detector import detect_adr_drift

app = typer.Typer(
    name="precedent",
    help="Precedent — Guardrail server protecting codebases against regressions from past incidents & ADRs."
)


@app.command()
def init():
    """Initialize Precedent configuration, sample directories, and auto-generated MCP config."""
    config_path = Path("precedent.toml")
    if not config_path.exists():
        example_content = """[precedent]
adr_dir = "docs/adr"
incident_dir = "incidents"
chroma_db_dir = ".precedent/chroma"
llm_provider = "gemini" # "gemini" or "ollama"
gemini_model = "gemini-3.5-flash"
ollama_model = "llama3.2"
default_policy = "ASK"
similarity_threshold = 0.50
"""
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(example_content)
        typer.echo(f"Created configuration file: {config_path.resolve()}")

    inc_dir = Path("incidents")
    inc_dir.mkdir(parents=True, exist_ok=True)

    adr_dir = Path("docs/adr")
    adr_dir.mkdir(parents=True, exist_ok=True)

    # Auto-generate .mcp.json for zero-friction IDE setup
    mcp_json_path = Path(".mcp.json")
    if not mcp_json_path.exists():
        mcp_config = {
            "mcpServers": {
                "precedent": {
                    "command": "uvx",
                    "args": ["precedent", "serve"]
                }
            }
        }
        with open(mcp_json_path, "w", encoding="utf-8") as f:
            json.dump(mcp_config, f, indent=2)
        typer.echo(f"Created automatic MCP config: {mcp_json_path.resolve()}")

    typer.echo("Precedent initialized! Add incident files to /incidents and ADRs to /docs/adr, then run `precedent index`.")


@app.command()
def index():
    """Ingest incidents, ADRs, and git commits into local vector store."""
    config = Config.load()
    typer.echo(f"Loading configuration (incidents: '{config.incident_dir}', adrs: '{config.adr_dir}')")
    
    records = run_ingestion_pipeline(config)
    typer.echo(f"Ingested {len(records)} precedent record(s) across incidents, ADRs, and git commits.")

    store = PrecedentStore(db_dir=Path(config.chroma_db_dir))
    count = store.add_records(records)
    typer.echo(f"Successfully indexed {count} record(s) into ChromaDB at {config.chroma_db_dir}.")


@app.command()
def check(file_path: str, diff: str = ""):
    """Run CLI guardrail check on a specific file. Exits with 1 if incident matched, 0 if safe."""
    from precedent.server.mcp_server import execute_check_before_edit
    raw_res = execute_check_before_edit(file_path=file_path, diff=diff)
    res = json.loads(raw_res)

    if res.get("decision") == Decision.REQUIRE_CONFIRM.value:
        typer.secho(f"\n[BLOCKED] Guardrail conflict detected for: {file_path}", fg=typer.colors.RED, bold=True)
        for cit in res.get("citations", []):
            typer.secho(f"  - {cit}", fg=typer.colors.YELLOW)
        typer.echo(f"\nExplanation:\n{res.get('explanation')}\n")
        raise typer.Exit(code=1)
    else:
        typer.secho(f"[SAFE] No precedent conflicts found for: {file_path}", fg=typer.colors.GREEN)
        raise typer.Exit(code=0)


@app.command()
def install_hook():
    """Install universal Git pre-commit hook into .git/hooks/pre-commit."""
    git_dir = Path(".git")
    if not git_dir.exists():
        typer.secho("Error: No .git directory found in current working directory.", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_file = hooks_dir / "pre-commit"

    hook_script = """#!/bin/sh
# Precedent Universal Git Pre-Commit Guardrail Hook

echo "🛡️  Running Precedent Guardrail check on staged files..."

# Get list of staged files
STAGED_FILES=$(git diff --cached --name-only --diff-filter=ACM)

if [ -z "$STAGED_FILES" ]; then
    exit 0
fi

FAILED=0

for FILE in $STAGED_FILES; do
    python -m precedent check "$FILE"
    if [ $? -ne 0 ]; then
        FAILED=1
    fi
done

if [ $FAILED -ne 0 ]; then
    echo ""
    echo "❌ COMMIT REJECTED: One or more staged files violate historical incidents or ADRs."
    echo "👉 If you are sure this change is intended, bypass with: git commit --no-verify"
    echo ""
    exit 1
fi

echo "✅ All staged files passed Precedent Guardrail checks."
exit 0
"""
    with open(hook_file, "w", encoding="utf-8", newline="\n") as f:
        f.write(hook_script)

    # On POSIX, make executable
    try:
        hook_file.chmod(0o755)
    except Exception:
        pass

    typer.secho(f"Successfully installed Git pre-commit hook at {hook_file.resolve()}", fg=typer.colors.GREEN, bold=True)


@app.command()
def serve():
    """Start the Precedent MCP server (stdio transport). NOTE: Output on stderr only."""
    from precedent.server.mcp_server import run_server
    run_server()


@app.command()
def mcp_config():
    """Output zero-config JSON block for VS Code / Cursor / Claude Code."""
    config = {
        "mcpServers": {
            "precedent": {
                "command": "uvx",
                "args": ["precedent", "serve"]
            }
        }
    }
    typer.echo(json.dumps(config, indent=2))


@app.command()
def drift():
    """Run architecture drift detection report."""
    report = detect_adr_drift()
    typer.echo(report)


if __name__ == "__main__":
    app()
