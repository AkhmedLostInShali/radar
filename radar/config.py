"""Конфигурация и пути проекта."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
CLEAN = DATA / "clean"
CACHE = DATA / "cache"
MANUAL = DATA / "manual"
OUT = ROOT / "out"
DOSSIERS = OUT / "dossiers"


def ensure_dirs() -> None:
    for p in (RAW, CLEAN, CACHE, MANUAL, OUT, DOSSIERS):
        p.mkdir(parents=True, exist_ok=True)


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or (ROOT / "config.json")
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def slice_config(cfg: dict[str, Any], slice_id: str) -> dict[str, Any]:
    for item in cfg["slices"]:
        if item["id"] == slice_id:
            return item
    raise KeyError(f"Неизвестный срез: {slice_id}")
