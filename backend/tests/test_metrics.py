from datetime import date

import pytest

from app.services import metrics
from tests.conftest import review

WED = date(2025, 6, 11)  # current week: Mon 9 Jun .. Wed 11 Jun; previous: Mon 2 .. Sun 8 Jun
P = "olympic-paddington"
Q = "venus-potts-point-sydney"


def test_week_start_is_monday():
    assert metrics.week_start(date(2025, 6, 9)) == date(2025, 6, 9)   # Monday
    assert metrics.week_start(date(2025, 6, 15)) == date(2025, 6, 9)  # Sunday
    assert metrics.week_start(date(2025, 6, 16)) == date(2025, 6, 16)


# --- weekly summary ----------------------------------------------------------------------

def test_weekly_boundaries_difference_and_pct_change(db, load):
    load([
        review(P, "2025-06-01", 2),   # Sunday of the week before last: ignored
        review(P, "2025-06-02", 8),   # Monday, previous week
        review(P, "2025-06-08", 6),   # Sunday, previous week
        review(P, "2025-06-09", 9),   # Monday, current week
        review(P, "2025-06-11", 10),  # as_of, current week
    ])
    s = metrics.weekly_summary(db, WED)
    cur, prev = s["current_week"], s["previous_week"]
    assert (cur.start, cur.end, cur.review_count, cur.avg_rating, cur.is_partial) == (date(2025, 6, 9), WED, 2, 9.5, True)
    assert (prev.start, prev.end, prev.review_count, prev.avg_rating) == (date(2025, 6, 2), date(2025, 6, 8), 2, 7.0)
    assert s["rating_difference"] == pytest.approx(2.5)
    assert s["rating_pct_change"] == pytest.approx(2.5 / 7 * 100)
    assert s["direction"] == "up"
    assert s["total_reviews"] == 5 and s["overall_avg_rating"] == pytest.approx(7.0)


def test_future_reviews_relative_to_as_of_are_ignored(db, load):
    load([review(P, "2025-06-12", 1), review(P, "2025-06-10", 9)])
    s = metrics.weekly_summary(db, WED)
    assert s["current_week"].review_count == 1 and s["total_reviews"] == 1


def test_sunday_as_of_is_a_full_week(db, load):
    load([review(P, "2025-06-15", 8)])
    assert metrics.weekly_summary(db, date(2025, 6, 15))["current_week"].is_partial is False


def test_empty_dataset_has_no_division_errors(db):
    s = metrics.weekly_summary(db, WED)
    assert s["current_week"].avg_rating is None and s["previous_week"].review_count == 0
    assert s["rating_difference"] is None and s["rating_pct_change"] is None and s["direction"] is None
    assert s["current_week_sentiment"].positive_pct is None
    assert s["overall_avg_rating"] is None and s["total_reviews"] == 0


def test_empty_previous_week_gives_none(db, load):
    load([review(P, "2025-06-10", 8)])
    s = metrics.weekly_summary(db, WED)
    assert s["previous_week"].avg_rating is None
    assert s["rating_difference"] is None and s["rating_pct_change"] is None


def test_flat_direction(db, load, props):
    load([review(P, "2025-06-03", 8), review(P, "2025-06-10", 8.0)])
    s = metrics.weekly_summary(db, WED, props[P])
    assert (s["direction"], s["rating_difference"], s["rating_pct_change"]) == ("flat", 0, 0)


def test_property_isolation(db, load, props):
    load([
        review(P, "2025-06-03", 8), review(P, "2025-06-10", 8),
        review(Q, "2025-06-03", 4, "", "Dirty"), review(Q, "2025-06-10", 9),
    ])
    p = metrics.weekly_summary(db, WED, props[P])
    q = metrics.weekly_summary(db, WED, props[Q])
    assert (p["current_week"].avg_rating, p["previous_week"].avg_rating) == (8.0, 8.0)
    assert (q["current_week"].avg_rating, q["previous_week"].avg_rating) == (9.0, 4.0)
    assert p["total_reviews"] == 2 and q["total_reviews"] == 2
    topics_p = {t["topic"]: t for t in metrics.topic_breakdown(db, date(2025, 6, 1), WED, props[P])["topics"]}
    assert topics_p["cleanliness"]["complaint_count"] == 0


def test_sentiment_split_includes_mixed(db, load):
    load([
        review(P, "2025-06-09", 10, "Amazing", "Nothing"),
        review(P, "2025-06-10", 6, "Great location and lovely staff.", "Very noisy and the bathroom was dirty."),
        review(P, "2025-06-10", 2, "", "Filthy and rude"),
        review(P, "2025-06-11", 6, "Location.", ""),
    ])
    s = metrics.weekly_summary(db, WED)["current_week_sentiment"]
    assert (s.positive, s.mixed, s.negative, s.neutral, s.analysed) == (1, 1, 1, 1, 4)
    assert s.mixed_pct == 25.0


