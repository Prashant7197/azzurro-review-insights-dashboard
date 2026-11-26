"""Rule-based sentiment for Booking.com-style reviews (rules in rules.json).

A review has a 1-10 score plus optional title, "liked" and "disliked" text.

    rating_part = (score - 5.5) / 4.5                                  -> [-1, 1]
    liked_part  = lexicon polarity of liked text  (praise with no scored words -> unscored_praise)
    disliked    = lexicon polarity of disliked text (complaint with no negative words -> unscored_complaint;
                  "Nothing" / "None" etc. -> no complaint)
    text_part   = clamp(liked_part + disliked_part + title_weight * title)
    final       = rating_weight * rating_part + text_weight * text_part

    final > positive_threshold                       -> positive
    final < negative_threshold                       -> negative
    otherwise, with clear praise AND clear complaints -> mixed
    otherwise                                        -> neutral

Limitations (see README): English only; a fixed word list cannot read sarcasm,
domain-specific phrasing or comparisons ("better than last time"); negation
is a three-word window within a sentence.
"""

import math
import re
from dataclasses import asdict, dataclass

from app.services.analysis.rules import CompiledRules, get_rules

_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")
_SENTENCE_RE = re.compile(r"[^.!?;\n]+")


@dataclass(frozen=True)
class SentimentResult:
    sentiment: str
    score: float
    rating_part: float
    text_part: float
    praise_evidence: float
    complaint_evidence: float

    def details(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k not in ("sentiment", "score")}


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower().replace("’", "'"))


def sentences(text: str | None) -> list[str]:
    if not text:
        return []
    return [s.strip() for s in _SENTENCE_RE.findall(text) if s.strip()]


def compound(text: str | None, rules: CompiledRules | None = None) -> tuple[float, int]:
    """Return (normalised polarity in [-1, 1], number of lexicon hits)."""
    if not text:
        return 0.0, 0
    r = (rules or get_rules()).sentiment
    total = 0.0
    hits = 0
    for sentence in sentences(text):  # negation and boosters never cross sentences
        tokens = tokenize(sentence)
        for i, tok in enumerate(tokens):
            valence = r.lexicon.get(tok)
            if valence is None:
                continue
            hits += 1
            if i > 0 and tokens[i - 1] in r.boosters:
                valence *= r.boosters[tokens[i - 1]]
            window = tokens[max(0, i - r.negation_window) : i]
            if any(w in r.negators or w.endswith("n't") for w in window):
                valence *= r.negation_factor
            total += valence
    if hits == 0:
        return 0.0, 0
    return total / math.sqrt(total * total + r.normalisation_alpha), hits


def is_no_complaint(text: str | None, rules: CompiledRules | None = None) -> bool:
    return bool(text) and bool((rules or get_rules()).no_complaint_re.match(text))


def _clamp(x: float) -> float:
    return max(-1.0, min(1.0, x))


def analyse(
    score: float,
    liked: str | None,
    disliked: str | None,
    title: str | None = None,
    rules: CompiledRules | None = None,
) -> SentimentResult:
    rules = rules or get_rules()
    r = rules.sentiment
    rating_part = _clamp((float(score) - 5.5) / 4.5)

    liked = (liked or "").strip()
    disliked = (disliked or "").strip()

    liked_part = 0.0
    if liked:
        if is_no_complaint(liked, rules):  # "Liked: nothing"
            liked_part = r.liked_nothing_penalty
        else:
            pol, hits = compound(liked, rules)
            liked_part = pol if hits else r.unscored_praise

    disliked_part = 0.0
    if disliked and not is_no_complaint(disliked, rules):
        pol, hits = compound(disliked, rules)
        # Complaints are often written in neutral words ("room was small").
        disliked_part = pol if hits and pol < 0 else r.unscored_complaint

    title_pol, _ = compound(title, rules)
    text_part = _clamp(liked_part + disliked_part + r.title_weight * title_pol)
    final = _clamp(r.rating_weight * rating_part + r.text_weight * text_part)

    praise = max(liked_part, title_pol, 0.0)
    complaint = min(disliked_part, title_pol, 0.0)

    if final > r.positive_threshold:
        label = "positive"
    elif final < r.negative_threshold:
        label = "negative"
    elif praise >= r.mixed_min_evidence and complaint <= -r.mixed_min_evidence:
        label = "mixed"
    else:
        label = "neutral"
    return SentimentResult(
        label, round(final, 4), round(rating_part, 4), round(text_part, 4), round(praise, 4), round(complaint, 4)
    )
