"""Synthetic demo reviews — NOT real guest feedback.

Generates Booking.com-shaped reviews so the dashboard can be demonstrated
without real data. Every record is stored with source='synthetic' and shown as
such in the UI. Output is deterministic for a given seed and end date.

Each property gets a distinct, plausible pattern so the analytics have
something to show (e.g. a recent rise in noise complaints at Potts Point).
"""

import random
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.collectors.base import RawRecord, ReviewSource, SourceStatus
from app.config import get_settings

POSITIVE_PHRASES: dict[str, list[str]] = {
    "location": [
        "The location is fantastic, walking distance to everything.",
        "Great location close to restaurants and cafes.",
        "Perfect location near the station.",
        "Loved the neighbourhood, very central.",
    ],
    "staff": [
        "The staff were incredibly friendly and helpful.",
        "Housekeepers were lovely and attentive.",
        "Excellent service from the manager.",
    ],
    "receptionist": [
        "The receptionist went above and beyond for us.",
        "Lovely welcome at the front desk.",
        "Reception was very efficient and polite.",
    ],
    "cleanliness": [
        "The room was spotless.",
        "Very clean throughout.",
        "Housekeeping did a great job, everything was clean.",
    ],
    "room_condition": [
        "The bed was super comfortable.",
        "Spacious, recently renovated room.",
        "Beautiful room with lovely decor.",
        "Great pillows and fresh linen.",
    ],
    "breakfast": [
        "Breakfast was delicious.",
        "Great coffee and a good breakfast buffet.",
        "Lovely fresh pastries at breakfast.",
    ],
    "value": [
        "Good value for money.",
        "Very reasonable price for Sydney.",
        "Great value given the location.",
    ],
    "check_in": [
        "Check-in was quick and easy.",
        "Smooth check in and they stored our luggage.",
    ],
    "noise": ["The room was nice and quiet.", "Surprisingly quiet at night."],
    "bathroom": ["Modern bathroom with a great shower.", "Lovely bathroom, good water pressure."],
    "wifi": ["Fast wifi.", "The wifi was reliable."],
    "facilities": ["The rooftop lounge was a lovely bonus.", "Handy kitchen facilities and a laundry."],
}

NEGATIVE_PHRASES: dict[str, list[str]] = {
    "noise": [
        "Very noisy at night from the street.",
        "Thin walls, we could hear everything next door.",
        "Loud music from the bar until late.",
        "Construction noise started early in the morning.",
        "Traffic noise kept us awake.",
    ],
    "cleanliness": [
        "The room was not clean, there was dust everywhere.",
        "Found hair in the bathroom and stains on the carpet.",
        "Room smelled musty.",
        "The floor was dirty when we arrived.",
    ],
    "bathroom": [
        "The bathroom is dated and the shower had weak water pressure.",
        "Shower drain was blocked.",
        "Shared bathroom was a bit tired.",
        "No hot water for the first morning.",
    ],
    "facilities": [
        "The air conditioning was very loud and barely worked.",
        "No lift, so we carried our bags up three flights.",
        "Heating did not work properly.",
        "Parking was difficult and expensive.",
    ],
    "room_condition": [
        "The room was tiny and cramped.",
        "The bed was uncomfortable and the pillows were flat.",
        "Furniture is worn and the carpet is old.",
    ],
    "wifi": [
        "The wifi kept dropping out.",
        "Internet connection was slow and unreliable.",
    ],
    "value": [
        "Overpriced for what you get.",
        "Expensive for the size of the room.",
        "Extra fees added up, poor value.",
    ],
    "receptionist": [
        "The receptionist was rude and dismissive.",
        "Nobody at the front desk when we arrived late.",
        "Reception ignored our request to change rooms.",
    ],
    "staff": [
        "Staff were unhelpful when we had a problem.",
        "Housekeepers kept knocking early despite the sign.",
    ],
    "check_in": [
        "Check-in took a long time, we waited 30 minutes.",
        "Our key card stopped working twice.",
    ],
    "breakfast": [
        "Breakfast was disappointing and the coffee was cold.",
        "Limited breakfast options.",
    ],
}

NO_COMPLAINT = ["Nothing, everything was great.", "Nothing at all.", "Nothing to dislike.", ""]

TITLES_BY_BAND = {
    "high": ["Exceptional stay", "Wonderful", "Highly recommended", "Fantastic hotel", "Superb"],
    "mid": ["Good stay", "Pleasant", "Comfortable stay", "Good location", "Nice hotel"],
    "low": ["Disappointing", "Not as expected", "Could be better", "Poor experience"],
}

COUNTRIES = ["Australia"] * 6 + [
    "New Zealand", "United Kingdom", "United States", "Singapore", "Germany", "Japan", "Canada", "France",
]
TRAVELER_TYPES = ["Couple", "Couple", "Solo traveller", "Family", "Group", "Business traveller"]
ROOM_TYPES = ["Standard Queen Room", "Deluxe King Room", "Twin Room", "Superior Double Room", "Studio"]
FIRST_NAMES = [
    "Alex", "Sam", "Jordan", "Taylor", "Chris", "Jamie", "Morgan", "Casey", "Riley", "Ash",
    "Kim", "Lee", "Robin", "Charlie", "Drew", "Pat", "Quinn", "Sky", "Jess", "Max",
]


