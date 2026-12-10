import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "config.yml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return cfg


def secret(name: str) -> str:
    """Odczyt sekretu ze zmiennej środowiskowej (w GitHub Actions: Settings → Secrets)."""
    return (os.environ.get(name) or "").strip()
