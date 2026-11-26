from app.collectors.base import ReviewSource, SourceStatus
from app.collectors.booking_api import BookingApiSource
from app.collectors.playwright import PlaywrightSource
from app.collectors.synthetic import SyntheticSource

# Sources that can be triggered without a file (POST /api/collection/sources/{source}/collect).
COLLECTABLE_SOURCES: dict[str, type[ReviewSource]] = {
    "booking_api": BookingApiSource,
    "playwright": PlaywrightSource,
}


def source_statuses() -> list[SourceStatus]:
    return [
        SourceStatus("csv", enabled=True, configured=True),
        SourceStatus("json", enabled=True, configured=True),
        SyntheticSource().status(),
        *(cls().status() for cls in COLLECTABLE_SOURCES.values()),
    ]
