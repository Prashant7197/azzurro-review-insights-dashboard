"""Single ingestion path for every review source.

normalise -> validate -> identify property -> de-duplicate -> insert/update
-> rule-based analysis -> collection_run record.

* De-duplication uses the source review ID when present (property + source +
  external_id) and a deterministic SHA-256 content fingerprint otherwise.
* A known review whose content changed is updated and re-analysed.
* The whole run is one transaction under the shared write lock, so imports
  never interleave. If a run fails, its reviews are rolled back and a 'failed'
  collection run is still recorded with the error.
"""

import hashlib
import logging
import re
from datetime import UTC, date, datetime

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.collectors.base import RawRecord, RawReview, ReviewSource, SourceError
from app.db import acquire_write_lock
from app.models import CollectionRun, Property, Review
from app.services.analysis import analyse_review

logger = logging.getLogger("azzurro.ingestion")

MAX_STORED_ERRORS = 100
CONTENT_FIELDS = (
    "review_date", "submitted_at", "score", "title", "liked_text", "disliked_text",
    "reviewer_name", "reviewer_country", "traveler_type", "room_type", "language",
)
_BOOKING_SLUG_RE = re.compile(r"booking\.com/hotel/[a-z]{2}/([a-z0-9-]+?)(?:\.[a-z-]+)?\.html", re.IGNORECASE)


class UnknownProperty(Exception):
    code = "unknown_property"


