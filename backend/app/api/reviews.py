from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api import ApiError, check_range, ensure_property, operation_errors
from app.collectors.base import ImportFormatError
from app.collectors.file_import import FileImportSource
from app.config import get_settings
from app.db import get_db
from app.models import Review, ReviewAnalysis, ReviewTopic
from app.schemas import (
    AnalyzeOut,
    AnalyzeRequest,
    CollectionRunOut,
    ImportPreviewOut,
    Page,
    ReviewDetailOut,
    ReviewOut,
)
from app.services.analysis import METHOD, reanalyse
from app.services.analysis.rules import get_rules
from app.services.analysis.topics import topic_labels
from app.services.ingestion import ingest, preview

router = APIRouter(prefix="/reviews", tags=["reviews"])

SORTS = {
    "newest": (Review.review_date.desc(), Review.id.desc()),
    "oldest": (Review.review_date.asc(), Review.id.asc()),
    "highest": (Review.score.desc(), Review.review_date.desc(), Review.id.desc()),
    "lowest": (Review.score.asc(), Review.review_date.desc(), Review.id.desc()),
}


def _analysis_join():
    return and_(ReviewAnalysis.review_id == Review.id, ReviewAnalysis.method == METHOD)


def _base_fields(r: Review, a: ReviewAnalysis | None, topics: list[dict]) -> dict:
    return {
        "id": r.id,
        "property_id": r.property_id,
        "property_name": r.property.name,
        "review_date": r.review_date,
        "score": r.score,
        "title": r.title,
        "liked_text": r.liked_text,
        "disliked_text": r.disliked_text,
        "reviewer_name": r.reviewer_name,
        "reviewer_country": r.reviewer_country,
        "traveler_type": r.traveler_type,
        "room_type": r.room_type,
        "language": r.language,
        "source": r.source,
        "external_id": r.external_id,
        "is_synthetic": r.is_synthetic,
        "sentiment": a.sentiment if a else None,
        "sentiment_score": a.sentiment_score if a else None,
        "topics": topics,
    }


