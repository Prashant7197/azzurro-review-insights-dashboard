"""Adapter slot for an authorised Booking.com API integration.

Booking.com review data is only available programmatically to approved
Connectivity Partners. No credentials or API specification have been issued
for this project, so this adapter refuses to run. When access is granted,
implement `fetch` against the issued specification and map each review onto
the RawReview fields (external_id = Booking review id).
"""

from collections.abc import Iterator
from datetime import date

from app.collectors.base import RawRecord, ReviewSource, SourceNotConfigured, SourceStatus
from app.config import get_settings


class BookingApiSource(ReviewSource):
    name = "booking_api"

    def status(self) -> SourceStatus:
        s = get_settings()
        has_credentials = bool(s.booking_api_base_url and s.booking_api_username and s.booking_api_password)
        if not has_credentials:
            return SourceStatus(
                self.name, enabled=False, configured=False,
                reason="No Booking.com API credentials have been issued (BOOKING_API_* not set).",
            )
        return SourceStatus(
            self.name, enabled=False, configured=False,
            reason="Credentials present, but the review mapping must be implemented against "
            "the API specification issued with them.",
        )

    def fetch(self, since: date | None = None) -> Iterator[RawRecord]:
        raise SourceNotConfigured(self.status().reason or "Booking.com API is not configured.")
