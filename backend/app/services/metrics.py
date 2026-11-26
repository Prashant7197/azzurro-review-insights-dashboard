"""Business calculations. Values are returned unrounded; the API layer rounds.

Conventions
* review_date is the Australia/Sydney local date of the review.
* Reporting weeks run Monday-Sunday.
* "Current week" = Monday of the as_of week up to and including as_of
  (partial unless as_of is a Sunday). "Previous week" = the full week before.
* An average or percentage over zero reviews is None, never 0 and never a
  division error.
* Percentage change of the weekly average = difference / previous average x 100,
  only when both weeks have reviews.
* Sentiment and topics use the rule-based analysis.
* Topic percentages count DISTINCT reviews: a review that mentions Wi-Fi
  three times counts once.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import TIMESTAMP, Select, and_, case, cast, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Property, Review, ReviewAnalysis, ReviewTopic
from app.services.analysis import METHOD as ANALYSIS_METHOD
from app.services.analysis.topics import topic_labels

FLAT_THRESHOLD = 0.05
DEFAULT_WEEKS = 12
DEFAULT_DAYS = 30
MAX_WEEKS = 104
MAX_DAYS = 366

Granularity = Literal["day", "week"]


def today_local() -> date:
    return datetime.now(get_settings().tz).date()


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def default_range(as_of: date, granularity: Granularity = "week") -> tuple[date, date]:
    if granularity == "day":
        return as_of - timedelta(days=DEFAULT_DAYS - 1), as_of
    return week_start(as_of) - timedelta(weeks=DEFAULT_WEEKS - 1), as_of


def pct(part: int | float, whole: int | float | None) -> float | None:
    return part / whole * 100 if whole else None


def _float(v) -> float | None:
    return float(v) if v is not None else None


def difference(current: float | None, previous: float | None) -> tuple[float | None, float | None, str | None]:
    """(absolute difference, percentage change, direction)."""
    if current is None or previous is None:
        return None, None, None
    diff = current - previous
    direction = "flat" if abs(diff) < FLAT_THRESHOLD else ("up" if diff > 0 else "down")
    return diff, pct(diff, previous), direction


def _filtered(stmt: Select, property_id: int | None, start: date | None, end: date | None) -> Select:
    if property_id is not None:
        stmt = stmt.where(Review.property_id == property_id)
    if start is not None:
        stmt = stmt.where(Review.review_date >= start)
    if end is not None:
        stmt = stmt.where(Review.review_date <= end)
    return stmt


def _analysis_join(stmt: Select) -> Select:
    return stmt.outerjoin(
        ReviewAnalysis,
        and_(ReviewAnalysis.review_id == Review.id, ReviewAnalysis.method == ANALYSIS_METHOD),
    )


def _sentiment_columns(*criteria):
    def counted(label: str):
        return func.count(Review.id).filter(ReviewAnalysis.sentiment == label, *criteria)

    return (
        func.count(ReviewAnalysis.id).filter(*criteria) if criteria else func.count(ReviewAnalysis.id),
        counted("positive"),
        counted("neutral"),
        counted("mixed"),
        counted("negative"),
    )


@dataclass
class Period:
    start: date
    end: date
    avg_rating: float | None
    review_count: int
    is_partial: bool = False


@dataclass
class Sentiment:
    analysed: int
    positive: int
    neutral: int
    mixed: int
    negative: int

    @property
    def positive_pct(self) -> float | None:
        return pct(self.positive, self.analysed)

    @property
    def neutral_pct(self) -> float | None:
        return pct(self.neutral, self.analysed)

    @property
    def mixed_pct(self) -> float | None:
        return pct(self.mixed, self.analysed)

    @property
    def negative_pct(self) -> float | None:
        return pct(self.negative, self.analysed)


def period_rating(db: Session, start: date, end: date, property_id: int | None = None) -> Period:
    avg, count = db.execute(
        _filtered(select(func.avg(Review.score), func.count(Review.id)), property_id, start, end)
    ).one()
    return Period(start, end, _float(avg), count)


def period_sentiment(db: Session, start: date | None, end: date | None, property_id: int | None = None) -> Sentiment:
    stmt = _filtered(_analysis_join(select(*_sentiment_columns()).select_from(Review)), property_id, start, end)
    return Sentiment(*db.execute(stmt).one())


def contains_synthetic(db: Session, property_id: int | None = None, start: date | None = None,
                       end: date | None = None) -> bool:
    stmt = _filtered(select(Review.id).where(Review.is_synthetic.is_(True)), property_id, start, end).limit(1)
    return db.scalar(stmt) is not None


def weekly_summary(db: Session, as_of: date, property_id: int | None = None) -> dict:
    cur_start = week_start(as_of)
    prev_start, prev_end = cur_start - timedelta(weeks=1), cur_start - timedelta(days=1)
    current = period_rating(db, cur_start, as_of, property_id)
    current.is_partial = as_of.weekday() != 6
    previous = period_rating(db, prev_start, prev_end, property_id)
    diff, pct_change, direction = difference(current.avg_rating, previous.avg_rating)
    overall = period_rating(db, date.min, as_of, property_id)
    return {
        "as_of": as_of,
        "timezone": get_settings().reporting_timezone,
        "property_id": property_id,
        "contains_synthetic": contains_synthetic(db, property_id, None, as_of),
        "current_week": current,
        "previous_week": previous,
        "rating_difference": diff,
        "rating_pct_change": pct_change,
        "direction": direction,
        "current_week_sentiment": period_sentiment(db, cur_start, as_of, property_id),
        "previous_week_sentiment": period_sentiment(db, prev_start, prev_end, property_id),
        "total_reviews": overall.review_count,
        "overall_avg_rating": overall.avg_rating,
    }


def property_breakdown(db: Session, start: date, end: date, as_of: date) -> list[dict]:
    """One row per property (including properties with no reviews)."""
    cur_start = week_start(as_of)
    prev_start, prev_end = cur_start - timedelta(weeks=1), cur_start - timedelta(days=1)
    in_range = Review.review_date.between(start, end)
    in_cur = Review.review_date.between(cur_start, as_of)
    in_prev = Review.review_date.between(prev_start, prev_end)

    stmt = (
        select(
            Property.id, Property.name, Property.slug,
            func.avg(Review.score).filter(in_range),
            func.count(Review.id).filter(in_range),
            func.avg(Review.score).filter(in_cur),
            func.count(Review.id).filter(in_cur),
            func.avg(Review.score).filter(in_prev),
            func.count(Review.id).filter(in_prev),
            *_sentiment_columns(in_range),
        )
        .select_from(Property)
        .outerjoin(Review, Review.property_id == Property.id)
        .outerjoin(
            ReviewAnalysis,
            and_(ReviewAnalysis.review_id == Review.id, ReviewAnalysis.method == ANALYSIS_METHOD),
        )
        .group_by(Property.id)
        .order_by(Property.id)
    )
    rows = []
    for (pid, name, slug, avg, count, cur_avg, cur_count, prev_avg, prev_count, *sent) in db.execute(stmt):
        cur_avg, prev_avg = _float(cur_avg), _float(prev_avg)
        diff, pct_change, direction = difference(cur_avg, prev_avg)
        s = Sentiment(*sent)
        rows.append({
            "property_id": pid,
            "name": name,
            "slug": slug,
            "avg_rating": _float(avg),
            "review_count": count,
            "current_week_avg": cur_avg,
            "current_week_count": cur_count,
            "previous_week_avg": prev_avg,
            "previous_week_count": prev_count,
            "rating_difference": diff,
            "rating_pct_change": pct_change,
            "direction": direction,
            "sentiment": s,
        })
    return rows


def trend(db: Session, start: date, end: date, granularity: Granularity, property_id: int | None = None) -> list[dict]:
    """Review counts, average rating and sentiment per day or Monday-Sunday week.

    Every bucket in the range is returned, including ones with no reviews.
    """
    if granularity == "week":
        start = week_start(start)
        bucket = func.date_trunc("week", cast(Review.review_date, TIMESTAMP))
        step = timedelta(weeks=1)
    else:
        bucket = cast(Review.review_date, TIMESTAMP)
        step = timedelta(days=1)
    bucket = bucket.label("bucket")

    stmt = _filtered(
        _analysis_join(
            select(bucket, func.count(Review.id), func.avg(Review.score), *_sentiment_columns()).select_from(Review)
        ),
        property_id, start, end,
    ).group_by(bucket)
    by_bucket = {row[0].date(): row[1:] for row in db.execute(stmt)}

    out = []
    current = start
    while current <= end:
        total, avg, *sent = by_bucket.get(current, (0, None, 0, 0, 0, 0, 0))
        s = Sentiment(*sent)
        bucket_end = current + step - timedelta(days=1)
        out.append({
            "period_start": current,
            "period_end": min(bucket_end, end),
            "is_partial": bucket_end > end,
            "review_count": total,
            "avg_rating": _float(avg),
            "positive": s.positive,
            "neutral": s.neutral,
            "mixed": s.mixed,
            "negative": s.negative,
            "positive_pct": s.positive_pct,
            "negative_pct": s.negative_pct,
        })
        current += step
    return out


def period_totals(db: Session, start: date, end: date, property_id: int | None = None) -> dict:
    rating = period_rating(db, start, end, property_id)
    return {
        "review_count": rating.review_count,
        "avg_rating": rating.avg_rating,
        "sentiment": period_sentiment(db, start, end, property_id),
    }


def topic_breakdown(db: Session, start: date, end: date, property_id: int | None = None) -> dict:
    """Topic frequency and complaint rates, counted over distinct reviews."""
    total_reviews = db.scalar(_filtered(select(func.count(Review.id)), property_id, start, end)) or 0
    negative_reviews = db.scalar(
        _filtered(
            _analysis_join(select(func.count(Review.id))).where(ReviewAnalysis.sentiment == "negative"),
            property_id, start, end,
        )
    ) or 0

    is_neg = ReviewTopic.polarity == "negative"
    stmt = _filtered(
        select(
            ReviewTopic.topic,
            func.count(func.distinct(ReviewTopic.review_id)),
            func.count(func.distinct(case((is_neg, ReviewTopic.review_id)))),
            func.count(func.distinct(case((ReviewTopic.polarity == "positive", ReviewTopic.review_id)))),
            func.count(func.distinct(case((and_(is_neg, ReviewAnalysis.sentiment == "negative"),
                                           ReviewTopic.review_id)))),
        )
        .join(ReviewAnalysis, ReviewAnalysis.id == ReviewTopic.analysis_id)
        .join(Review, Review.id == ReviewTopic.review_id)
        .where(ReviewAnalysis.method == ANALYSIS_METHOD),
        property_id, start, end,
    ).group_by(ReviewTopic.topic)
    counts = {row[0]: row[1:] for row in db.execute(stmt)}

    # Distinct reviews with at least one complaint, for "share of complaining reviews".
    complaining_reviews = db.scalar(
        _filtered(
            select(func.count(func.distinct(ReviewTopic.review_id)))
            .join(ReviewAnalysis, ReviewAnalysis.id == ReviewTopic.analysis_id)
            .join(Review, Review.id == ReviewTopic.review_id)
            .where(ReviewAnalysis.method == ANALYSIS_METHOD, is_neg),
            property_id, start, end,
        )
    ) or 0

    topics = []
    for key, label in topic_labels().items():
        mentions, complaints, praise, in_negative = counts.get(key, (0, 0, 0, 0))
        topics.append({
            "topic": key,
            "label": label,
            "mention_count": mentions,
            "mention_pct": pct(mentions, total_reviews),
            "complaint_count": complaints,
            "complaint_pct": pct(complaints, total_reviews),
            "complaint_share_of_mentions": pct(complaints, mentions),
            "share_of_complaining_reviews": pct(complaints, complaining_reviews),
            "negative_reviews_mentioning": in_negative,
            "pct_of_negative_reviews": pct(in_negative, negative_reviews),
            "praise_count": praise,
            "praise_pct": pct(praise, total_reviews),
        })
    topics.sort(key=lambda t: (-t["complaint_count"], -t["mention_count"], t["label"]))
    return {
        "date_from": start,
        "date_to": end,
        "property_id": property_id,
        "total_reviews": total_reviews,
        "negative_reviews": negative_reviews,
        "complaining_reviews": complaining_reviews,
        "topics": topics,
    }
