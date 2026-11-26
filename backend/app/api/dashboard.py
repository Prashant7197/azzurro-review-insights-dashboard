from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import ensure_property
from app.db import get_db
from app.schemas import SummaryOut
from app.services import metrics

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=SummaryOut)
def summary(as_of: date | None = None, property_id: int | None = None, db: Session = Depends(get_db)):
    """This week (Monday to as_of) vs the previous Monday-Sunday week, Sydney time."""
    ensure_property(db, property_id)
    return metrics.weekly_summary(db, as_of or metrics.today_local(), property_id)
