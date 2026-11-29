"""CLI радара."""

from __future__ import annotations

import argparse
import json
import sys

from .config import load_config
from .pipeline import run
from .sources import probe_jrct


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description="Радар перспективных лекарственных молекул")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Полный проход: загрузка, сборка, дифф, выпуск, досье")
    run_p.add_argument("--no-fetch", action="store_true", help="Использовать локальные снимки")
    run_p.add_argument("--slice", action="append", dest="slices", help="Ограничить набор срезов")
    run_p.add_argument("--feed-size", type=int, default=None)
    run_p.add_argument("--dossier-size", type=int, default=None)

    sub.add_parser("status", help="Проверить доступность источников")

    args = parser.parse_args(argv)
    if args.command == "status":
        status = probe_jrct()
        cfg = load_config()
        print(json.dumps({"jrct": status.__dict__, "config_slices": cfg["slices"]}, ensure_ascii=False, indent=2))
        return 0

    result = run(
        slice_ids=args.slices,
        fetch=not args.no_fetch,
        feed_size=args.feed_size,
        dossier_size=args.dossier_size,
    )
    report = result["report"]
    print(f"Срезы: {', '.join(s['id'] for s in report['slices'])}")
    print(f"Событий: {report['slices'][-1]['counts']['events']}, "
          f"молекул: {report['slices'][-1]['counts']['molecules']}")
    print(f"Проверки качества: {'OK' if report['quality']['all_passed'] else 'ЕСТЬ ЗАМЕЧАНИЯ'}")
    print("Выпуск:")
    for item in result["feed"]:
        print(f"  {item['score']:>5}  {item['display_name']:<32} {item['max_phase']:<4} "
              f"{item['therapeutic_area']:<15} {item['n_events']} иссл.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
