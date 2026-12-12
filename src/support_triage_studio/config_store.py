"""Load / save / validate configs from disk; export & import JSON."""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import ValidationError

from .config import StudioConfig

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "configs" / "default.yaml"


def load_config(path: str | Path = DEFAULT_PATH) -> StudioConfig:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"config not found: {path}")
    if path.suffix in {".yaml", ".yml"}:
        raw = yaml.safe_load(path.read_text())
    else:
        raw = json.loads(path.read_text())
    return StudioConfig.model_validate(raw)


def save_config(config: StudioConfig, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = config.model_dump(mode="json")
    if path.suffix == ".json":
        path.write_text(json.dumps(data, indent=2))
    else:
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return path


def validate_config_dict(data: dict) -> tuple[bool, str | None]:
    try:
        StudioConfig.model_validate(data)
        return True, None
    except ValidationError as e:
        return False, str(e)


def export_json(config: StudioConfig) -> str:
    return json.dumps(config.model_dump(mode="json"), indent=2)


def import_json(text: str) -> StudioConfig:
    return StudioConfig.model_validate(json.loads(text))


def list_configs(directory: str | Path | None = None) -> list[str]:
    directory = Path(directory) if directory else DEFAULT_PATH.parent
    if not directory.exists():
        return []
    return sorted(p.name for p in directory.iterdir()
                  if p.suffix in {".yaml", ".yml", ".json"})
