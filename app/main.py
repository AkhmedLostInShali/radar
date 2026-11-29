"""Веб-приложение радара: FastAPI + статический интерфейс."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from radar.config import CLEAN, OUT, ROOT, load_config
from radar.market import compute
from radar.models import AREA_LABELS, MODALITY_LABELS, PHASE_LABELS, STATUS_LABELS

app = FastAPI(title="Радар перспективных лекарственных молекул", version="0.1.0")

STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _read(name: str, default: Any) -> Any:
    path = OUT / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/feed")
def feed() -> dict[str, Any]:
    report = _read("run_report.json", {})
    slices = _read("slices.json", [])
    molecules = _read("feed.json", [])
    dossiers = {d["molecule_id"]: d for d in _read("dossiers.json", [])}
    markets = _read("market.json", {})
    diff = _read("diff.json", {})
    items = []
    for mol in molecules:
        item = dict(mol)
        item["area_label"] = AREA_LABELS.get(mol["therapeutic_area"], mol["therapeutic_area"])
        item["modality_label"] = MODALITY_LABELS.get(mol["modality"], mol["modality"])
        item["phase_label"] = PHASE_LABELS.get(mol["max_phase"], mol["max_phase"])
        item["has_dossier"] = mol["molecule_id"] in dossiers
        item["dossier_action"] = (
            dossiers[mol["molecule_id"]]["recommendation"]["action"]
            if mol["molecule_id"] in dossiers
            else None
        )
        item["market"] = markets.get(mol["molecule_id"])
        items.append(item)
    return {
        "generated_at": report.get("generated_at"),
        "run": {
            "runtime_sec": report.get("runtime_sec"),
            "quality": report.get("quality"),
            "dedup": report.get("dedup"),
            "limitations": report.get("limitations", []),
            "diff": diff.get("summary"),
        },
        "slices": slices,
        "items": items,
    }


@app.get("/api/molecule/{molecule_id}")
def molecule(molecule_id: str) -> dict[str, Any]:
    dossiers = {d["molecule_id"]: d for d in _read("dossiers.json", [])}
    feed_items = {m["molecule_id"]: m for m in _read("feed.json", [])}
    if molecule_id not in feed_items and molecule_id not in dossiers:
        raise HTTPException(status_code=404, detail="Молекула не найдена в выпуске")
    events = _events_latest().get(molecule_id, [])
    return {
        "molecule": feed_items.get(molecule_id),
        "dossier": dossiers.get(molecule_id),
        "events": events,
        "labels": {
            "areas": AREA_LABELS,
            "modalities": MODALITY_LABELS,
            "phases": PHASE_LABELS,
            "statuses": STATUS_LABELS,
        },
    }


@app.get("/api/dossier/{molecule_id}", response_class=PlainTextResponse)
def dossier_markdown(molecule_id: str) -> str:
    dossiers = {d["molecule_id"]: d for d in _read("dossiers.json", [])}
    dossier = dossiers.get(molecule_id)
    if not dossier or not dossier.get("file"):
        raise HTTPException(status_code=404, detail="Досье не построено")
    path = ROOT / dossier["file"]
    if not path.exists():
        raise HTTPException(status_code=404, detail="Файл досье не найден")
    return path.read_text(encoding="utf-8")


@app.get("/api/diff")
def diff() -> dict[str, Any]:
    return _read("diff.json", {})


class MarketRequest(BaseModel):
    population_patients: float
    eligible_fraction: float
    access_rate: float
    share: float
    months: float
    packs_per_month: float
    price_per_pack_rub: float
    launch_year: int | None = None


@app.post("/api/market")
def market(req: MarketRequest) -> dict[str, Any]:
    cfg = load_config()
    return compute(req.model_dump(), cfg["market"]["scenario_multipliers"])


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    cfg = load_config()
    return {
        "slices": cfg["slices"],
        "window": cfg["window"],
        "scoring": cfg["scoring"],
        "labels": {
            "areas": AREA_LABELS,
            "modalities": MODALITY_LABELS,
            "phases": PHASE_LABELS,
            "statuses": STATUS_LABELS,
        },
    }


@lru_cache(maxsize=4)
def _events_cached(slice_id: str, mtime: float) -> dict[str, list[dict[str, Any]]]:
    path = CLEAN / slice_id / "events.csv"
    if not path.exists():
        return {}
    df = pd.read_csv(path)
    df["extraction"] = df["extraction"].apply(lambda x: json.loads(x) if isinstance(x, str) else {})
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in df.to_dict(orient="records"):
        grouped.setdefault(row["molecule_id"], []).append(row)
    return grouped


def _events_latest() -> dict[str, list[dict[str, Any]]]:
    slices = _read("slices.json", [])
    if not slices:
        return {}
    latest = slices[-1].get("slice_id") or slices[-1].get("id")
    path = CLEAN / latest / "events.csv"
    if not path.exists():
        return {}
    return _events_cached(latest, path.stat().st_mtime)


def run(host: str = "127.0.0.1", port: int = 8000) -> None:  # pragma: no cover
    import uvicorn

    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":  # pragma: no cover
    run()
