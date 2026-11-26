from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Property, Review
from app.schemas import PropertyOut

router = APIRouter(tags=["properties"])


@router.get("/properties", response_model=list[PropertyOut])
def list_properties(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Property, func.count(Review.id))
        .outerjoin(Review, Review.property_id == Property.id)
        .group_by(Property.id)
        .order_by(Property.id)
    )
    return [
        PropertyOut(
            id=p.id, name=p.name, slug=p.slug, booking_url=p.booking_url, aliases=p.aliases or [], review_count=count
        )
        for p, count in rows
    ]
