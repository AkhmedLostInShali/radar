"""Извлечение параметров исследования из текста реестровой записи.

Режим по умолчанию — детерминированные правила: результат воспроизводим и его
можно проверить по тексту. LLM-извлечение подключается опционально
(`RADAR_LLM=1`) и всегда помечается в поле extraction["mode"].
"""

from __future__ import annotations

import os
import re
from typing import Any

BIOMARKERS = [
    "BRCA1", "BRCA2", "HER2", "ER+", "PR+", "EGFR", "ALK", "ROS1", "KRAS",
    "BRAF", "PD-L1", "MSI-H", "dMMR", "TMB", "NTRK", "RET", "MET", "FGFR",
    "PIK3CA", "IDH1", "IDH2", "JAK2", "BCR-ABL", "FLT3", "CD19", "CD20",
    "BCMA", "GPC3", "PSMA", "CLDN18.2", "TROP2", "Nectin-4", "HLA-A*02",
]

ENDPOINT_PATTERNS = {
    "overall_survival": r"\boverall survival\b|\bOS\b",
    "progression_free": r"\bprogression[- ]free\b|\bPFS\b",
    "response_rate": r"\bobjective response\b|\bORR\b|\bresponse rate\b",
    "hba1c": r"\bHbA1c\b|\bglycated hemoglobin\b",
    "weight_loss": r"% body weight|\bweight loss\b",
    "lvef": r"\bLVEF\b|ejection fraction",
    "fev1": r"\bFEV1\b",
    "viral_load": r"\bviral load\b",
    "symptom_score": r"\bsymptom score\b|\bquestionnaire\b|\bscale\b",
    "biomarker_change": r"\bbiomarker\b|\bpharmacodynamic\b",
    "safety": r"\bsafety\b|\badverse event",
}

LINE_OF_THERAPY = [
    ("first_line", r"first[- ]line|treatment[- ]naive|previously untreated|1L\b"),
    ("second_line", r"second[- ]line|after (?:failure|progression)|2L\b"),
    ("third_line_plus", r"third[- ]line|>=?\s*2 prior|at least two prior|heavily pretreated"),
    ("maintenance", r"maintenance therapy|maintenance treatment"),
    ("adjuvant", r"adjuvant"),
    ("neoadjuvant", r"neoadjuvant"),
    ("refractory", r"refractory|resistant"),
]


def _find_all(patterns: list[tuple[str, str]], text: str) -> list[str]:
    return [label for label, pat in patterns if re.search(pat, text, re.I)]


def extract_parameters(
    *,
    title: str,
    summary: str,
    eligibility: str,
    primary_outcome: str,
    interventions: list[str],
    design: dict[str, Any],
    condition_text: str,
) -> dict[str, Any]:
    blob = " ".join([title or "", summary or "", eligibility or "", condition_text or ""])
    outcome_text = " ".join([primary_outcome or "", summary or ""])

    biomarkers = sorted({b for b in BIOMARKERS if re.search(r"\b" + re.escape(b) + r"\b", blob, re.I)})
    endpoints = _find_all(list(ENDPOINT_PATTERNS.items()), outcome_text)
    if not endpoints and primary_outcome.strip():
        # Конечная точка есть в записи, но не попала в справочник: помечаем как неклассифицированную.
        endpoints = ["unspecified"]
    lines = _find_all(LINE_OF_THERAPY, blob)

    age_min, age_max = _age_range(eligibility or "")
    flags = {
        "randomized": (design.get("allocation") or "").upper() == "RANDOMIZED",
        "blinded": (design.get("masking") or "NONE").upper() not in {"NONE", ""},
        "active_comparator": "ACTIVE_COMPARATOR" in " ".join(
            str(v) for v in design.get("arm_types", [])
        ).upper(),
        "placebo_controlled": bool(re.search(r"placebo", " ".join(interventions), re.I)),
        "single_arm": (design.get("allocation") or "").upper() == "SINGLE_GROUP",
    }

    field_status = {
        "biomarkers": bool(biomarkers),
        "endpoints": bool(endpoints),
        "line_of_therapy": bool(lines),
        "eligibility": bool(eligibility),
        "primary_outcome": bool(primary_outcome),
        "summary": bool(summary),
    }

    result: dict[str, Any] = {
        "biomarkers": biomarkers,
        "endpoints": endpoints,
        "line_of_therapy": lines,
        "age_min": age_min,
        "age_max": age_max,
        "design_flags": flags,
        "fields_present": field_status,
        "missing_fields": [k for k, v in field_status.items() if not v],
        "mode": "rules",
        "evidence_chars": len(blob),
    }

    if os.environ.get("RADAR_LLM") == "1":  # pragma: no cover - внешний вызов
        result["mode"] = "rules+llm_requested"
        result["llm_note"] = "LLM-извлечение включается отдельным коннектором; правила остаются базой."
    return result


def _age_range(text: str) -> tuple[int | None, int | None]:
    low = re.search(r"(?:minimum age|возраст)[^0-9]{0,20}(\d{1,3})", text, re.I)
    high = re.search(r"(?:maximum age)[^0-9]{0,20}(\d{1,3})", text, re.I)
    return (
        int(low.group(1)) if low else None,
        int(high.group(1)) if high else None,
    )
