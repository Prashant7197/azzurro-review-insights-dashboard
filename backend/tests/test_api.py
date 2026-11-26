import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import main
from app.db import WRITE_LOCK_ID, get_db
from tests.conftest import review

P = "olympic-paddington"
D = "chateau-de-venus"


# --- properties ----------------------------------------------------------------------------

def test_properties(client, load):
    load([review(P, "2025-06-02", 8)])
    data = client.get("/api/properties").json()
    assert [p["name"] for p in data] == ["Olympic Hotel Paddington", "Potts Point", "Central Sydney", "Darling Harbour"]
    assert data[0]["review_count"] == 1 and data[0]["booking_url"].endswith("olympic-paddington.html")
    assert "Chateau de Venus" in data[3]["aliases"]


# --- reviews ---------------------------------------------------------------------------------

@pytest.fixture
def three_reviews(load):
    load([
        review(P, "2025-06-02", 3, "", "The wifi was terrible and the room was dirty", external_id="E1"),
        review(P, "2025-06-03", 9, "Lovely staff", "Nothing", external_id="E2"),
        review(D, "2025-06-04", 8, "Great location 100% recommend", "", external_id="E3"),
    ])


def test_reviews_pagination_and_sort(client, three_reviews):
    body = client.get("/api/reviews", params={"page_size": 2}).json()
    assert body["total"] == 3 and len(body["items"]) == 2 and body["items"][0]["review_date"] == "2025-06-04"
    assert client.get("/api/reviews", params={"page": 2, "page_size": 2}).json()["items"][0]["external_id"] == "E1"
    assert [r["score"] for r in client.get("/api/reviews", params={"sort": "lowest"}).json()["items"]] == [3, 8, 9]


def test_reviews_filters(client, three_reviews, props):
    def total(**params):
        return client.get("/api/reviews", params=params).json()["total"]

    assert total(sentiment="negative") == 1
    assert total(topic="wifi", polarity="negative") == 1
    assert total(topic="wifi", polarity="positive") == 0
    assert total(property_id=props[D]) == 1
    assert total(date_from="2025-06-03", date_to="2025-06-03") == 1
    assert total(min_score=8) == 2 and total(max_score=3) == 1
    assert total(q="LOVELY") == 1
    assert total(q="100%") == 1 and total(q="%") == 1  # LIKE wildcards are escaped
    item = client.get("/api/reviews", params={"sentiment": "negative"}).json()["items"][0]
    assert {"topic": "wifi", "label": "Wi-Fi", "polarity": "negative"} in item["topics"]


def test_review_detail(client, three_reviews):
    rid = client.get("/api/reviews", params={"q": "terrible"}).json()["items"][0]["id"]
    body = client.get(f"/api/reviews/{rid}").json()
    assert body["disliked_text"] == "The wifi was terrible and the room was dirty"
    assert body["raw_data"]["external_id"] == "E1"
    assert body["analysis"]["version"] == "rule-2.0" and body["analysis"]["sentiment"] == "negative"
    wifi = next(t for t in body["analysis"]["topics"] if t["topic"] == "wifi")
    assert wifi["matched_terms"] == ["wifi"]
    assert set(body["analysis"]["details"]) == {"rating_part", "text_part", "praise_evidence", "complaint_evidence"}
    assert len(body["content_hash"]) == 64 and body["first_run_id"] == 1


