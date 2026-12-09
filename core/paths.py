"""Filesystem locations, resolved relative to the repo root so scripts work from any cwd."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
TEMPLATES_DIR = ROOT / "report" / "templates"
DATASETS_DIR = ROOT / "datasets"
EXAMPLES_DIR = ROOT / "examples"


def resolve_path(p: str | Path) -> Path:
    """Relative paths in config are relative to the repo root, not the cwd."""
    p = Path(p)
    return p if p.is_absolute() else ROOT / p
