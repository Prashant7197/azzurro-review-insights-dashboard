"""Command-line tasks.

    python -m app.cli migrate                          # same as `alembic upgrade head`
    python -m app.cli seed-synthetic [--weeks 26] [--seed 42] [--replace]
    python -m app.cli import path/to/reviews.csv [--property olympic-paddington]
    python -m app.cli collect booking_api|playwright
    python -m app.cli reanalyze [--property <id|slug|name>] [--only-missing]
"""

import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy import delete, func, select

from app.collectors import COLLECTABLE_SOURCES
from app.collectors.base import SourceError
from app.collectors.file_import import FileImportSource
from app.collectors.synthetic import SyntheticSource
from app.db import OperationInProgress, SessionLocal, run_migrations
from app.models import CollectionRun, Review
from app.services.analysis import reanalyse
from app.services.analysis.rules import get_rules
from app.services.ingestion import PropertyResolver, UnknownProperty, ingest


def _print_run(run: CollectionRun) -> None:
    print(
        f"Run #{run.id} [{run.source}] {run.status}: received={run.records_received} "
        f"inserted={run.inserted} updated={run.updated} duplicates={run.duplicates} failed={run.failed}"
    )
    for err in (run.errors or [])[:10]:
        print(f"  row {err.get('row')}: {err.get('message')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="Apply database migrations (creates tables and the four properties)")

    seed = sub.add_parser("seed-synthetic", help="Load clearly-labelled synthetic demo reviews")
    seed.add_argument("--weeks", type=int, default=26)
    seed.add_argument("--seed", type=int, default=42)
    seed.add_argument("--replace", action="store_true", help="Delete existing synthetic reviews first")
    seed.add_argument("--if-empty", action="store_true", help="Only seed when the database has no reviews")

    imp = sub.add_parser("import", help="Import a CSV or JSON review file")
    imp.add_argument("path", type=Path)
    imp.add_argument("--property", help="Property id, slug or name for rows without one")

    col = sub.add_parser("collect", help="Run an API/automation collector")
    col.add_argument("source", choices=sorted(COLLECTABLE_SOURCES))

    rea = sub.add_parser("reanalyze", help="Re-run rule-based analysis (e.g. after editing rules.json)")
    rea.add_argument("--property", help="Limit to one property (id, slug or name)")
    rea.add_argument("--only-missing", action="store_true", help="Skip reviews already analysed with current rules")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    if args.command == "migrate":
        run_migrations()
        print("Database is at the latest migration.")
        return 0

    with SessionLocal() as db:
        try:
            if args.command == "seed-synthetic":
                if args.if_empty and db.scalar(select(func.count()).select_from(Review)):
                    print("Database already has reviews; demo data not added.")
                    return 0
                if args.replace:
                    deleted = db.execute(delete(Review).where(Review.source == "synthetic")).rowcount
                    db.commit()
                    print(f"Deleted {deleted} synthetic reviews.")
                _print_run(ingest(db, SyntheticSource(weeks=args.weeks, seed=args.seed), triggered_by="cli"))
            elif args.command == "import":
                property_id = PropertyResolver(db).resolve(args.property, None) if args.property else None
                source = FileImportSource(args.path.read_bytes(), args.path.name)
                _print_run(ingest(db, source, triggered_by="cli", file_name=args.path.name, property_id=property_id))
            elif args.command == "collect":
                _print_run(ingest(db, COLLECTABLE_SOURCES[args.source](), triggered_by="cli"))
            elif args.command == "reanalyze":
                property_id = PropertyResolver(db).resolve(args.property, None) if args.property else None
                count = reanalyse(db, property_id=property_id, only_missing=args.only_missing)
                print(f"Analysed {count} reviews with rules {get_rules().version}.")
        except (SourceError, OperationInProgress, UnknownProperty, FileNotFoundError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