def test_review_not_found(client):
    r = client.get("/api/reviews/999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "review_not_found"


def test_import_endpoint_and_history(client, props):
    csv = b"id,date,score,liked,disliked\nA1,2025-06-02,8,Nice,Noisy\nA2,2025-06-03,99,x,y\n"
    r = client.post("/api/reviews/import", files={"file": ("r.csv", csv, "text/csv")}, data={"property_id": str(props[P])})
    assert r.status_code == 201
    run = r.json()
    assert (run["status"], run["inserted"], run["failed"]) == ("partial", 1, 1)
    assert run["errors"][0] == {"row": 2, "field": "score", "message": "score: Rating must be between 1 and 10"}

    again = client.post(
        "/api/reviews/import", files={"file": ("r.csv", csv, "text/csv")}, data={"property_id": str(props[P])}
    ).json()
    assert again["duplicates"] == 1 and again["inserted"] == 0

    runs = client.get("/api/collection/runs").json()
    assert runs["total"] == 2 and [h["id"] for h in runs["items"]] == [again["id"], run["id"]]
    assert client.get(f"/api/collection/runs/{run['id']}").json()["file_name"] == "r.csv"


def test_import_rejects_bad_files(client):
    for name, content in [("r.txt", b"x"), ("r.csv", b"name\nbob\n"), ("r.json", b"{oops")]:
        r = client.post("/api/reviews/import", files={"file": (name, content, "text/plain")})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_import_format", name
    r = client.post("/api/reviews/import")
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_import_file_too_large(client, monkeypatch):
    monkeypatch.setattr(main.get_settings(), "max_upload_bytes", 10)
    r = client.post("/api/reviews/import", files={"file": ("r.csv", b"date,score\n2025-06-02,8\n", "text/csv")})
    assert r.status_code == 413


def test_analyze_endpoint(client, three_reviews, props):
    r = client.post("/api/reviews/analyze", json={})
    assert r.status_code == 200 and r.json() == {"analysed": 3, "rules_version": "rule-2.0"}
    assert client.post("/api/reviews/analyze", json={"property_id": props[D]}).json()["analysed"] == 1
    assert client.post("/api/reviews/analyze", json={"only_missing": True}).json()["analysed"] == 0
    ids = [i["id"] for i in client.get("/api/reviews").json()["items"][:2]]
    assert client.post("/api/reviews/analyze", json={"review_ids": ids}).json()["analysed"] == 2
    assert client.post("/api/reviews/analyze", json={"review_ids": []}).status_code == 422


def test_analyze_refused_while_import_running(client, engine, three_reviews):
    with engine.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:id)"), {"id": WRITE_LOCK_ID})
        try:
            r = client.post("/api/reviews/analyze", json={})
        finally:
            other.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": WRITE_LOCK_ID})
    assert r.status_code == 409 and r.json()["error"]["code"] == "operation_in_progress"


# --- dashboard and analytics ----------------------------------------------------------------------

def test_summary_shape_and_rounding(client, load):
    load([review(P, "2025-06-03", 7), review(P, "2025-06-04", 8), review(P, "2025-06-05", 8),
          review(P, "2025-06-10", 9, "Great", "Nothing")], name="synthetic")
    body = client.get("/api/dashboard/summary", params={"as_of": "2025-06-11"}).json()
    assert body["contains_synthetic"] is True and body["timezone"] == "Australia/Sydney"
    assert body["current_week"] == {"start": "2025-06-09", "end": "2025-06-11", "avg_rating": 9.0,
                                    "review_count": 1, "is_partial": True}
    assert body["previous_week"]["avg_rating"] == 7.67  # 23/3, rounded only in the API
    assert body["rating_difference"] == 1.33
    assert body["rating_pct_change"] == 17.4  # (9 - 23/3) / (23/3) * 100
    assert body["direction"] == "up"
    assert body["current_week_sentiment"]["positive_pct"] == 100.0
    assert body["current_week_sentiment"]["mixed"] == 0


def test_real_data_is_not_flagged_synthetic(client, load):
    load([review(P, "2025-06-10", 9)])
    assert client.get("/api/dashboard/summary", params={"as_of": "2025-06-11"}).json()["contains_synthetic"] is False


def test_analytics_endpoints(client, load, props):
    load([review(P, "2025-06-03", 4, "", "Very noisy and dirty"), review(P, "2025-06-10", 9, "Great staff")])
    props_body = client.get("/api/analytics/properties", params={"as_of": "2025-06-11", "date_to": "2025-06-11"}).json()
    assert props_body["date_from"] == "2025-03-24"  # 12 reporting weeks ending in the as_of week
    paddington = props_body["properties"][0]
    assert (paddington["review_count"], paddington["rating_difference"], paddington["rating_pct_change"]) == (2, 5.0, 125.0)
    assert paddington["sentiment"]["negative_pct"] == 50.0

    weekly = client.get("/api/analytics/trends", params={"date_from": "2025-05-21", "date_to": "2025-06-11"}).json()
    assert weekly["date_from"] == "2025-05-19" and len(weekly["points"]) == 4
    daily = client.get("/api/analytics/trends", params={"granularity": "day", "date_from": "2025-06-01",
                                                         "date_to": "2025-06-11", "property_id": props[P]}).json()
    assert len(daily["points"]) == 11 and sum(p["review_count"] for p in daily["points"]) == 2

    topics = client.get("/api/analytics/topics", params={"date_from": "2025-06-01", "date_to": "2025-06-11"}).json()
    by_topic = {t["topic"]: t for t in topics["topics"]}
    assert by_topic["noise"]["complaint_pct"] == 50.0 and by_topic["staff"]["praise_count"] == 1