@dataclass
class PropertyProfile:
    slug: str
    base_score: float
    reviews_per_week: tuple[int, int]
    strengths: dict[str, float]
    # topic -> (probability at start of period, probability at end of period)
    complaints: dict[str, tuple[float, float]] = field(default_factory=dict)


PROFILES = [
    PropertyProfile(
        "olympic-paddington", 8.2, (3, 6),
        strengths={"staff": 2, "receptionist": 1.5, "location": 3, "breakfast": 1.5, "value": 1.5},
        complaints={"bathroom": (0.22, 0.22), "noise": (0.18, 0.18), "facilities": (0.16, 0.16),
                    "room_condition": (0.10, 0.10)},
    ),
    PropertyProfile(
        "venus-potts-point-sydney", 8.5, (3, 6),
        strengths={"location": 3, "room_condition": 2, "staff": 2, "cleanliness": 1.5, "noise": 1},
        complaints={"noise": (0.06, 0.45), "check_in": (0.05, 0.08), "value": (0.07, 0.10)},
    ),
    PropertyProfile(
        "venus-surry-hills", 7.7, (4, 7),
        strengths={"location": 3, "value": 2, "staff": 1.5, "check_in": 1, "wifi": 0.5},
        complaints={"cleanliness": (0.35, 0.08), "wifi": (0.18, 0.15), "room_condition": (0.15, 0.12),
                    "receptionist": (0.04, 0.16)},
    ),
    PropertyProfile(
        "chateau-de-venus", 8.7, (3, 5),
        strengths={"location": 4, "receptionist": 2, "cleanliness": 2, "room_condition": 1.5, "facilities": 1},
        complaints={"value": (0.20, 0.24), "facilities": (0.12, 0.12), "breakfast": (0.06, 0.06)},
    ),
]


def _weighted_sample(rng: random.Random, weights: dict[str, float], k: int) -> list[str]:
    pool = dict(weights)
    chosen: list[str] = []
    for _ in range(min(k, len(pool))):
        topic = rng.choices(list(pool), weights=list(pool.values()))[0]
        chosen.append(topic)
        pool.pop(topic)
    return chosen


class SyntheticSource(ReviewSource):
    name = "synthetic"

    def __init__(self, weeks: int = 26, end: date | None = None, seed: int = 42):
        self.weeks = weeks
        self.end = end or datetime.now(get_settings().tz).date()
        self.seed = seed

    def status(self) -> SourceStatus:
        return SourceStatus(
            self.name, enabled=True, configured=True,
            reason="Demo generator — data is labelled synthetic and is not real guest feedback.",
        )

    def fetch(self, since: date | None = None) -> Iterator[RawRecord]:
        rng = random.Random(self.seed)
        # Start on the Monday `weeks` reporting weeks before the current one.
        current_monday = self.end - timedelta(days=self.end.weekday())
        start = current_monday - timedelta(weeks=self.weeks - 1)
        total_days = (self.end - start).days or 1
        row = 0
        for profile in PROFILES:
            counter = 0
            week_start = start
            while week_start <= self.end:
                for _ in range(rng.randint(*profile.reviews_per_week)):
                    day = week_start + timedelta(days=rng.randint(0, 6))
                    if day > self.end:
                        continue
                    progress = (day - start).days / total_days
                    counter += 1
                    row += 1
                    record = self._review(rng, profile, day, progress, counter)
                    yield RawRecord(row, record, record)
                week_start += timedelta(weeks=1)

    def _review(self, rng: random.Random, p: PropertyProfile, day: date, progress: float, n: int) -> dict:
        complaints = [topic for topic, (a, b) in p.complaints.items() if rng.random() < a + (b - a) * progress]
        score = p.base_score - 1.7 * len(complaints) + rng.gauss(0, 1.0)
        score = int(round(max(1, min(10, score))))

        strengths = {t: w for t, w in p.strengths.items() if t not in complaints}
        praised = _weighted_sample(rng, strengths, rng.randint(1, 3) if score >= 6 else rng.randint(0, 1))

        liked = " ".join(rng.choice(POSITIVE_PHRASES[t]) for t in praised)
        if score <= 4 and not liked:
            liked = rng.choice(["Nothing really.", "Location only.", ""])
        disliked = (
            " ".join(rng.choice(NEGATIVE_PHRASES[t]) for t in complaints) if complaints else rng.choice(NO_COMPLAINT)
        )
        band = "high" if score >= 9 else "mid" if score >= 6 else "low"
        return {
            "property": p.slug,
            "external_id": f"SYN-{p.slug}-{n:05d}",
            "review_date": day.isoformat(),
            "score": score,
            "title": rng.choice(TITLES_BY_BAND[band]),
            "liked_text": liked,
            "disliked_text": disliked,
            "reviewer_name": f"{rng.choice(FIRST_NAMES)} (synthetic)",
            "reviewer_country": rng.choice(COUNTRIES),
            "traveler_type": rng.choice(TRAVELER_TYPES),
            "room_type": rng.choice(ROOM_TYPES),
            "language": "en",
        }
