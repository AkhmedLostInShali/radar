"""Коннекторы японского (jRCT) и китайского (CDE/ChiCTR) реестров.

Оба реестра не отдают машиночитаемых данных без обхода защиты:
- jRCT: публичного API нет, результаты поиска рендерятся JS, форма защищена CSRF;
- CDE/ChiCTR: антибот-защита, ответ 202/JS-челлендж.

Коннектор не имитирует данные: он фиксирует статус источника и принимает
ручной экспорт по документированной схеме. Это соответствует требованию кейса
показывать, когда данных нет и когда источник недоступен.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import requests

from ..config import MANUAL
from ..models import utc_now
from .base import SourceResult

MANUAL_SCHEMA = [
    "registry_id", "title", "molecule_name", "other_names", "phase", "status",
    "sponsor", "conditions", "countries", "start_date", "event_date", "url",
]


def _read_manual(filename: str, source: str, geography: str) -> SourceResult:
    path = MANUAL / filename
    if not path.exists():
        return SourceResult(
            source=source,
            geography=geography,
            status="manual_export",
            records=[],
            note=(
                f"Ручной экспорт не найден: ожидается {path.relative_to(MANUAL.parent.parent)} "
                f"со столбцами {', '.join(MANUAL_SCHEMA)}"
            ),
        )
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("molecule_name") or "").strip():
                continue
            rows.append(
                {
                    "registry_id": row["registry_id"].strip(),
                    "title": row["title"].strip(),
                    "interventions": [
                        {
                            "name": row["molecule_name"].strip(),
                            "type": "DRUG",
                            "other_names": [
                                x.strip()
                                for x in (row.get("other_names") or "").split(";")
                                if x.strip()
                            ],
                        }
                    ],
                    "phases": [row.get("phase", "").strip()],
                    "status": row.get("status", "").strip(),
                    "sponsor": row.get("sponsor", "").strip(),
                    "conditions": [
                        x.strip() for x in (row.get("conditions") or "").split(";") if x.strip()
                    ],
                    "countries": [
                        x.strip() for x in (row.get("countries") or "").split(";") if x.strip()
                    ],
                    "start_date": row.get("start_date") or None,
                    "event_date": row.get("event_date") or None,
                    "posted_date": None,
                    "source_url": row.get("url", "").strip(),
                    "summary": "",
                    "eligibility": "",
                    "primary_outcome": "",
                    "design": {},
                    "enrollment": None,
                    "study_type": "INTERVENTIONAL",
                    "sponsor_class": "",
                }
            )
    return SourceResult(
        source=source,
        geography=geography,
        status="manual_export",
        records=rows,
        note=f"Прочитан ручной экспорт: {len(rows)} записей",
        url=str(path),
        fetched_at=utc_now(),
    )


def probe_jrct() -> SourceResult:
    """Проверяет доступность jRCT и возвращает честный статус."""
    url = "https://jrct.mhlw.go.jp/search"
    try:
        resp = requests.get(
            url,
            timeout=15,
            headers={"User-Agent": "IzvarinoRadar/0.1 (research prototype)"},
        )
        has_form = 'name="reg_plobrem_1"' in resp.text
        note = (
            "HTML-форма доступна, но машиночитаемого API нет: результаты поиска "
            "рендерятся на клиенте и требуют CSRF-токен. Данные не подменяются."
            if has_form
            else "Ответ не содержит ожидаемой формы поиска."
        )
        return SourceResult(
            source="jrct",
            geography="JP",
            status="unavailable",
            records=[],
            note=note,
            url=url,
            fetched_at=utc_now(),
        )
    except Exception as exc:  # noqa: BLE001
        return SourceResult(
            source="jrct",
            geography="JP",
            status="unavailable",
            records=[],
            note=f"Источник недоступен: {type(exc).__name__}",
            url=url,
            fetched_at=utc_now(),
        )


def load_jp(probe: bool = False) -> SourceResult:
    manual = _read_manual("jp_export.csv", "jrct", "JP")
    if manual.records:
        return manual
    if probe:
        return probe_jrct()
    return manual


def load_cn() -> SourceResult:
    manual = _read_manual("cn_export.csv", "cde_chictr", "CN")
    if manual.records:
        return manual
    return SourceResult(
        source="cde_chictr",
        geography="CN",
        status="unavailable",
        records=[],
        note=(
            "CDE и ChiCTR закрыты антибот-защитой (HTTP 202 / JS-челлендж). "
            "Ожидается ручной экспорт data/manual/cn_export.csv."
        ),
        url="https://www.chinadrugtrials.org.cn",
        fetched_at=utc_now(),
    )