def test_empty_database_endpoints(client):
    for path in ["/api/dashboard/summary", "/api/analytics/properties", "/api/analytics/trends",
                 "/api/analytics/topics", "/api/reviews", "/api/collection/runs"]:
        r = client.get(path)
        assert r.status_code == 200, path
    s = client.get("/api/dashboard/summary").json()
    assert s["current_week"]["avg_rating"] is None and s["rating_pct_change"] is None
    assert s["contains_synthetic"] is False


# --- collection ----------------------------------------------------------------------------------

def test_sources_and_disabled_collectors(client):
    sources = {s["source"]: s for s in client.get("/api/collection/sources").json()}
    assert sources["csv"]["enabled"] and not sources["booking_api"]["enabled"] and not sources["playwright"]["enabled"]

    r = client.post("/api/collection/sources/playwright/collect")
    assert r.status_code == 403 and r.json()["error"]["code"] == "source_not_authorized"
    r = client.post("/api/collection/sources/booking_api/collect")
    assert r.status_code == 503 and r.json()["error"]["code"] == "source_not_configured"
    assert client.post("/api/collection/sources/csv/collect").status_code == 404
    runs = client.get("/api/collection/runs", params={"status": "rejected"}).json()
    assert runs["total"] == 2
    assert client.get("/api/collection/runs", params={"source": "playwright"}).json()["total"] == 1


# --- errors --------------------------------------------------------------------------------------

@pytest.mark.parametrize("path, params, status, code", [
    ("/api/dashboard/summary", {"property_id": 999}, 404, "property_not_found"),
    ("/api/dashboard/summary", {"as_of": "2025-02-30"}, 422, "validation_error"),
    ("/api/reviews", {"topic": "nope"}, 422, "unknown_topic"),
    ("/api/reviews", {"polarity": "negative"}, 422, "polarity_requires_topic"),
    ("/api/reviews", {"sentiment": "angry"}, 422, "validation_error"),
    ("/api/reviews", {"page_size": 500}, 422, "validation_error"),
    ("/api/reviews", {"min_score": 9, "max_score": 2}, 422, "invalid_score_range"),
    ("/api/analytics/topics", {"date_from": "2025-06-10", "date_to": "2025-06-01"}, 422, "invalid_date_range"),
    ("/api/analytics/trends", {"granularity": "month"}, 422, "validation_error"),
    ("/api/analytics/trends", {"granularity": "day", "date_from": "2023-01-01", "date_to": "2025-01-01"}, 422,
     "range_too_large"),
    ("/api/collection/runs", {"status": "weird"}, 422, "validation_error"),
    ("/api/collection/runs/123", {}, 404, "run_not_found"),
    ("/api/nope", {}, 404, "http_error"),
])
def test_error_format(client, path, params, status, code):
    r = client.get(path, params=params)
    assert r.status_code == status, r.text
    assert r.json()["error"]["code"] == code


def test_database_unavailable_returns_503(client, monkeypatch):
    dead = create_engine("postgresql+psycopg://nobody:x@127.0.0.1:1/none", connect_args={"connect_timeout": 1})
    DeadSession = sessionmaker(bind=dead)

    def broken_db():
        s = DeadSession()
        try:
            yield s
        finally:
            s.close()

    main.app.dependency_overrides[get_db] = broken_db
    r = client.get("/api/dashboard/summary")
    assert r.status_code == 503 and r.json()["error"]["code"] == "database_unavailable"

    monkeypatch.setattr(main, "SessionLocal", DeadSession)
    health = client.get("/api/health")
    assert health.status_code == 503 and health.json()["database"] == "unavailable"


def test_health_ok(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "ok"}


# --- import preview, collection summary, trend totals ------------------------------------------

