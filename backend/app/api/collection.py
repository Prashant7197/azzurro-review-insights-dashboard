from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import ApiError, ensure_property, operation_errors
from app.collectors import COLLECTABLE_SOURCES, source_statuses
from app.db import get_db
from app.models import RUN_STATUSES, SOURCES, CollectionRun, Review
from app.schemas import ORIGINS, CollectionRunOut, CollectionSummaryOut, Page, SourceStatusOut
from app.services.ingestion import ingest

router = APIRouter(prefix="/collection", tags=["collection"])


@router.get("/runs", response_model=Page[CollectionRunOut])
def list_runs(
    source: Literal[SOURCES] | None = None,  # type: ignore[valid-type]
    status: Literal[RUN_STATUSES] | None = None,  # type: ignore[valid-type]
    property_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Import and collection history, newest first."""
    ensure_property(db, property_id)
    stmt = select(CollectionRun)
    if source:
        stmt = stmt.where(CollectionRun.source == source)
    if status:
        stmt = stmt.where(CollectionRun.status == status)
    if property_id is not None:
        stmt = stmt.where(CollectionRun.property_id == property_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(CollectionRun.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/summary", response_model=CollectionSummaryOut)
def summary(db: Session = Depends(get_db)):
    """Stored reviews by origin, the latest successful runs and totals across all runs."""
    by_source = dict(db.execute(select(Review.source, func.count()).group_by(Review.source)).tuples().all())
    by_origin = {"file_import": 0, "automatic": 0, "demo": 0}
    for source, n in by_source.items():
        by_origin[ORIGINS[source]] += n

    def last_ok(sources: tuple[str, ...] | None = None):
        stmt = select(CollectionRun).where(CollectionRun.status.in_(("succeeded", "partial")))
        if sources:
            stmt = stmt.where(CollectionRun.source.in_(sources))
        return db.scalar(stmt.order_by(CollectionRun.finished_at.desc(), CollectionRun.id.desc()).limit(1))

    runs, received, inserted, updated, duplicates, failed = db.execute(
        select(
            func.count(CollectionRun.id),
            *(func.coalesce(func.sum(c), 0) for c in (
                CollectionRun.records_received, CollectionRun.inserted, CollectionRun.updated,
                CollectionRun.duplicates, CollectionRun.failed,
            )),
        )
    ).one()
    return {
        "total_reviews": sum(by_source.values()),
        "reviews_by_origin": by_origin,
        "last_successful_run": last_ok(),
        "last_successful_import": last_ok(("csv", "json")),
        "last_successful_collection": last_ok(("booking_api", "playwright")),
        "totals": {"runs": runs, "records_received": received, "inserted": inserted, "updated": updated,
                   "duplicates": duplicates, "failed": failed},
    }


@router.get("/runs/{run_id}", response_model=CollectionRunOut)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(CollectionRun, run_id)
    if run is None:
        raise ApiError(404, "run_not_found", f"Collection run {run_id} does not exist.")
    return run


@router.get("/sources", response_model=list[SourceStatusOut])
def list_sources():
    """Every review source and, for disabled ones, why."""
    return source_statuses()


@router.post("/sources/{source}/collect", response_model=CollectionRunOut, status_code=201)
def collect(source: str, property_id: int | None = None, db: Session = Depends(get_db)):
    """Trigger an API/automation collector. Returns 403/503 while the source is not authorised/configured."""
    if source not in COLLECTABLE_SOURCES:
        raise ApiError(
            404, "unknown_source", f"'{source}' cannot be collected on demand.", sorted(COLLECTABLE_SOURCES)
        )
    ensure_property(db, property_id)
    with operation_errors():
        return ingest(db, COLLECTABLE_SOURCES[source](), triggered_by="api", property_id=property_id)
