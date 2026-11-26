"""Browser-automation adapter slot — deliberately disabled.

Booking.com's terms restrict automated scraping and browser automation without
express written permission. No such permission has been confirmed, so this
adapter contains no scraping logic and Playwright is not a dependency. It
refuses to run unless BOOKING_AUTOMATION_AUTHORIZED=true.

Requirements for an implementation, once written permission exists:
  * stay within the scope of that permission;
  * use normal page navigation and publicly accessible content only;
  * stop the run (raise SourceError) as soon as access is denied, a CAPTCHA
    or bot challenge appears, or the site blocks or rate-limits the request;
  * never bypass CAPTCHAs, anti-bot measures or access controls;
  * yield RawRecord objects so ingestion, de-duplication and run history
    work exactly as for file imports.
"""

from collections.abc import Iterator
from datetime import date

from app.collectors.base import (
    RawRecord,
    ReviewSource,
    SourceNotAuthorized,
    SourceNotConfigured,
    SourceStatus,
)
from app.config import get_settings


class PlaywrightSource(ReviewSource):
    name = "playwright"

    def status(self) -> SourceStatus:
        if not get_settings().booking_automation_authorized:
            return SourceStatus(
                self.name, enabled=False, configured=False,
                reason="Disabled: Booking.com has not given written permission for automated access.",
            )
        return SourceStatus(
            self.name, enabled=False, configured=False,
            reason="Authorisation flag set, but no adapter has been implemented yet.",
        )

    def fetch(self, since: date | None = None) -> Iterator[RawRecord]:
        if not get_settings().booking_automation_authorized:
            raise SourceNotAuthorized(self.status().reason or "Automated access is not authorised.")
        raise SourceNotConfigured(self.status().reason or "Playwright adapter is not implemented.")