@router.get("", response_model=Page[ReviewOut])
def list_reviews(
    property_id: int | None = None,
    sentiment: Literal["positive", "neutral", "mixed", "negative"] | None = None,
    topic: str | None = None,
    polarity: Literal["positive", "negative"] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_score: float | None = Query(None, ge=1, le=10),
    max_score: float | None = Query(None, ge=1, le=10),
    q: str | None = Query(None, max_length=200, description="Search title, liked and disliked text"),
    sort: Literal["newest", "oldest", "highest", "lowest"] = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    ensure_property(db, property_id)
    labels = topic_labels()
    if topic is not None and topic not in labels:
        raise ApiError(422, "unknown_topic", f"Unknown topic '{topic}'.", sorted(labels))
    if polarity is not None and topic is None:
        raise ApiError(422, "polarity_requires_topic", "polarity can only be used together with topic.")
    check_range(date_from, date_to)
    if min_score is not None and max_score is not None and min_score > max_score:
        raise ApiError(422, "invalid_score_range", "min_score must be less than or equal to max_score.")

    stmt = select(Review, ReviewAnalysis).outerjoin(ReviewAnalysis, _analysis_join())
    if property_id is not None:
        stmt = stmt.where(Review.property_id == property_id)
    if date_from:
        stmt = stmt.where(Review.review_date >= date_from)
    if date_to:
        stmt = stmt.where(Review.review_date <= date_to)
    if min_score is not None:
        stmt = stmt.where(Review.score >= min_score)
    if max_score is not None:
        stmt = stmt.where(Review.score <= max_score)
    if sentiment:
        stmt = stmt.where(ReviewAnalysis.sentiment == sentiment)
    if topic:
        topic_filter = [ReviewTopic.analysis_id == ReviewAnalysis.id, ReviewTopic.topic == topic]
        if polarity:
            topic_filter.append(ReviewTopic.polarity == polarity)
        stmt = stmt.where(select(ReviewTopic.id).where(*topic_filter).exists())
    if q and q.strip():
        like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                Review.title.ilike(like, escape="\\"),
                Review.liked_text.ilike(like, escape="\\"),
                Review.disliked_text.ilike(like, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.options(selectinload(Review.property))
        .order_by(*SORTS[sort])
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    analysis_ids = [a.id for _, a in rows if a is not None]
    topics_by_analysis: dict[int, list[dict]] = {}
    if analysis_ids:
        for t in db.scalars(
            select(ReviewTopic).where(ReviewTopic.analysis_id.in_(analysis_ids)).order_by(ReviewTopic.topic)
        ):
            topics_by_analysis.setdefault(t.analysis_id, []).append(
                {"topic": t.topic, "label": labels.get(t.topic, t.topic), "polarity": t.polarity}
            )

    items = [_base_fields(r, a, topics_by_analysis.get(a.id, []) if a else []) for r, a in rows]
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/{review_id}", response_model=ReviewDetailOut)
def get_review(review_id: int, db: Session = Depends(get_db)):
    """One review with its original content, raw source record and full analysis."""
    row = db.execute(
        select(Review, ReviewAnalysis)
        .outerjoin(ReviewAnalysis, _analysis_join())
        .where(Review.id == review_id)
        .options(selectinload(Review.property), selectinload(ReviewAnalysis.topics))
    ).first()
    if row is None:
        raise ApiError(404, "review_not_found", f"Review {review_id} does not exist.")
    r, a = row
    labels = topic_labels()
    topics = [
        {"topic": t.topic, "label": labels.get(t.topic, t.topic), "polarity": t.polarity,
         "matched_terms": t.matched_terms}
        for t in sorted(a.topics, key=lambda t: (t.topic, t.polarity))
    ] if a else []
    analysis = None
    if a is not None:
        analysis = {
            "method": a.method, "version": a.version, "sentiment": a.sentiment,
            "sentiment_score": a.sentiment_score, "details": a.details or {}, "analyzed_at": a.analyzed_at,
            "topics": topics,
        }
    return {
        **_base_fields(r, a, [{k: t[k] for k in ("topic", "label", "polarity")} for t in topics]),
        "submitted_at": r.submitted_at,
        "content_hash": r.content_hash,
        "first_run_id": r.first_run_id,
        "last_run_id": r.last_run_id,
        "raw_data": r.raw_data,
        "created_at": r.created_at,
        "updated_at": r.updated_at,
        "analysis": analysis,
    }


def _file_source(db: Session, file: UploadFile, property_id: int | None) -> FileImportSource:
    ensure_property(db, property_id)
    limit = get_settings().max_upload_bytes
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise ApiError(413, "file_too_large", f"Files must be under {limit // (1024 * 1024)} MB.")
    try:
        return FileImportSource(content, file.filename or "upload")
    except ImportFormatError as exc:
        raise ApiError(422, exc.code, str(exc)) from exc


@router.post("/import/preview", response_model=ImportPreviewOut)
def preview_import(
    file: UploadFile = File(..., description="CSV or JSON review export"),
    property_id: int | None = Form(None, description="Property for rows that do not name one"),
    db: Session = Depends(get_db),
):
    """Validate a file and show what importing it would do (new / update / duplicate / invalid). Nothing is saved."""
    source = _file_source(db, file, property_id)
    with operation_errors():
        result = preview(db, source, property_id=property_id)
    return {"file_name": file.filename or "upload", **result}


@router.post("/import", response_model=CollectionRunOut, status_code=201)
def import_reviews(
    file: UploadFile = File(..., description="CSV or JSON review export"),
    property_id: int | None = Form(None, description="Property for rows that do not name one"),
    db: Session = Depends(get_db),
):
    """Import a review file. Duplicates are skipped and changed reviews updated; returns the collection run.

    Sync endpoints: FastAPI runs them in a worker thread, so blocking DB work never stalls the event loop.
    """
    source = _file_source(db, file, property_id)
    with operation_errors():
        return ingest(db, source, triggered_by="api", file_name=file.filename, property_id=property_id)


@router.post("/analyze", response_model=AnalyzeOut)
def analyze_reviews(body: AnalyzeRequest, db: Session = Depends(get_db)):
    """Re-run rule-based analysis (e.g. after editing rules.json). Original review content is not changed."""
    ensure_property(db, body.property_id)
    with operation_errors():
        count = reanalyse(
            db, property_id=body.property_id, review_ids=body.review_ids, only_missing=body.only_missing
        )
    return {"analysed": count, "rules_version": get_rules().version}
