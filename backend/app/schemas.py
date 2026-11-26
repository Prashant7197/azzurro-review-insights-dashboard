from datetime import date, datetime
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, computed_field


def _round(digits: int):
    return PlainSerializer(lambda v: None if v is None else round(float(v), digits), return_type=float | None)


Rating = Annotated[float | None, _round(2)]
Percent = Annotated[float | None, _round(1)]
Score = Annotated[float | None, _round(3)]
SentimentLabel = Literal["positive", "neutral", "mixed", "negative"]
T = TypeVar("T")


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(Out, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int


# --- properties ------------------------------------------------------------

class PropertyOut(Out):
    id: int
    name: str
    slug: str
    booking_url: str | None
    aliases: list[str]
    review_count: int = 0


# --- dashboard / analytics ---------------------------------------------------

class PeriodOut(Out):
    start: date
    end: date
    avg_rating: Rating
    review_count: int
    is_partial: bool = False


class SentimentOut(Out):
    analysed: int
    positive: int
    neutral: int
    mixed: int
    negative: int
    positive_pct: Percent
    neutral_pct: Percent
    mixed_pct: Percent
    negative_pct: Percent


class SummaryOut(Out):
    as_of: date
    timezone: str
    property_id: int | None
    contains_synthetic: bool
    current_week: PeriodOut
    previous_week: PeriodOut
    rating_difference: Rating
    rating_pct_change: Percent
    direction: Literal["up", "down", "flat"] | None
    current_week_sentiment: SentimentOut
    previous_week_sentiment: SentimentOut
    total_reviews: int
    overall_avg_rating: Rating


class PropertyPerformanceOut(Out):
    property_id: int
    name: str
    slug: str
    avg_rating: Rating
    review_count: int
    current_week_avg: Rating
    current_week_count: int
    previous_week_avg: Rating
    previous_week_count: int
    rating_difference: Rating
    rating_pct_change: Percent
    direction: Literal["up", "down", "flat"] | None
    sentiment: SentimentOut


class PropertyAnalyticsOut(Out):
    date_from: date
    date_to: date
    as_of: date
    contains_synthetic: bool
    properties: list[PropertyPerformanceOut]


class TrendPointOut(Out):
    period_start: date
    period_end: date
    is_partial: bool
    review_count: int
    avg_rating: Rating
    positive: int
    neutral: int
    mixed: int
    negative: int
    positive_pct: Percent
    negative_pct: Percent


class PeriodTotalsOut(Out):
    review_count: int
    avg_rating: Rating
    sentiment: SentimentOut


class TrendOut(Out):
    granularity: Literal["day", "week"]
    date_from: date
    date_to: date
    property_id: int | None
    contains_synthetic: bool
    totals: PeriodTotalsOut
    points: list[TrendPointOut]


class TopicOut(Out):
    topic: str
    label: str
    mention_count: int
    mention_pct: Percent
    complaint_count: int
    complaint_pct: Percent
    complaint_share_of_mentions: Percent
    share_of_complaining_reviews: Percent
    negative_reviews_mentioning: int
    pct_of_negative_reviews: Percent
    praise_count: int
    praise_pct: Percent


class TopicsOut(Out):
    date_from: date
    date_to: date
    property_id: int | None
    total_reviews: int
    negative_reviews: int
    complaining_reviews: int
    contains_synthetic: bool
    topics: list[TopicOut]


# --- reviews -------------------------------------------------------------------

class ReviewTopicOut(Out):
    topic: str
    label: str
    polarity: Literal["positive", "negative"]


class ReviewTopicDetailOut(ReviewTopicOut):
    matched_terms: list[str]


class ReviewOut(Out):
    id: int
    property_id: int
    property_name: str
    review_date: date
    score: Annotated[float, _round(1)]
    title: str | None
    liked_text: str | None
    disliked_text: str | None
    reviewer_name: str | None
    reviewer_country: str | None
    traveler_type: str | None
    room_type: str | None
    language: str | None
    source: str
    external_id: str | None
    is_synthetic: bool
    sentiment: SentimentLabel | None
    sentiment_score: Score
    topics: list[ReviewTopicOut]


class AnalysisOut(Out):
    method: str
    version: str
    sentiment: SentimentLabel
    sentiment_score: Score
    details: dict[str, Any]
    analyzed_at: datetime
    topics: list[ReviewTopicDetailOut]


class ReviewDetailOut(ReviewOut):
    submitted_at: datetime | None
    content_hash: str
    first_run_id: int | None
    last_run_id: int | None
    raw_data: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    analysis: AnalysisOut | None


class AnalyzeRequest(BaseModel):
    property_id: int | None = None
    review_ids: list[int] | None = Field(default=None, min_length=1, max_length=1000)
    only_missing: bool = Field(
        default=False, description="Only reviews without an analysis from the current rules version"
    )


class AnalyzeOut(BaseModel):
    analysed: int
    rules_version: str


# --- collection ------------------------------------------------------------------

class RunErrorOut(BaseModel):
    row: int | None = None
    field: str | None = None
    message: str


ORIGINS = {"csv": "file_import", "json": "file_import", "booking_api": "automatic", "playwright": "automatic",
           "synthetic": "demo"}


class CollectionRunOut(Out):
    id: int
    source: str
    property_id: int | None
    status: str
    triggered_by: str
    file_name: str | None
    started_at: datetime
    finished_at: datetime | None
    records_received: int
    inserted: int
    updated: int
    duplicates: int
    failed: int
    watermark: date | None
    errors: list[RunErrorOut]

    @computed_field
    @property
    def origin(self) -> Literal["file_import", "automatic", "demo"]:
        """How the data arrived: a file someone uploaded, an automatic collector, or demo data."""
        return ORIGINS[self.source]  # type: ignore[return-value]


class PreviewErrorOut(BaseModel):
    field: str | None
    message: str


class PreviewRowOut(Out):
    row: int
    status: Literal["new", "update", "duplicate", "invalid"]
    property_id: int | None = None
    property_name: str | None = None
    review_date: date | None = None
    score: Annotated[float | None, _round(1)] = None
    title: str | None = None
    liked_text: str | None = None
    disliked_text: str | None = None
    reviewer_country: str | None = None
    errors: list[PreviewErrorOut]


class ImportPreviewOut(Out):
    file_name: str
    total_rows: int
    valid: int
    new: int
    updates: int
    duplicates: int
    invalid: int
    truncated: bool
    rows: list[PreviewRowOut]


class RunTotalsOut(BaseModel):
    runs: int
    records_received: int
    inserted: int
    updated: int
    duplicates: int
    failed: int


class CollectionSummaryOut(BaseModel):
    total_reviews: int
    reviews_by_origin: dict[Literal["file_import", "automatic", "demo"], int]
    last_successful_run: CollectionRunOut | None
    last_successful_import: CollectionRunOut | None
    last_successful_collection: CollectionRunOut | None
    totals: RunTotalsOut


class SourceStatusOut(Out):
    source: str
    enabled: bool
    configured: bool
    reason: str | None

    @computed_field
    @property
    def origin(self) -> Literal["file_import", "automatic", "demo"]:
        return ORIGINS[self.source]  # type: ignore[return-value]