def _norm(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def content_hash(property_id: int, r: RawReview) -> str:
    """Deterministic fingerprint; whitespace and letter case do not change it."""
    parts = [
        str(property_id), r.review_date.isoformat(), f"{r.score:.1f}",
        _norm(r.liked_text), _norm(r.disliked_text), _norm(r.title), _norm(r.reviewer_name),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


class PropertyResolver:
    """Match a property by id, slug, name, alias or Booking.com URL."""

    def __init__(self, db: Session):
        self.by_key: dict[str, int] = {}
        for p in db.scalars(select(Property)):
            for key in (str(p.id), p.slug, p.name, p.booking_url, *(p.aliases or [])):
                if key:
                    self.by_key[_norm(key)] = p.id

    def resolve(self, value: str | None, default: int | None) -> int:
        if value is None:
            if default is None:
                raise UnknownProperty("No property in the row and none chosen for the import.")
            return default
        pid = self.by_key.get(_norm(value))
        if pid is None and (m := _BOOKING_SLUG_RE.search(value)):
            pid = self.by_key.get(m.group(1).lower())
        if pid is None:
            raise UnknownProperty(f"Unknown property '{value}'.")
        if default is not None and pid != default:
            raise UnknownProperty(f"Row is for a different property ('{value}') than the one chosen for the import.")
        return pid


def last_watermark(db: Session, source: str, property_id: int | None) -> date | None:
    """Newest review date seen by earlier successful runs of this source (for incremental collectors)."""
    return db.scalar(
        select(func.max(CollectionRun.watermark)).where(
            CollectionRun.source == source,
            CollectionRun.property_id.is_(None) if property_id is None else CollectionRun.property_id == property_id,
            CollectionRun.status.in_(("succeeded", "partial")),
        )
    )


def _finish(run: CollectionRun, status: str) -> None:
    run.status = status
    run.finished_at = datetime.now(UTC)


def _record_failed_run(db: Session, source: str, status: str, message: str, **fields) -> CollectionRun | None:
    """Best effort: if the database itself is down this cannot be recorded, only logged."""
    try:
        run = CollectionRun(source=source, errors=[{"row": None, "field": None, "message": message}], **fields)
        _finish(run, status)
        db.add(run)
        db.commit()
        return run
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Could not record %s collection run for source %s", status, source)
        return None


def ingest(
    db: Session,
    source: ReviewSource,
    *,
    triggered_by: str = "api",
    file_name: str | None = None,
    property_id: int | None = None,
) -> CollectionRun:
    """Run one collection/import and return the finished CollectionRun.

    Raises OperationInProgress if another import/analysis holds the lock, and
    SourceError for rejected or unreadable sources (a run is still recorded).
    """
    run_fields = {"property_id": property_id, "triggered_by": triggered_by, "file_name": file_name}
    acquire_write_lock(db)

    status = source.status()
    if not status.enabled:
        db.rollback()
        _record_failed_run(db, source.name, "rejected", status.reason or "Source disabled.", **run_fields)
        logger.warning("Rejected collection from disabled source %s: %s", source.name, status.reason)
        raise source_error_for(source)

    run = CollectionRun(source=source.name, status="running", **run_fields)
    db.add(run)
    db.flush()

    resolver = PropertyResolver(db)
    errors: list[dict] = []
    watermark: date | None = None

    def fail(row: int | None, message: str, field: str | None = None) -> None:
        run.failed += 1
        if len(errors) < MAX_STORED_ERRORS:
            errors.append({"row": row, "field": field, "message": message})

    try:
        for record in source.fetch(since=last_watermark(db, source.name, property_id)):
            run.records_received += 1
            if "__error__" in record.data:
                fail(record.row, record.data["__error__"])
                continue
            try:
                raw = RawReview.from_record(record.data)
                pid = resolver.resolve(raw.property, property_id)
            except ValidationError as exc:
                problems = validation_problems(exc)
                message = "; ".join(f"{f}: {m}" for f, m in problems)
                fail(record.row, message, problems[0][0] if problems else None)
                continue
            except UnknownProperty as exc:
                fail(record.row, str(exc), "property")
                continue

            _upsert(db, run, pid, raw, record)
            watermark = max(watermark, raw.review_date) if watermark else raw.review_date
    except SourceError as exc:
        db.rollback()
        _record_failed_run(db, source.name, "failed", str(exc), **run_fields)
        logger.warning("Collection from %s failed: %s", source.name, exc)
        raise
    except Exception:
        db.rollback()
        logger.exception("Unexpected error while importing from %s; the import was rolled back", source.name)
        _record_failed_run(db, source.name, "failed", "Unexpected error during import; nothing was saved.", **run_fields)
        raise

    run.errors = errors
    run.watermark = watermark
    stored = run.inserted + run.updated + run.duplicates
    if run.records_received == 0:
        run.errors = [{"row": None, "field": None, "message": "No reviews found in the source."}]
        _finish(run, "failed")
    elif run.failed and not stored:
        _finish(run, "failed")
    elif run.failed:
        _finish(run, "partial")
    else:
        _finish(run, "succeeded")
    db.commit()
    logger.info(
        "Run %s [%s] %s: received=%d inserted=%d updated=%d duplicates=%d failed=%d",
        run.id, run.source, run.status, run.records_received, run.inserted, run.updated, run.duplicates, run.failed,
    )
    return run


def validation_problems(exc: ValidationError) -> list[tuple[str, str]]:
    return [
        (".".join(str(p) for p in e["loc"]), e["msg"].removeprefix("Value error, ")) for e in exc.errors()
    ]


def classify(db: Session, source: str, property_id: int, raw: RawReview, digest: str) -> tuple[str, Review | None]:
    """Decide what storing this review would do: ("new"|"update"|"duplicate", existing review)."""
    existing = None
    if raw.external_id:
        existing = db.scalar(
            select(Review).where(
                Review.property_id == property_id,
                Review.source == source,
                Review.external_id == raw.external_id,
            )
        )
    if existing is not None:
        if existing.content_hash == digest:
            return "duplicate", existing
        clash = db.scalar(
            select(Review.id).where(
                Review.property_id == property_id, Review.content_hash == digest, Review.id != existing.id
            )
        )
        return ("duplicate", existing) if clash else ("update", existing)
    if db.scalar(select(Review.id).where(Review.property_id == property_id, Review.content_hash == digest)):
        return "duplicate", None
    return "new", None


def _upsert(db: Session, run: CollectionRun, property_id: int, raw: RawReview, record: RawRecord) -> None:
    digest = content_hash(property_id, raw)
    outcome, existing = classify(db, run.source, property_id, raw, digest)
    if outcome == "duplicate":
        run.duplicates += 1
        return
    if outcome == "update" and existing is not None:
        for f in CONTENT_FIELDS:
            setattr(existing, f, getattr(raw, f))
        existing.content_hash = digest
        existing.raw_data = record.raw or None
        existing.last_run_id = run.id
        db.flush()
        analyse_review(db, existing)
        run.updated += 1
        return

    review = Review(
        property_id=property_id,
        source=run.source,
        external_id=raw.external_id,
        content_hash=digest,
        first_run_id=run.id,
        last_run_id=run.id,
        raw_data=record.raw or None,
        **{f: getattr(raw, f) for f in CONTENT_FIELDS},
    )
    db.add(review)
    db.flush()
    analyse_review(db, review)
    run.inserted += 1


def preview(db: Session, source: ReviewSource, *, property_id: int | None = None, max_rows: int = 200) -> dict:
    """Validate a source and report what importing it would do, without writing anything.

    Uses the same validation, property matching and duplicate rules as ingest(),
    including duplicates repeated within the same file.
    """
    resolver = PropertyResolver(db)
    names = dict(db.execute(select(Property.id, Property.name)).tuples().all())
    counts = {"new": 0, "update": 0, "duplicate": 0, "invalid": 0}
    seen_ids: dict[tuple[int, str], str] = {}
    seen_hashes: set[tuple[int, str]] = set()
    rows: list[dict] = []
    total = 0

    for record in source.fetch():
        total += 1
        row: dict = {"row": record.row, "errors": []}
        try:
            if "__error__" in record.data:
                raise UnknownProperty(record.data["__error__"])
            raw = RawReview.from_record(record.data)
            pid = resolver.resolve(raw.property, property_id)
        except ValidationError as exc:
            row.update(status="invalid", errors=[{"field": f, "message": m} for f, m in validation_problems(exc)])
        except UnknownProperty as exc:
            row.update(status="invalid", errors=[{"field": "property", "message": str(exc)}])
        else:
            digest = content_hash(pid, raw)
            key = (pid, raw.external_id) if raw.external_id else None
            if (pid, digest) in seen_hashes:
                status = "duplicate"
            elif key and key in seen_ids:
                status = "update"
            else:
                status, _ = classify(db, source.name, pid, raw, digest)
            seen_hashes.add((pid, digest))
            if key:
                seen_ids[key] = digest
            row.update(
                status=status,
                property_id=pid,
                property_name=names.get(pid),
                review_date=raw.review_date,
                score=raw.score,
                title=raw.title,
                liked_text=raw.liked_text,
                disliked_text=raw.disliked_text,
                reviewer_country=raw.reviewer_country,
            )
        counts[row["status"]] += 1
        if len(rows) < max_rows:
            rows.append(row)

    return {
        "total_rows": total,
        "valid": total - counts["invalid"],
        "new": counts["new"],
        "updates": counts["update"],
        "duplicates": counts["duplicate"],
        "invalid": counts["invalid"],
        "rows": rows,
        "truncated": total > len(rows),
    }


def source_error_for(source: ReviewSource) -> SourceError:
    """Ask the source to fetch so it raises its own specific refusal."""
    try:
        next(iter(source.fetch()), None)
    except SourceError as exc:
        return exc
    return SourceError(source.status().reason or "Source is disabled.")
