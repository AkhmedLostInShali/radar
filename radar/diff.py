"""Дифф между двумя датированными срезами."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .models import Event, Molecule

PHASE_ORDER = {"n/a": 0, "e1": 1, "1": 2, "1/2": 3, "2": 4, "2/3": 5, "3": 6, "4": 7}


def diff_slices(
    slice_a: str,
    slice_b: str,
    mol_a: list[Molecule],
    mol_b: list[Molecule],
    ev_a: list[Event],
    ev_b: list[Event],
) -> dict[str, Any]:
    index_a = {m.molecule_id: m for m in mol_a}
    index_b = {m.molecule_id: m for m in mol_b}

    new_molecules: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    disappeared: list[str] = []

    for mol_id, mb in index_b.items():
        ma = index_a.get(mol_id)
        if ma is None:
            mb.delta = {"kind": "new_molecule", "vs": slice_a}
            new_molecules.append(_brief(mb))
            continue
        delta = _compare(ma, mb)
        mb.delta = delta
        if delta.get("changed"):
            changes.append(_brief(mb) | {"changes": delta})

    for mol_id in index_a:
        if mol_id not in index_b:
            disappeared.append(index_a[mol_id].display_name)

    events_a = {e.event_id for e in ev_a}
    new_events = [e for e in ev_b if e.event_id not in events_a]
    event_molecule = Counter(e.molecule_id for e in new_events)

    return {
        "slice_a": slice_a,
        "slice_b": slice_b,
        "summary": {
            "molecules_a": len(mol_a),
            "molecules_b": len(mol_b),
            "new_molecules": len(new_molecules),
            "changed_molecules": len(changes),
            "disappeared_molecules": len(disappeared),
            "new_events": len(new_events),
            "events_a": len(ev_a),
            "events_b": len(ev_b),
        },
        "new_molecules": sorted(new_molecules, key=lambda x: -x["n_events"])[:50],
        "changes": sorted(changes, key=lambda x: -x["n_events"])[:50],
        "disappeared": disappeared[:50],
        "new_events": [
            {
                "event_id": e.event_id,
                "registry_id": e.registry_id,
                "molecule": e.molecule_name,
                "phase": e.phase,
                "status": e.status,
                "event_date": e.event_date,
            }
            for e in sorted(new_events, key=lambda e: e.event_date or "", reverse=True)[:100]
        ],
        "new_events_by_molecule": dict(event_molecule.most_common(30)),
    }


def _compare(ma: Molecule, mb: Molecule) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    pa, pb = PHASE_ORDER.get(ma.max_phase, 0), PHASE_ORDER.get(mb.max_phase, 0)
    if pb > pa:
        changes["phase_up"] = {"from": ma.max_phase, "to": mb.max_phase}
    elif pb < pa:
        changes["phase_down"] = {"from": ma.max_phase, "to": mb.max_phase}

    if mb.n_events > ma.n_events:
        changes["new_trials"] = mb.n_events - ma.n_events

    for status in set(ma.statuses) | set(mb.statuses):
        if status in {"TERMINATED", "WITHDRAWN", "SUSPENDED"} and mb.statuses.get(status, 0) > ma.statuses.get(status, 0):
            changes["negative_status"] = status

    countries_a = set(ma.n_trials_by_country)
    countries_b = set(mb.n_trials_by_country)
    added = countries_b - countries_a
    if added:
        changes["new_countries"] = sorted(added)

    if changes:
        changes["changed"] = True
    return changes


def _brief(m: Molecule) -> dict[str, Any]:
    return {
        "molecule_id": m.molecule_id,
        "name": m.display_name,
        "area": m.therapeutic_area,
        "modality": m.modality,
        "max_phase": m.max_phase,
        "n_events": m.n_events,
        "last_event_date": m.last_event_date,
    }
