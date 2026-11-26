from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from app.collectors.base import ImportFormatError, SourceNotAuthorized
from app.collectors.file_import import FileImportSource
from app.collectors.playwright import PlaywrightSource
from app.config import get_settings
from app.db import WRITE_LOCK_ID, OperationInProgress
from app.models import CollectionRun, Review, ReviewAnalysis, ReviewTopic
from app.services import ingestion
from app.services.ingestion import ingest
from tests.conftest import review

P, Q = "olympic-paddington", "venus-potts-point-sydney"
CSV = (
    "Review ID,Property,Date,Score,Liked,Disliked,Country\n"
    "B-1,olympic-paddington,2025-06-02,9,Lovely staff,Nothing,Australia\n"
    "B-2,Potts Point,2025-06-03,6,Good location,Very noisy at night,Japan\n"
    "B-3,venus-surry-hills,2025-06-04,7.5,Clean room,,UK\n"
)


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


# --- imports, duplicates and updates ---------------------------------------------------

def test_csv_import_inserts_and_analyses(db):
    run = ingest(db, FileImportSource(CSV.encode(), "reviews.csv"), file_name="reviews.csv")
    assert (run.status, run.inserted, run.duplicates, run.failed) == ("succeeded", 3, 0, 0)
    assert run.watermark == date(2025, 6, 4)
    assert count(db, ReviewAnalysis) == 3
    noisy = db.scalar(select(Review).where(Review.external_id == "B-2"))
    assert noisy.reviewer_country == "Japan" and float(noisy.score) == 6


def test_repeat_imports_are_idempotent(db):
    for _ in range(3):
        last = ingest(db, FileImportSource(CSV.encode(), "reviews.csv"))
    assert (last.status, last.inserted, last.duplicates) == ("succeeded", 0, 3)
    assert count(db, Review) == 3 and count(db, ReviewAnalysis) == 3
    assert count(db, CollectionRun) == 3


def test_incremental_import_only_adds_new_reviews(load):
    first = [review(P, "2025-06-02", 8, "Nice", external_id="A1"), review(P, "2025-06-03", 7, "Ok", external_id="A2")]
    load(first)
    run = load(first + [review(P, "2025-06-09", 9, "Great", external_id="A3")])
    assert (run.inserted, run.duplicates, run.updated) == (1, 2, 0)
    assert run.watermark == date(2025, 6, 9)


def test_duplicates_without_ids_use_content_fingerprint(load):
    row = review(P, "2025-06-02", 8, "Nice", "Bit noisy")
    run = load([row, dict(row), {**row, "liked_text": "  NICE "}])
    assert (run.inserted, run.duplicates) == (1, 2)


def test_edited_review_is_updated_and_reanalysed(db, load):
    load([review(P, "2025-06-02", 9, "Great", "Nothing", external_id="X1")])
    run = load([review(P, "2025-06-02", 3, "", "Dirty room, rude staff", external_id="X1")])
    assert (run.inserted, run.updated) == (0, 1)
    r = db.scalar(select(Review).where(Review.external_id == "X1"))
    db.refresh(r)
    assert float(r.score) == 3 and r.raw_data["disliked_text"] == "Dirty room, rude staff"
    analyses = db.scalars(select(ReviewAnalysis).where(ReviewAnalysis.review_id == r.id)).all()
    assert len(analyses) == 1 and analyses[0].sentiment == "negative"


def test_original_content_is_preserved(db, load):
    liked = "  Great views!\nLovely staff  "
    load([review(P, "2025-06-02", 9, liked, "", external_id="R1", extra_column="kept")])
    r = db.scalar(select(Review))
    assert r.liked_text == liked  # not trimmed or re-cased
    assert r.raw_data["extra_column"] == "kept"


# --- property identification and isolation -------------------------------------------------

@pytest.mark.parametrize("value", [
    "olympic-paddington", "Olympic Hotel Paddington", "  olympic hotel PADDINGTON ", "Olympic Paddington",
    "https://www.booking.com/hotel/au/olympic-paddington.html",
    "https://www.booking.com/hotel/au/olympic-paddington.en-gb.html?aid=1",
])
def test_property_identification(db, props, load, value):
    run = load([review(value, "2025-06-02", 8)])
    assert run.inserted == 1
    assert db.scalar(select(Review.property_id)) == props[P]


def test_property_from_import_form_when_rows_have_none(db, props):
    run = ingest(db, FileImportSource(b"date,score,liked\n2025-06-02,8,Nice\n", "r.csv"), property_id=props[Q])
    assert run.inserted == 1 and db.scalar(select(Review.property_id)) == props[Q]


def test_row_for_another_property_than_the_form_is_rejected(props, load):
    run = load([review(P, "2025-06-02", 8)], property_id=props[Q])
    assert run.status == "failed" and "different property" in run.errors[0]["message"]


def test_same_review_at_two_properties_is_not_a_duplicate(db, load):
    run = load([
        review(P, "2025-06-02", 8, "Nice", external_id="SAME"),
        review(Q, "2025-06-02", 8, "Nice", external_id="SAME"),
    ])
    assert (run.inserted, run.duplicates) == (2, 0)


# --- validation -------------------------------------------------------------------------

