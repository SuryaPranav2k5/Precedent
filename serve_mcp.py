import sys
from pathlib import Path

# Add src/ directory to sys.path so precedent imports resolve unconditionally
SRC_DIR = Path(__file__).parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from precedent.server.mcp_server import run_server

if __name__ == "__main__":
    run_server()