def test_import_preview_matches_real_import_and_writes_nothing(client, load, props):
    load([review(P, "2025-06-02", 8, "Nice", external_id="K1"), review(P, "2025-06-03", 7, "Ok", external_id="K2")],
         name="csv")
    csv = (
        "id,date,score,liked,disliked,country\n"
        "K1,2025-06-02,8,Nice,,AU\n"           # duplicate of stored review
        "K2,2025-06-03,3,Ok,Dirty room,AU\n"    # same id, changed content -> update
        "K3,2025-06-04,9,Great,,NZ\n"           # new
        "K3,2025-06-04,9,Great,,NZ\n"           # repeated in file -> duplicate
        "K4,2025-06-05,12,Bad score,,UK\n"      # invalid rating
        "K5,not-a-date,8,x,,UK\n"               # invalid date
    ).encode()
    files = {"file": ("r.csv", csv, "text/csv")}
    form = {"property_id": str(props[P])}
    r = client.post("/api/reviews/import/preview", files=files, data=form)
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["total_rows"], p["valid"], p["new"], p["updates"], p["duplicates"], p["invalid"]) == (6, 4, 1, 1, 2, 2)
    assert [row["status"] for row in p["rows"]] == ["duplicate", "update", "new", "duplicate", "invalid", "invalid"]
    assert p["rows"][2]["property_name"] == "Olympic Hotel Paddington" and p["rows"][2]["reviewer_country"] == "NZ"
    assert p["rows"][4]["errors"] == [{"field": "score", "message": "Rating must be between 1 and 10"}]
    assert client.get("/api/collection/runs").json()["total"] == 1  # preview recorded nothing
    assert client.get("/api/reviews").json()["total"] == 2

    run = client.post("/api/reviews/import", files={"file": ("r.csv", csv, "text/csv")}, data=form).json()
    assert (run["inserted"], run["updated"], run["duplicates"], run["failed"]) == (1, 1, 2, 2)


def test_import_preview_rejects_unreadable_file(client):
    r = client.post("/api/reviews/import/preview", files={"file": ("r.csv", b"name\nbob\n", "text/csv")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_import_format"


def test_collection_summary(client, load):
    empty = client.get("/api/collection/summary").json()
    assert empty["total_reviews"] == 0 and empty["last_successful_run"] is None and empty["totals"]["runs"] == 0

    load([review(P, "2025-06-02", 8), review(P, "2025-06-03", 7)], name="synthetic")
    load([review(P, "2025-06-04", 9), review(P, "2025-06-04", 9), review(P, "2025-06-05", 99)], name="csv")
    client.post("/api/collection/sources/playwright/collect")  # rejected

    s = client.get("/api/collection/summary").json()
    assert s["total_reviews"] == 3
    assert s["reviews_by_origin"] == {"file_import": 1, "automatic": 0, "demo": 2}
    assert s["last_successful_import"]["source"] == "csv" and s["last_successful_import"]["status"] == "partial"
    assert s["last_successful_run"]["id"] == s["last_successful_import"]["id"]
    assert s["last_successful_collection"] is None
    assert s["totals"] == {"runs": 3, "records_received": 5, "inserted": 3, "updated": 0, "duplicates": 1, "failed": 1}
    runs = client.get("/api/collection/runs").json()["items"]
    assert [r["origin"] for r in runs] == ["automatic", "file_import", "demo"]
    sources = {s["source"]: s["origin"] for s in client.get("/api/collection/sources").json()}
    assert sources == {"csv": "file_import", "json": "file_import", "synthetic": "demo",
                       "booking_api": "automatic", "playwright": "automatic"}


def test_trend_totals_and_negative_topic_counts(client, load):
    load([
        review(P, "2025-06-09", 2, "", "The room was dirty and the wifi was terrible"),
        review(P, "2025-06-10", 1, "", "Filthy and rude"),
        review(P, "2025-06-10", 10, "Spotless and lovely", "Nothing"),
    ])
    t = client.get("/api/analytics/trends", params={"date_from": "2025-06-09", "date_to": "2025-06-11"}).json()
    assert t["totals"]["review_count"] == 3 and t["totals"]["avg_rating"] == 4.33
    assert (t["totals"]["sentiment"]["negative"], t["totals"]["sentiment"]["positive"]) == (2, 1)
    topics = client.get("/api/analytics/topics", params={"date_from": "2025-06-09", "date_to": "2025-06-11"}).json()
    clean = next(x for x in topics["topics"] if x["topic"] == "cleanliness")
    assert topics["negative_reviews"] == 2
    assert (clean["negative_reviews_mentioning"], clean["pct_of_negative_reviews"]) == (2, 100.0)
