"""CSV and JSON review imports.

Accepted columns / keys (case-insensitive, common aliases in brackets):
  required: review_date [date, stay_date, submitted_at], score [rating]
  property: property [property_slug, property_name, hotel, property_id] —
            optional when a property is chosen on the import form
  optional: external_id [id, review_id, booking_review_id], title, liked_text [liked, positive,
            positive_text], disliked_text [disliked, negative, negative_text],
            reviewer_name [name, reviewer], reviewer_country [country],
            traveler_type [traveller_type, guest_type], room_type [room], language
JSON may be a list of objects or {"reviews": [...]}.
"""

import csv
import io
import json
from collections.abc import Iterator
from datetime import date
from typing import Any

from app.collectors.base import ImportFormatError, RawRecord, ReviewSource, SourceStatus

ALIASES: dict[str, str] = {
    "date": "review_date", "stay_date": "review_date", "review_date": "review_date",
    "submitted_at": "submitted_at", "created_at": "submitted_at",
    "score": "score", "rating": "score", "review_score": "score",
    "property": "property", "property_slug": "property", "property_name": "property",
    "hotel": "property", "property_id": "property", "hotel_name": "property",
    "external_id": "external_id", "id": "external_id", "review_id": "external_id",
    "booking_review_id": "external_id", "hotel_url": "property", "booking_url": "property",
    "title": "title", "review_title": "title",
    "liked_text": "liked_text", "liked": "liked_text", "positive": "liked_text",
    "positive_text": "liked_text", "pros": "liked_text",
    "disliked_text": "disliked_text", "disliked": "disliked_text", "negative": "disliked_text",
    "negative_text": "disliked_text", "cons": "disliked_text",
    "reviewer_name": "reviewer_name", "name": "reviewer_name", "reviewer": "reviewer_name",
    "guest_name": "reviewer_name",
    "reviewer_country": "reviewer_country", "country": "reviewer_country",
    "traveler_type": "traveler_type", "traveller_type": "traveler_type", "guest_type": "traveler_type",
    "room_type": "room_type", "room": "room_type",
    "language": "language", "lang": "language",
}
REQUIRED = {"score"}
DATE_FIELDS = {"review_date", "submitted_at"}


def _canonical(key: str) -> str | None:
    return ALIASES.get(key.strip().lower().replace(" ", "_").replace("-", "_"))


def _normalise(raw: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key is None:
            continue
        canonical = _canonical(str(key))
        if canonical and out.get(canonical) in (None, ""):
            out[canonical] = value
    if out.get("review_date") in (None, "") and out.get("submitted_at"):
        out["review_date"] = out["submitted_at"]
    return out


def _check_columns(columns: set[str]) -> None:
    missing = REQUIRED - columns
    if not columns & DATE_FIELDS:
        missing.add("review_date")
    if missing:
        raise ImportFormatError(f"Missing required column(s): {', '.join(sorted(missing))}.")


class FileImportSource(ReviewSource):
    def __init__(self, content: bytes, file_name: str):
        self.content = content
        self.file_name = file_name
        lower = file_name.lower()
        if lower.endswith(".csv"):
            self.name = "csv"
        elif lower.endswith(".json"):
            self.name = "json"
        else:
            raise ImportFormatError("Only .csv and .json files are supported.")

    def status(self) -> SourceStatus:
        return SourceStatus(self.name, enabled=True, configured=True)

    def _text(self) -> str:
        try:
            return self.content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ImportFormatError("File must be UTF-8 encoded.") from exc

    def fetch(self, since: date | None = None) -> Iterator[RawRecord]:
        # Files are always read in full; duplicates are removed during ingestion.
        if self.name == "csv":
            yield from self._csv()
        else:
            yield from self._json()

    def _csv(self) -> Iterator[RawRecord]:
        reader = csv.DictReader(io.StringIO(self._text()))
        if not reader.fieldnames:
            raise ImportFormatError("The CSV file is empty.")
        _check_columns({c for f in reader.fieldnames if f and (c := _canonical(f))})
        for i, row in enumerate(reader, start=1):
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # skip blank lines
            raw = {k: v for k, v in row.items() if k is not None}
            if None in row:  # more cells than header columns
                raw["_extra_cells"] = row[None]
            yield RawRecord(i, _normalise(raw), raw)

    def _json(self) -> Iterator[RawRecord]:
        try:
            payload = json.loads(self._text())
        except json.JSONDecodeError as exc:
            raise ImportFormatError(f"Invalid JSON: {exc.msg} (line {exc.lineno}).") from exc
        if isinstance(payload, dict):
            payload = payload.get("reviews")
        if not isinstance(payload, list):
            raise ImportFormatError('JSON must be a list of reviews or {"reviews": [...]}.')
        if payload:
            first = payload[0]
            if not isinstance(first, dict):
                raise ImportFormatError("Each review must be a JSON object.")
            _check_columns({c for k in first if (c := _canonical(str(k)))})
        for i, item in enumerate(payload, start=1):
            if not isinstance(item, dict):
                yield RawRecord(i, {"__error__": "Review must be a JSON object."})
                continue
            yield RawRecord(i, _normalise(item), item)
