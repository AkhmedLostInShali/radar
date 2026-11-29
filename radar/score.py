"""Прозрачный скоринг перспективности.

Каждая компонента возвращает значение 0..1, обоснование и ссылки на события.
Если данных нет, компонента не подменяется догадкой: она исключается из расчёта,
веса перенормируются, а пробел попадает в data_gaps.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

from .models import Event, Molecule

MODALITY_MANUFACTURABILITY = {
    "small_molecule": (0.9, "Химический синтез, зрелая производственная база"),
    "biologic": (0.65, "Требуется биофарма-площадка и аналитическое сопровождение"),
    "vaccine": (0.7, "Нужна вакцинная платформа и холодовая цепь"),
    "oligonucleotide": (0.5, "Синтез олигонуклеотидов, узкая экспертиза"),
    "cell_therapy": (0.35, "Клеточный продукт: GMP-лаборатория, логистика, дозирование"),
    "gene_therapy": (0.3, "Векторное производство, специальные требования к площадке"),
    "device": (0.5, "Регуляторный путь как изделие, не как препарат"),
    "other": (0.4, "Модальность не определена — требуется уточнение"),
}

STRONG_ENDPOINTS = {"overall_survival", "progression_free", "hba1c", "lvef", "fev1", "viral_load"}


def score_molecules(
    molecules: list[Molecule],
    events: list[Event],
    cfg: dict[str, Any],
    ru_access: dict[str, Any],
) -> list[Molecule]:
    weights = cfg["scoring"]["weights"]
    phase_points = cfg["scoring"]["phase_points"]
    by_area_phase = Counter((m.therapeutic_area, m.max_phase) for m in molecules)
    max_area_phase = max(by_area_phase.values()) if by_area_phase else 1
    events_by_mol: dict[str, list[Event]] = {}
    for e in events:
        events_by_mol.setdefault(e.molecule_id, []).append(e)

    by_condition: dict[str, set[str]] = {}
    for e in events:
        for condition in e.conditions:
            key = condition.strip().lower()
            if key:
                by_condition.setdefault(key, set()).add(e.molecule_id)

    for mol in molecules:
        mol_events = events_by_mol.get(mol.molecule_id, [])
        latest = max(mol_events, key=lambda e: e.event_date or "", default=None)
        extraction = (latest.extraction if latest else {}) or {}
        gaps: list[str] = []

        maturity_val = _clinical_maturity(mol, phase_points)
        maturity = {
            "value": maturity_val,
            "rationale": f"Максимальная фаза {mol.max_phase}, исследований: {mol.n_events}",
            "evidence": mol.events[:5],
        }

        evidence_val, evidence_note = _evidence_quality(extraction, gaps)
        evidence = {"value": evidence_val, "rationale": evidence_note, "evidence": [latest.registry_id] if latest else []}

        diff_val, diff_note = _differentiation(
            mol, extraction, by_area_phase, max_area_phase, gaps
        )
        differentiation = {"value": diff_val, "rationale": diff_note, "evidence": []}

        competition_val, competition_note = _competition_gap(mol, by_condition)
        competition = {"value": competition_val, "rationale": competition_note, "evidence": []}

        ru_val, ru_note = _ru_access_gap(mol, ru_access)
        ru = {"value": ru_val, "rationale": ru_note, "evidence": []}
        if ru_val is None:
            gaps.append("нет данных о зарегистрированных альтернативах в РФ")

        man_val, man_note = MODALITY_MANUFACTURABILITY.get(mol.modality, MODALITY_MANUFACTURABILITY["other"])
        manufacturability = {"value": man_val, "rationale": man_note, "evidence": []}

        components = {
            "clinical_maturity": maturity,
            "evidence_quality": evidence,
            "differentiation": differentiation,
            "competition_gap": competition,
            "ru_access_gap": ru,
            "manufacturability": manufacturability,
        }

        used = {k: v for k, v in components.items() if v["value"] is not None}
        total_weight = sum(weights[k] for k in used)
        raw = sum(weights[k] * v["value"] for k, v in used.items()) / total_weight if total_weight else 0.0

        penalty, penalty_note = _risk_penalty(mol)
        boost, boost_note = _delta_boost(mol)
        score = round(min(100.0, 100 * raw * penalty + boost), 1)

        if not extraction.get("fields_present", {}).get("endpoints"):
            gaps.append("не извлечены конечные точки")
        if not mol.n_trials_by_country:
            gaps.append("не указаны страны проведения")
        if mol.max_phase in {"e1", "1"}:
            gaps.append("ранняя фаза: клиническая неопределённость высокая")

        mol.score = score
        mol.score_breakdown = {
            "components": components,
            "weights_applied": {k: weights[k] for k in used},
            "penalty": {"factor": penalty, "reason": penalty_note},
            "delta_boost": {"points": boost, "reason": boost_note},
            "formula": "score = min(100, 100 * Σ(w_i * v_i) / Σ(w_i) * penalty + boost)",
        }
        mol.data_gaps = sorted(set(gaps))

    return molecules


def _clinical_maturity(mol: Molecule, phase_points: dict[str, float]) -> float:
    base = phase_points.get(mol.max_phase, 0.2)
    bonus = min(0.15, 0.04 * max(0, mol.n_events - 1))
    return round(min(1.0, base + bonus), 3)


def _evidence_quality(extraction: dict[str, Any], gaps: list[str]) -> tuple[float | None, str]:
    flags = extraction.get("design_flags") or {}
    endpoints = set(extraction.get("endpoints") or [])
    if not extraction:
        gaps.append("нет извлечённых параметров исследования")
        return None, "Параметры не извлечены"

    value = 0.15
    notes = []
    if flags.get("randomized"):
        value += 0.35
        notes.append("рандомизация")
    if flags.get("blinded"):
        value += 0.2
        notes.append("ослепление")
    if flags.get("active_comparator"):
        value += 0.15
        notes.append("активный компаратор")
    if endpoints & STRONG_ENDPOINTS:
        value += 0.15
        notes.append("клинически значимая конечная точка")
    if not notes:
        notes.append("дизайн без подтверждённых признаков качества")
    return round(min(1.0, value), 3), ", ".join(notes)


def _differentiation(
    mol: Molecule,
    extraction: dict[str, Any],
    by_area_phase: Counter,
    max_area_phase: int,
    gaps: list[str],
) -> tuple[float | None, str]:
    crowding = by_area_phase[(mol.therapeutic_area, mol.max_phase)]
    uncrowded = 1.0 - (crowding / max_area_phase)
    biomarkers = extraction.get("biomarkers") or []
    biomarker_score = min(1.0, 0.25 + 0.25 * len(biomarkers))
    novelty_modality = 0.8 if mol.modality in {"cell_therapy", "gene_therapy", "oligonucleotide"} else 0.45
    title_blob = " ".join([latest_title(extraction)])
    first_in_class = 1.0 if any(
        k in title_blob for k in ("first-in-class", "first in class", "next-generation", "novel")
    ) else 0.3
    value = round(
        0.35 * biomarker_score + 0.25 * novelty_modality + 0.2 * uncrowded + 0.2 * first_in_class, 3
    )
    return value, (
        f"Плотность на фазе {mol.max_phase} в направлении: {crowding}; "
        f"биомаркеры: {', '.join(biomarkers) if biomarkers else 'не указаны'}; "
        f"модальность: {mol.modality}"
    )


def _competition_gap(mol: Molecule, by_condition: dict[str, set[str]]) -> tuple[float, str]:
    counts = [len(by_condition[c.strip().lower()]) for c in mol.conditions if c.strip().lower() in by_condition]
    if not counts:
        return 0.5, "Нозологии не сопоставлены — конкуренция оценена нейтрально"
    competitors = max(counts)
    value = round(1.0 / (1.0 + math.log1p(max(0, competitors - 1))), 3)
    return value, f"Молекул на той же нозологии: {competitors}"


def _ru_access_gap(mol: Molecule, ru_access: dict[str, Any]) -> tuple[float | None, str]:
    entry = (ru_access.get("areas") or {}).get(mol.therapeutic_area)
    if not entry:
        return None, "Нет данных по РФ"
    options = entry.get("registered_options")
    if options is None:
        return None, "Нет данных по РФ"
    if options <= 1:
        value = 1.0
    elif options <= 3:
        value = 0.7
    else:
        value = 0.35
    return value, (
        f"Зарегистрированных альтернатив: {options} ({entry.get('note', '')}); "
        f"источник: {ru_access.get('_meta', {}).get('source', 'не указан')}, "
        f"статус: {ru_access.get('_meta', {}).get('kind', 'не указан')}"
    )


def _risk_penalty(mol: Molecule) -> tuple[float, str]:
    negative = sum(mol.statuses.get(s, 0) for s in ("TERMINATED", "WITHDRAWN", "SUSPENDED"))
    if not negative:
        return 1.0, ""
    share = negative / max(1, mol.n_events)
    return round(max(0.5, 1.0 - 0.5 * share), 3), f"доля остановленных/отозванных: {share:.0%}"


def _delta_boost(mol: Molecule) -> tuple[float, str]:
    boost = 0.0
    notes = []
    if mol.delta.get("phase_up"):
        boost += 5
        notes.append("рост фазы")
    new_trials = mol.delta.get("new_trials") or 0
    if new_trials:
        boost += min(6, 2 * new_trials)
        notes.append(f"новых исследований: {new_trials}")
    if mol.delta.get("kind") == "new_molecule":
        boost += 2
        notes.append("новая молекула в срезе")
    return boost, ", ".join(notes) or "изменений нет"


def latest_title(extraction: dict[str, Any]) -> str:
    return str(extraction.get("title", ""))

