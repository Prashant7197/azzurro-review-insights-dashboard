"""Persist rule-based analyses for reviews."""

import logging
from collections.abc import Iterable, Sequence

from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.db import acquire_write_lock
from app.models import Review, ReviewAnalysis, ReviewTopic
from app.services.analysis import rule_sentiment, topics
from app.services.analysis.rules import get_rules

logger = logging.getLogger("azzurro.analysis")
METHOD = "rule"


def analyse_review(db: Session, review: Review) -> ReviewAnalysis:
    """(Re)create the rule-based analysis for one review. Original review text is never modified."""
    rules = get_rules()
    db.execute(delete(ReviewAnalysis).where(ReviewAnalysis.review_id == review.id, ReviewAnalysis.method == METHOD))
    result = rule_sentiment.analyse(review.score, review.liked_text, review.disliked_text, review.title, rules)
    analysis = ReviewAnalysis(
        review_id=review.id,
        method=METHOD,
        version=rules.version,
        sentiment=result.sentiment,
        sentiment_score=result.score,
        details=result.details(),
    )
    for m in topics.classify(review.liked_text, review.disliked_text, review.title, rules):
        analysis.topics.append(
            ReviewTopic(review_id=review.id, topic=m.topic, polarity=m.polarity, matched_terms=m.matched_terms)
        )
    db.add(analysis)
    return analysis


def analyse_reviews(db: Session, reviews: Iterable[Review]) -> int:
    count = 0
    for review in reviews:
        analyse_review(db, review)
        count += 1
    return count


def reanalyse(
    db: Session,
    *,
    property_id: int | None = None,
    review_ids: Sequence[int] | None = None,
    only_missing: bool = False,
    batch_size: int = 500,
) -> int:
    """Re-run analysis for matching reviews in one transaction.

    only_missing=True analyses reviews that have no analysis, or one made with
    an older rules version. Raises OperationInProgress if an import is running.
    """
    acquire_write_lock(db)
    stmt = select(Review.id).order_by(Review.id)
    if property_id is not None:
        stmt = stmt.where(Review.property_id == property_id)
    if review_ids is not None:
        stmt = stmt.where(Review.id.in_(review_ids))
    if only_missing:
        current = and_(
            ReviewAnalysis.review_id == Review.id,
            ReviewAnalysis.method == METHOD,
            ReviewAnalysis.version == get_rules().version,
        )
        stmt = stmt.where(~select(ReviewAnalysis.id).where(current).exists())

    ids = db.scalars(stmt).all()
    total = 0
    try:
        for start in range(0, len(ids), batch_size):
            chunk = db.scalars(select(Review).where(Review.id.in_(ids[start : start + batch_size]))).all()
            total += analyse_reviews(db, chunk)
            db.flush()
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Re-analysis failed; no analyses were changed")
        raise
    logger.info("Re-analysed %d reviews with rules %s", total, get_rules().version)
    return total