@pytest.mark.parametrize("score", [0, 11, -3, "abc", "NaN", "inf", "9.75", "", None, True])
def test_invalid_ratings_are_rejected(load, score):
    run = load([review(P, "2025-06-02", score)])
    assert (run.status, run.inserted, run.failed) == ("failed", 0, 1)
    assert run.errors[0]["field"] == "score"


@pytest.mark.parametrize("score, stored", [("8,5", 8.5), ("10", 10), (1, 1), ("7.50", 7.5)])
def test_valid_rating_formats(db, load, score, stored):
    assert load([review(P, "2025-06-02", score)]).inserted == 1
    assert float(db.scalar(select(Review.score))) == stored


def test_invalid_dates_are_rejected(load):
    tomorrow = (datetime.now(get_settings().tz).date() + timedelta(days=1)).isoformat()
    run = load([
        review(P, "2025-13-45", 8),
        review(P, "yesterday", 8),
        review(P, "2025-06-02T25:00:00", 8),
        review(P, tomorrow, 8),
        review(P, "1999-12-31", 8),
        {"property": P, "score": 8},
    ])
    assert (run.status, run.failed) == ("failed", 6)
    assert all(e["field"] == "review_date" for e in run.errors)
    assert "future" in run.errors[3]["message"]


def test_json_import_and_sydney_date_conversion(db):
    # 2025-06-01 15:30 UTC is 2025-06-02 01:30 in Sydney (AEST, UTC+10).
    payload = b'{"reviews": [{"id": 7, "hotel": "Darling Harbour", "submitted_at": "2025-06-01T15:30:00Z", "rating": "8,5"}]}'
    run = ingest(db, FileImportSource(payload, "r.json"))
    r = db.scalar(select(Review))
    assert run.inserted == 1 and r.review_date == date(2025, 6, 2) and r.external_id == "7"


def test_dst_boundary_conversion(load, db):
    # Sydney moves to AEDT (UTC+11) on 2025-10-05; 13:30 UTC that day is 00:30 on the 6th.
    load([review(P, "2025-10-05T13:30:00+00:00", 8)])
    assert db.scalar(select(Review.review_date)) == date(2025, 10, 6)


def test_review_without_text_is_kept_and_rated_from_score(db, load):
    run = load([review(P, "2025-06-02", 9, "", "   ")])
    assert run.inserted == 1
    r = db.scalar(select(Review))
    a = db.scalar(select(ReviewAnalysis))
    assert r.liked_text is None and r.disliked_text is None
    assert a.sentiment == "positive" and count(db, ReviewTopic) == 0


def test_bad_rows_make_a_partial_run(load):
    run = load([
        review(P, "2025-06-02", 8),
        review(P, "2025-06-02", 14),
        review("unknown-hotel", "2025-06-02", 8),
    ])
    assert (run.status, run.inserted, run.failed) == ("partial", 1, 2)
    assert [e["row"] for e in run.errors] == [2, 3]


def test_missing_columns_fail_and_are_logged(db):
    with pytest.raises(ImportFormatError):
        ingest(db, FileImportSource(b"property,liked\nx,y\n", "bad.csv"), file_name="bad.csv")
    run = db.scalar(select(CollectionRun))
    assert run.status == "failed" and run.file_name == "bad.csv" and "score" in run.errors[0]["message"]


@pytest.mark.parametrize("content, name", [
    (b"", "empty.csv"), (b"{not json", "bad.json"), (b'{"rows": []}', "wrong.json"), (b"\xff\xfe\x00", "bin.csv"),
])
def test_unreadable_files(db, content, name):
    with pytest.raises(ImportFormatError):
        ingest(db, FileImportSource(content, name))


def test_empty_file_with_header_only(db):
    run = ingest(db, FileImportSource(b"date,score\n", "r.csv"))
    assert run.status == "failed" and run.records_received == 0


def test_unsupported_file_type():
    with pytest.raises(ImportFormatError):
        FileImportSource(b"x", "reviews.xlsx")


# --- sources, locking and failures ------------------------------------------------------------

def test_unauthorised_source_is_rejected_and_logged(db):
    with pytest.raises(SourceNotAuthorized):
        ingest(db, PlaywrightSource())
    run = db.scalar(select(CollectionRun))
    assert run.status == "rejected" and run.source == "playwright"
    assert count(db, Review) == 0


def test_concurrent_import_is_refused(engine, load):
    with engine.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:id)"), {"id": WRITE_LOCK_ID})
        try:
            with pytest.raises(OperationInProgress):
                load([review(P, "2025-06-02", 8)])
        finally:
            other.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": WRITE_LOCK_ID})
    assert load([review(P, "2025-06-02", 8)]).inserted == 1


def test_database_failure_mid_import_rolls_back(db, load, monkeypatch):
    calls = {"n": 0}
    real = ingestion.analyse_review

    def flaky(session, r):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OperationalError("INSERT", {}, Exception("connection lost"))
        return real(session, r)

    monkeypatch.setattr(ingestion, "analyse_review", flaky)
    with pytest.raises(OperationalError):
        load([review(P, "2025-06-02", 8, "a"), review(P, "2025-06-03", 8, "b")])
    assert count(db, Review) == 0  # first review rolled back too
    run = db.scalar(select(CollectionRun))
    assert run.status == "failed" and "nothing was saved" in run.errors[0]["message"]
