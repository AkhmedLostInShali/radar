"""Сборка досье кандидата и его markdown-представление.

Правило: утверждение без источника не формулируется как факт. Если данных нет,
досье пишет «нет данных» и добавляет пункт в список пробелов.
"""

from __future__ import annotations

from typing import Any

from .models import AREA_LABELS, MODALITY_LABELS, PHASE_LABELS, STATUS_LABELS, Event, Molecule

BIG_PHARMA_HINTS = (
    "novartis", "pfizer", "roche", "sanofi", "astrazeneca", "merck", "lilly",
    "gsk", "bayer", "takeda", "amgen", "biogen", "abbvie", "bms",
    "bristol", "johnson", "janssen", "boehringer", "novo nordisk",
)


def decide(mol: Molecule, events: list[Event], rights_known: bool = False) -> dict[str, Any]:
    negative = sum(mol.statuses.get(s, 0) for s in ("TERMINATED", "WITHDRAWN", "SUSPENDED"))
    phase_rank = {"n/a": 0, "e1": 1, "1": 2, "1/2": 3, "2": 4, "2/3": 5, "3": 6, "4": 7}
    rank = phase_rank.get(mol.max_phase, 0)
    ru_component = (mol.score_breakdown.get("components", {}).get("ru_access_gap") or {}).get("value")
    sponsor_text = " ".join(mol.sponsors).lower()
    is_big_pharma = any(h in sponsor_text for h in BIG_PHARMA_HINTS)

    if negative and negative >= max(1, mol.n_events // 2):
        action, reason = "снизить приоритет", "существенная доля исследований остановлена или отозвана"
    elif rank <= 2 and mol.score < 60:
        action, reason = "наблюдать", "ранняя фаза и умеренный балл не оправдывают затрат на вход"
    elif mol.score >= 70:
        if rights_known and mol.modality == "small_molecule" and (ru_component or 0) >= 0.7:
            action, reason = "производство", "зрелая модальность, дефицит альтернатив в РФ, реализуемый перенос технологии"
        elif is_big_pharma:
            action, reason = "лицензирование", "права концентрируются у крупного игрока, вход возможен через сделку"
        else:
            action, reason = "собственная разработка", "высокий балл при умеренной конкуренции и дефиците терапии в РФ"
    elif mol.score >= 58:
        action, reason = "наблюдать", "потенциал есть, но доказательств и данных по РФ недостаточно"
    else:
        action, reason = "наблюдать", "низкий интегральный балл"

    components = mol.score_breakdown.get("components", {})
    ranked = sorted(
        ((k, v.get("value")) for k, v in components.items() if v.get("value") is not None),
        key=lambda kv: kv[1],
        reverse=True,
    )
    weakest = ranked[-1][0] if ranked else "evidence_quality"

    triggers = [
        "публикация итоговых результатов текущей фазы",
        "старт или остановка исследования III фазы",
        "появление зарегистрированной альтернативы в РФ",
        "изменение цены или доли назначений более чем на 20%",
        "раскрытие патентного статуса и территории прав",
    ]
    if negative:
        triggers.insert(0, "снятие или подтверждение статуса остановки исследования")
    if not rights_known:
        triggers.insert(0, "подтверждение прав (Роспатент/ЕАПВ) до решения о производстве")

    return {
        "action": action,
        "rationale": reason,
        "main_risk": _risk_text(weakest, components),
        "revision_triggers": triggers,
        "weakest_component": weakest,
    }


def _risk_text(component: str, components: dict[str, Any]) -> str:
    labels = {
        "clinical_maturity": "ранняя фаза: вероятность провала остаётся высокой",
        "evidence_quality": "слабый дизайн доказательств: нет рандомизации или значимой конечной точки",
        "differentiation": "высокая плотность конкурентов и отсутствие биомаркерной определённости",
        "competition_gap": "на направление приходится много сопоставимых кандидатов",
        "ru_access_gap": "в РФ уже есть доступные альтернативы, барьер входа выше",
        "manufacturability": "производственная реализуемость ограничена модальностью",
    }
    detail = (components.get(component) or {}).get("rationale", "")
    return f"{labels.get(component, component)}. {detail}".strip()


def build_dossier(
    mol: Molecule,
    events: list[Event],
    market: dict[str, Any],
    ru_access: dict[str, Any],
    top_n: int = 6,
) -> dict[str, Any]:
    decision = decide(mol, events)
    ordered = sorted(events, key=lambda e: e.event_date or "", reverse=True)
    area_entry = (ru_access.get("areas") or {}).get(mol.therapeutic_area, {})

    cohort = {
        "definition": _cohort_text(events[0] if events else None),
        "area": AREA_LABELS.get(mol.therapeutic_area, mol.therapeutic_area),
        "conditions": sorted({c for e in events for c in e.conditions})[:6],
        "biomarkers": sorted({b for e in events for b in (e.extraction.get("biomarkers") or [])}),
        "line_of_therapy": sorted({l for e in events for l in (e.extraction.get("line_of_therapy") or [])}),
    }

    trials = [
        {
            "registry_id": e.registry_id,
            "title": e.title,
            "phase": e.phase,
            "status": e.status,
            "enrollment": e.enrollment,
            "countries": e.countries[:6],
            "start_date": e.start_date,
            "event_date": e.event_date,
            "posted_date": e.posted_date,
            "source_url": e.source_url,
            "retrieved_at": e.retrieved_at,
            "endpoints": e.extraction.get("endpoints") or [],
            "design_flags": e.extraction.get("design_flags") or {},
            "comparators": e.extraction.get("comparators") or [],
        }
        for e in ordered[:top_n]
    ]

    patents = {
        "status": "нет данных",
        "detail": (
            "Патентный статус не загружен: требуется выгрузка Роспатент/ЕАПВ и анализ "
            "формулы. Без этого нельзя утверждать свободу операций."
        ),
        "gap": True,
    }

    return {
        "molecule_id": mol.molecule_id,
        "name": mol.display_name,
        "aliases": mol.aliases,
        "area": AREA_LABELS.get(mol.therapeutic_area, mol.therapeutic_area),
        "area_code": mol.therapeutic_area,
        "modality": MODALITY_LABELS.get(mol.modality, mol.modality),
        "max_phase": PHASE_LABELS.get(mol.max_phase, mol.max_phase),
        "score": mol.score,
        "score_breakdown": mol.score_breakdown,
        "recommendation": decision,
        "cohort": cohort,
        "trials": trials,
        "competitors": _competitors(mol, events),
        "ru_practice": {
            "registered_alternatives": area_entry.get("registered_options"),
            "note": area_entry.get("note", "нет данных"),
            "source": ru_access.get("_meta", {}).get("source"),
            "kind": ru_access.get("_meta", {}).get("kind"),
            "as_of": ru_access.get("_meta", {}).get("as_of"),
            "gap": not area_entry,
        },
        "market": market,
        "patents": patents,
        "data_gaps": sorted(
            set(mol.data_gaps)
            | ({"патентный статус не проверен"} if patents["gap"] else set())
            | ({"нет данных по альтернативам в РФ"} if not area_entry else set())
        ),
        "sources": sorted(
            {
                (e.source, e.source_url, e.event_date or "", e.retrieved_at)
                for e in events
            }
        ),
        "delta": mol.delta,
    }


def _cohort_text(event: Event | None) -> str:
    if not event:
        return "Когорта не определена: нет событий"
    conditions = ", ".join(event.conditions[:3]) or "нозология не указана"
    phase = PHASE_LABELS.get(event.phase, event.phase)
    return f"Пациенты с {conditions}; фаза {phase}; набор/статус: {STATUS_LABELS.get(event.status, event.status)}"


def _competitors(mol: Molecule, events: list[Event]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for e in events:
        for comp in e.extraction.get("comparators") or []:
            if comp.lower() == mol.display_name.lower():
                continue
            entry = seen.setdefault(comp, {"name": comp, "mentions": 0, "trials": []})
            entry["mentions"] += 1
            if len(entry["trials"]) < 3:
                entry["trials"].append(e.registry_id)
    return sorted(seen.values(), key=lambda x: -x["mentions"])[:10]


def render_markdown(d: dict[str, Any]) -> str:
    rec = d["recommendation"]
    lines: list[str] = []
    add = lines.append

    add(f"# {d['name']} — досье кандидата")
    add("")
    add(f"**Направление:** {d['area']} · **Модальность:** {d['modality']} · "
        f"**Максимальная фаза:** {d['max_phase']} · **Балл:** {d['score']}/100")
    add("")
    add(f"**Рекомендуемое действие:** {rec['action'].upper()}")
    add("")
    add(f"**Главное основание:** {rec['rationale']}.")
    add("")
    add(f"**Основной риск:** {rec['main_risk']}.")
    add("")

    add("## 1. Когорта")
    add(f"- Определение: {d['cohort']['definition']}")
    add(f"- Нозологии: {', '.join(d['cohort']['conditions']) or 'нет данных'}")
    add(f"- Биомаркеры: {', '.join(d['cohort']['biomarkers']) or 'не указаны в записях'}")
    add(f"- Линия терапии: {', '.join(d['cohort']['line_of_therapy']) or 'не указана'}")
    add("")

    add("## 2. Препарат и схема")
    display_aliases = [d["name"]] + [
        a for a in d["aliases"] if a.lower() != d["name"].lower()
    ][:7]
    add(f"- Название и синонимы: {', '.join(display_aliases)}")
    add(f"- Модальность: {d['modality']}")
    add(f"- Сравниваемые альтернативы в исследованиях: "
        f"{', '.join(c['name'] for c in d['competitors'][:5]) or 'не извлечены'}")
    add("")

    add("## 3. Клинические доказательства")
    add("| Реестр | Фаза | Статус | Набор | Страны | Обновлено | Конечные точки |")
    add("|---|---|---|---|---|---|---|")
    for t in d["trials"]:
        endpoints = [
            "не классифицирована" if e == "unspecified" else e for e in t["endpoints"][:3]
        ]
        add(
            f"| [{t['registry_id']}]({t['source_url']}) | {t['phase']} | "
            f"{STATUS_LABELS.get(t['status'], t['status'])} | {t['enrollment'] or '—'} | "
            f"{', '.join(t['countries'][:3]) or '—'} | {t['event_date'] or '—'} | "
            f"{', '.join(endpoints) or '—'} |"
        )
    add("")
    add("> Сопоставимость исследований ограничена: популяции, дизайн и конечные точки "
        "различаются. Отсутствие данных отмечено, а не заменено допущением.")
    add("")

    add("## 4. Конкуренты")
    if d["competitors"]:
        add("| Альтернатива | Упоминаний | Примеры исследований |")
        add("|---|---|---|")
        for c in d["competitors"]:
            add(f"| {c['name']} | {c['mentions']} | {', '.join(c['trials'])} |")
    else:
        add("Компараторы в тексте записей не извлечены — пробел в данных.")
    add("")

    add("## 5. Российская практика")
    rp = d["ru_practice"]
    add(f"- Зарегистрированных альтернатив: {rp['registered_alternatives'] if rp['registered_alternatives'] is not None else 'нет данных'}")
    add(f"- Комментарий: {rp['note']}")
    add(f"- Источник: {rp['source'] or 'не указан'} (статус: {rp['kind'] or 'не указан'}, на {rp['as_of'] or '—'})")
    add("")

    add("## 6. Потребность и выручка в РФ")
    m = d["market"]
    if m.get("ok"):
        add(f"Формула: `{m['formula']}`")
        add("")
        add("| Сценарий | Доступ | Доля | Пациенты на терапии | Упаковки | Выручка, млн ₽ |")
        add("|---|---|---|---|---|---|")
        for name, sc in m["scenarios"].items():
            patients = f"{sc['patients_treated']:,}".replace(",", " ")
            packs = f"{sc['packs']:,}".replace(",", " ")
            add(
                f"| {name} | {sc['access_rate']:.0%} | {sc['share']:.0%} | "
                f"{patients} | {packs} | {sc['revenue_mln_rub']} |"
            )
        add("")
        sensitivity = f"{m['sensitivity']['revenue_per_1pp_share_rub']:,}".replace(",", " ")
        add(f"Чувствительность: +1 п.п. доли назначений ≈ {sensitivity} ₽ выручки.")
    else:
        add(f"Расчёт невозможен: не заданы параметры {', '.join(m.get('missing', []))}.")
    add("")

    add("## 7. Патентный статус")
    add(f"- {d['patents']['status']}. {d['patents']['detail']}")
    add("")

    add("## 8. Продуктовая гипотеза")
    add(f"- Действие: **{rec['action']}**")
    add(f"- Основание: {rec['rationale']}")
    add(f"- Следующий шаг: подтвердить права и территорию, затем оценить "
        f"{'перенос технологии' if rec['action'] == 'производство' else 'дизайн исследования или условия сделки'}.")
    add("")

    add("## 9. Риски и условия пересмотра")
    add(f"- Основной риск: {rec['main_risk']}")
    for t in rec["revision_triggers"]:
        add(f"- Пересмотреть при: {t}")
    add("")

    add("## 10. Пробелы в данных")
    for gap in d["data_gaps"]:
        add(f"- {gap}")
    add("")

    add("## 11. Источники")
    add("| Источник | Ссылка | Дата события | Дата загрузки |")
    add("|---|---|---|---|")
    for source, url, event_date, retrieved in d["sources"]:
        add(f"| {source} | {url} | {event_date or '—'} | {retrieved[:10]} |")
    add("")
    add("_Даты события, публикации и загрузки хранятся раздельно; расчётные допущения "
        "помечены в модели и доступны для изменения._")
    return "\n".join(lines)
