import os
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field
try:
    import tomllib
except ImportError:
    import tomli as tomllib


def find_workspace_root() -> Path:
    """Find the active workspace root by searching current directory and parents for precedent.toml or .precedent."""
    curr = Path.cwd().resolve()
    for directory in [curr] + list(curr.parents):
        if (directory / "precedent.toml").exists() or (directory / ".precedent").exists():
            return directory
    # Fallback to repository root where package resides
    return Path(__file__).resolve().parents[2]


class Config(BaseModel):
    adr_dir: str = "docs/adr"
    incident_dir: str = "incidents"
    chroma_db_dir: str = ".precedent/chroma"
    llm_provider: str = "gemini"  # "gemini" or "ollama"
    gemini_model: str = "gemini-3.5-flash"
    ollama_model: str = "llama3.2"
    ollama_base_url: str = "http://localhost:11434"
    default_policy: str = "ASK"
    similarity_threshold: float = 0.50  # Calibrated: Negative controls <= 0.23, True semantic match >= 0.53

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "Config":
        workspace_root = find_workspace_root()

        if config_path is None:
            config_path = workspace_root / "precedent.toml"

        config_dict = {
            "adr_dir": str(workspace_root / "docs/adr"),
            "incident_dir": str(workspace_root / "incidents"),
            "chroma_db_dir": str(workspace_root / ".precedent/chroma"),
            "gemini_model": "gemini-3.5-flash",
        }

        if config_path.exists():
            with open(config_path, "rb") as f:
                data = tomllib.load(f)
            user_data = data.get("precedent", data)

            # Auto-upgrade deprecated model names
            if user_data.get("gemini_model") in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]:
                user_data["gemini_model"] = "gemini-3.5-flash"

            config_dict.update(user_data)

            # Resolve any relative paths relative to workspace_root
            for key in ["adr_dir", "incident_dir", "chroma_db_dir"]:
                if key in config_dict and not Path(config_dict[key]).is_absolute():
                    config_dict[key] = str(workspace_root / config_dict[key])

            return cls(**config_dict)
        
        return cls(**config_dict)