# --- property breakdown ---------------------------------------------------------------------

def test_property_breakdown_includes_properties_without_reviews(db, load):
    load([
        review(P, "2025-06-03", 4, "", "Dirty and rude staff"),
        review(P, "2025-06-10", 10, "Amazing staff", "Nothing"),
        review(Q, "2025-05-01", 7),  # outside the range
    ])
    rows = {r["slug"]: r for r in metrics.property_breakdown(db, date(2025, 6, 1), WED, WED)}
    assert len(rows) == 4
    p = rows[P]
    assert (p["review_count"], p["avg_rating"]) == (2, 7.0)
    assert (p["current_week_avg"], p["previous_week_avg"], p["rating_difference"]) == (10.0, 4.0, 6.0)
    assert p["rating_pct_change"] == 150.0
    assert p["sentiment"].positive_pct == 50.0 and p["sentiment"].negative_pct == 50.0
    assert rows[Q]["review_count"] == 0 and rows[Q]["avg_rating"] is None
    assert rows[Q]["sentiment"].positive_pct is None


# --- trends ---------------------------------------------------------------------------------

def test_weekly_trend_fills_empty_weeks(db, load):
    load([
        review(P, "2025-05-26", 9, "Great", "Nothing"),
        review(P, "2025-06-09", 9, "Lovely", "Nothing"),
        review(P, "2025-06-10", 2, "", "Filthy and rude"),
    ])
    points = metrics.trend(db, date(2025, 5, 28), WED, "week")  # start snaps to Monday 26 May
    assert [p["period_start"] for p in points] == [date(2025, 5, 26), date(2025, 6, 2), date(2025, 6, 9)]
    assert [p["review_count"] for p in points] == [1, 0, 2]
    assert points[1]["positive_pct"] is None and points[1]["avg_rating"] is None
    last = points[2]
    assert (last["positive"], last["negative"], last["positive_pct"]) == (1, 1, 50.0)
    assert last["is_partial"] is True and last["period_end"] == WED


def test_daily_trend(db, load):
    load([review(P, "2025-06-09", 8), review(P, "2025-06-09", 6, "x"), review(P, "2025-06-11", 10)])
    points = metrics.trend(db, date(2025, 6, 9), WED, "day")
    assert [(p["period_start"], p["review_count"], p["avg_rating"]) for p in points] == [
        (date(2025, 6, 9), 2, 7.0), (date(2025, 6, 10), 0, None), (date(2025, 6, 11), 1, 10.0),
    ]
    assert all(p["period_start"] == p["period_end"] and not p["is_partial"] for p in points)


# --- topics -----------------------------------------------------------------------------------

def test_topic_percentages_use_distinct_reviews(db, load):
    load([
        review(P, "2025-06-02", 2, "", "Wifi was slow. The internet kept dropping. Terrible wifi."),  # wifi once
        review(P, "2025-06-03", 6, "", "Noisy at night and the wifi was bad"),
        review(P, "2025-06-04", 9, "Great wifi and a lovely shower", "Nothing"),
        review(P, "2025-06-05", 9, "Great location", ""),
    ])
    data = metrics.topic_breakdown(db, date(2025, 6, 1), WED)
    t = {x["topic"]: x for x in data["topics"]}
    assert (data["total_reviews"], data["complaining_reviews"], data["negative_reviews"]) == (4, 2, 1)
    wifi = t["wifi"]
    assert (wifi["mention_count"], wifi["complaint_count"], wifi["praise_count"]) == (3, 2, 1)
    assert wifi["mention_pct"] == 75.0
    assert wifi["complaint_pct"] == 50.0
    assert wifi["complaint_share_of_mentions"] == pytest.approx(200 / 3)
    assert wifi["share_of_complaining_reviews"] == 100.0
    assert wifi["pct_of_negative_reviews"] == 100.0
    assert t["noise"]["complaint_pct"] == 25.0 and t["noise"]["pct_of_negative_reviews"] == 0.0
    assert t["facilities"]["complaint_count"] == 0 and t["facilities"]["complaint_pct"] == 0.0
    assert data["topics"][0]["topic"] == "wifi"


def test_topic_breakdown_with_no_reviews(db):
    data = metrics.topic_breakdown(db, date(2025, 6, 1), WED)
    assert data["total_reviews"] == 0 and len(data["topics"]) == 12
    assert all(t["complaint_pct"] is None and t["mention_pct"] is None for t in data["topics"])
