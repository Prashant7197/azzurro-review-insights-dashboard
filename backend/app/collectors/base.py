"""Common interface for every review source.

A source yields raw records one by one. The ingestion service is the only
place that validates, de-duplicates and stores them, so every source gets
identical behaviour.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.config import get_settings


class SourceError(Exception):
    code = "source_error"


class SourceNotAuthorized(SourceError):
    code = "source_not_authorized"


class SourceNotConfigured(SourceError):
    code = "source_not_configured"


class ImportFormatError(SourceError):
    code = "invalid_import_format"


@dataclass(frozen=True)
class SourceStatus:
    source: str
    enabled: bool
    configured: bool
    reason: str | None = None


@dataclass(frozen=True)
class RawRecord:
    row: int  # 1-based position in the source, used in error reports
    data: dict[str, Any]  # mapped onto RawReview field names
    raw: dict[str, Any] = field(default_factory=dict)  # exactly as delivered, kept for audit


class ReviewSource(ABC):
    name: str

    @abstractmethod
    def status(self) -> SourceStatus: ...

    @abstractmethod
    def fetch(self, since: date | None = None) -> Iterator[RawRecord]:
        """Yield raw records. `since` lets incremental sources skip old reviews."""


SCORE_STEP = Decimal("0.1")


def _blank_to_none(v: Any) -> Any:
    if isinstance(v, str) and not v.strip():
        return None
    return v


class RawReview(BaseModel):
    """A validated review, before it is matched to a property and stored.

    Identifier fields are trimmed; review text is kept exactly as received
    (only text made entirely of whitespace becomes empty).
    """

    property: str | None = None  # id, slug, name, alias or Booking URL; or chosen on the import form
    external_id: str | None = Field(default=None, max_length=200)
    review_date: date
    submitted_at: datetime | None = None
    score: Decimal
    title: str | None = None
    liked_text: str | None = None
    disliked_text: str | None = None
    reviewer_name: str | None = Field(default=None, max_length=200)
    reviewer_country: str | None = Field(default=None, max_length=100)
    traveler_type: str | None = Field(default=None, max_length=50)
    room_type: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=10)

    @field_validator("*", mode="before")
    @classmethod
    def blanks(cls, v: Any) -> Any:
        return _blank_to_none(v)

    @field_validator(
        "property", "external_id", "reviewer_name", "reviewer_country", "traveler_type", "room_type", "language",
        mode="before",
    )
    @classmethod
    def trim(cls, v: Any) -> Any:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return str(v)
        return v.strip() if isinstance(v, str) else v

    @field_validator("score", mode="before")
    @classmethod
    def parse_score(cls, v: Any) -> Any:
        if isinstance(v, bool):
            raise ValueError("Rating must be a number between 1 and 10")
        if isinstance(v, str):
            v = v.strip().replace(",", ".")
        try:
            d = Decimal(str(v))
        except (InvalidOperation, ValueError):
            raise ValueError("Rating must be a number between 1 and 10") from None
        if not d.is_finite():
            raise ValueError("Rating must be a number between 1 and 10")
        return d

    @field_validator("score")
    @classmethod
    def check_score(cls, v: Decimal) -> Decimal:
        if not Decimal(1) <= v <= Decimal(10):
            raise ValueError("Rating must be between 1 and 10")
        if v != v.quantize(SCORE_STEP):
            raise ValueError("Rating can have at most one decimal place")
        return v.quantize(SCORE_STEP)

    @field_validator("review_date", mode="before")
    @classmethod
    def local_date(cls, v: Any) -> Any:
        """Accept a date or a timestamp; timestamps become the Sydney-local date."""
        if isinstance(v, str):
            v = v.strip()
            if len(v) > 10:
                try:
                    v = datetime.fromisoformat(v.replace("Z", "+00:00"))
                except ValueError:
                    raise ValueError("Invalid date; use YYYY-MM-DD or an ISO 8601 timestamp") from None
        if isinstance(v, datetime):
            tz = get_settings().tz
            return (v.astimezone(tz) if v.tzinfo else v.replace(tzinfo=tz)).date()
        return v

    @field_validator("review_date")
    @classmethod
    def not_in_future(cls, v: date) -> date:
        today = datetime.now(get_settings().tz).date()
        if v > today:
            raise ValueError(f"Review date {v.isoformat()} is in the future (today in Sydney is {today.isoformat()})")
        if v.year < 2000:
            raise ValueError("Review date is before 2000")
        return v

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> "RawReview":
        values = dict(data)
        # Keep the original timestamp when a datetime was supplied as the review date.
        raw_date = values.get("review_date")
        if values.get("submitted_at") is None and isinstance(raw_date, str) and len(raw_date.strip()) > 10:
            values["submitted_at"] = raw_date.strip().replace("Z", "+00:00")
        return cls.model_validate(values)
