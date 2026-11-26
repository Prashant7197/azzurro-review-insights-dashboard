from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import ApiError, check_range, ensure_property
from app.db import get_db
from app.schemas import PropertyAnalyticsOut, TopicsOut, TrendOut
from app.services import metrics

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _range(
    date_from: date | None, date_to: date | None, granularity: metrics.Granularity = "week"
) -> tuple[date, date]:
    check_range(date_from, date_to)
    end = date_to or metrics.today_local()
    start = date_from or metrics.default_range(end, granularity)[0]
    return start, end


@router.get("/properties", response_model=PropertyAnalyticsOut)
def properties(
    date_from: date | None = None,
    date_to: date | None = None,
    as_of: date | None = None,
    db: Session = Depends(get_db),
):
    """Per-property rating, review count, sentiment and week-over-week change.

    The date range (default: last 12 reporting weeks) drives averages and sentiment;
    as_of (default: today) drives the current/previous week columns.
    """
    start, end = _range(date_from, date_to)
    as_of = as_of or metrics.today_local()
    return {
        "date_from": start,
        "date_to": end,
        "as_of": as_of,
        "contains_synthetic": metrics.contains_synthetic(db, None, start, end),
        "properties": metrics.property_breakdown(db, start, end, as_of),
    }


@router.get("/trends", response_model=TrendOut)
def trends(
    granularity: Literal["day", "week"] = "week",
    date_from: date | None = None,
    date_to: date | None = None,
    property_id: int | None = None,
    db: Session = Depends(get_db),
):
    """Daily or weekly (Monday-Sunday) review counts, average rating and sentiment.

    Defaults: last 12 weeks for weekly, last 30 days for daily.
    """
    ensure_property(db, property_id)
    start, end = _range(date_from, date_to, granularity)
    if granularity == "week":
        start = metrics.week_start(start)
        if (end - start).days // 7 + 1 > metrics.MAX_WEEKS:
            raise ApiError(422, "range_too_large", f"Weekly trends are limited to {metrics.MAX_WEEKS} weeks.")
    elif (end - start).days + 1 > metrics.MAX_DAYS:
        raise ApiError(422, "range_too_large", f"Daily trends are limited to {metrics.MAX_DAYS} days.")
    return {
        "granularity": granularity,
        "date_from": start,
        "date_to": end,
        "property_id": property_id,
        "contains_synthetic": metrics.contains_synthetic(db, property_id, start, end),
        "totals": metrics.period_totals(db, start, end, property_id),
        "points": metrics.trend(db, start, end, granularity, property_id),
    }


@router.get("/topics", response_model=TopicsOut)
def topics(
    date_from: date | None = None,
    date_to: date | None = None,
    property_id: int | None = None,
    db: Session = Depends(get_db),
):
    """Topic frequency and complaint percentages over distinct reviews (default: last 12 weeks)."""
    ensure_property(db, property_id)
    start, end = _range(date_from, date_to)
    data = metrics.topic_breakdown(db, start, end, property_id)
    data["contains_synthetic"] = metrics.contains_synthetic(db, property_id, start, end)
    return data
