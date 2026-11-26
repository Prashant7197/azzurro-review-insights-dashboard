from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.collectors.base import ImportFormatError, SourceError, SourceNotAuthorized, SourceNotConfigured
from app.db import OperationInProgress
from app.models import Property


class ApiError(HTTPException):
    """HTTP error rendered as {"error": {"code", "message", "details"}}."""

    def __init__(self, status_code: int, code: str, message: str, details: object = None):
        super().__init__(status_code=status_code, detail=message)
        self.code = code
        self.message = message
        self.details = details


def ensure_property(db: Session, property_id: int | None) -> None:
    if property_id is not None and db.get(Property, property_id) is None:
        raise ApiError(404, "property_not_found", f"Property {property_id} does not exist.")


def check_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "invalid_date_range", "date_from must be on or before date_to.")


@contextmanager
def operation_errors() -> Iterator[None]:
    """Translate ingestion/analysis exceptions into API errors."""
    try:
        yield
    except OperationInProgress as exc:
        raise ApiError(409, exc.code, str(exc)) from exc
    except SourceNotAuthorized as exc:
        raise ApiError(403, exc.code, str(exc)) from exc
    except SourceNotConfigured as exc:
        raise ApiError(503, exc.code, str(exc)) from exc
    except ImportFormatError as exc:
        raise ApiError(422, exc.code, str(exc)) from exc
    except SourceError as exc:
        raise ApiError(502, exc.code, str(exc)) from exc
