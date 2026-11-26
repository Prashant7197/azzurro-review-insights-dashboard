"""SQLAlchemy models. Schema changes go through Alembic (backend/migrations)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    REAL,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

SOURCES = ("csv", "json", "synthetic", "booking_api", "playwright")
RUN_STATUSES = ("running", "succeeded", "partial", "failed", "rejected")
SENTIMENTS = ("positive", "neutral", "mixed", "negative")
POLARITIES = ("positive", "negative")
ANALYSIS_METHODS = ("rule",)


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    booking_url: Mapped[str | None] = mapped_column(Text)
    # Other names the property appears under in exports (e.g. its Booking.com listing name).
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    timezone: Mapped[str] = mapped_column(String(64), server_default="Australia/Sydney")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CollectionRun(Base):
    __tablename__ = "collection_runs"
    __table_args__ = (
        CheckConstraint(_in("source", SOURCES), name="source_valid"),
        CheckConstraint(_in("status", RUN_STATUSES), name="status_valid"),
        Index("ix_collection_runs_started_at", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    property_id: Mapped[int | None] = mapped_column(ForeignKey("properties.id"))
    status: Mapped[str] = mapped_column(String(16), default="running")
    triggered_by: Mapped[str] = mapped_column(String(16), default="api")
    file_name: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_received: Mapped[int] = mapped_column(Integer, default=0)
    inserted: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    watermark: Mapped[date | None] = mapped_column(Date)
    errors: Mapped[list] = mapped_column(JSONB, default=list)


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("property_id", "source", "external_id", name="uq_reviews_external"),
        UniqueConstraint("property_id", "content_hash", name="uq_reviews_content"),
        CheckConstraint("score BETWEEN 1 AND 10", name="score_range"),
        CheckConstraint(_in("source", SOURCES), name="source_valid"),
        Index("ix_reviews_property_date", "property_id", "review_date"),
        Index("ix_reviews_review_date", "review_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.id"))
    source: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str | None] = mapped_column(String(200))
    content_hash: Mapped[str] = mapped_column(String(64))
    first_run_id: Mapped[int | None] = mapped_column(ForeignKey("collection_runs.id", ondelete="SET NULL"))
    last_run_id: Mapped[int | None] = mapped_column(ForeignKey("collection_runs.id", ondelete="SET NULL"))
    review_date: Mapped[date] = mapped_column(Date)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    score: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    # Review text is stored exactly as received.
    title: Mapped[str | None] = mapped_column(Text)
    liked_text: Mapped[str | None] = mapped_column(Text)
    disliked_text: Mapped[str | None] = mapped_column(Text)
    reviewer_name: Mapped[str | None] = mapped_column(String(200))
    reviewer_country: Mapped[str | None] = mapped_column(String(100))
    traveler_type: Mapped[str | None] = mapped_column(String(50))
    room_type: Mapped[str | None] = mapped_column(String(200))
    language: Mapped[str | None] = mapped_column(String(10))
    # The record exactly as the source delivered it (all columns, before mapping).
    raw_data: Mapped[dict | None] = mapped_column(JSONB)
    is_synthetic: Mapped[bool] = mapped_column(Computed("source = 'synthetic'", persisted=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    property: Mapped[Property] = relationship()
    analyses: Mapped[list["ReviewAnalysis"]] = relationship(
        back_populates="review", cascade="all, delete-orphan", passive_deletes=True
    )


class ReviewAnalysis(Base):
    __tablename__ = "review_analyses"
    __table_args__ = (
        UniqueConstraint("review_id", "method", name="uq_review_analyses_review_method"),
        CheckConstraint(_in("method", ANALYSIS_METHODS), name="method_valid"),
        CheckConstraint(_in("sentiment", SENTIMENTS), name="sentiment_valid"),
        CheckConstraint("sentiment_score BETWEEN -1 AND 1", name="sentiment_score_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(16))
    version: Mapped[str] = mapped_column(String(64))
    sentiment: Mapped[str] = mapped_column(String(16))
    sentiment_score: Mapped[float] = mapped_column(REAL)
    # Intermediate values (rating part, text part, praise/complaint evidence) for explainability.
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    review: Mapped[Review] = relationship(back_populates="analyses")
    topics: Mapped[list["ReviewTopic"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True
    )


class ReviewTopic(Base):
    __tablename__ = "review_topics"
    __table_args__ = (
        UniqueConstraint("analysis_id", "topic", "polarity", name="uq_review_topics_analysis_topic"),
        CheckConstraint(_in("polarity", POLARITIES), name="polarity_valid"),
        Index("ix_review_topics_topic_polarity", "topic", "polarity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("review_analyses.id", ondelete="CASCADE"))
    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    topic: Mapped[str] = mapped_column(String(50))
    polarity: Mapped[str] = mapped_column(String(16))
    matched_terms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)

    analysis: Mapped[ReviewAnalysis] = relationship(back_populates="topics")
