"""Keyword-based topic classification (keywords in rules.json).

A review can have several topics. Polarity comes from where a keyword appears:
  * "disliked" text -> negative (unless the field just says "nothing")
  * "liked" text    -> positive, unless that sentence is clearly negative
  * title           -> sign of the sentence's polarity (skipped if near neutral)
Each (topic, polarity) is recorded once per review, with the matched words
kept so every classification can be explained.

Limitations (see README): keyword matching has no understanding of context,
so "family friendly" counts as staff praise and "not far from the station"
counts as location; English only.
"""

from dataclasses import dataclass, field

from app.services.analysis.rule_sentiment import compound, is_no_complaint, sentences
from app.services.analysis.rules import CompiledRules, get_rules


@dataclass
class TopicMention:
    topic: str
    polarity: str
    matched_terms: list[str] = field(default_factory=list)


def topic_labels() -> dict[str, str]:
    return get_rules().topic_labels


def _matches(text: str, rules: CompiledRules) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for key, pattern in rules.topic_patterns.items():
        terms = [m.group(1).lower() for m in pattern.finditer(text)]
        if terms:
            found[key] = terms
    return found


def classify(
    liked: str | None, disliked: str | None, title: str | None = None, rules: CompiledRules | None = None
) -> list[TopicMention]:
    rules = rules or get_rules()
    t = rules.topics
    mentions: dict[tuple[str, str], set[str]] = {}

    def add(topic: str, polarity: str, terms: list[str]) -> None:
        mentions.setdefault((topic, polarity), set()).update(terms)

    if disliked and not is_no_complaint(disliked, rules):
        for topic, terms in _matches(disliked, rules).items():
            add(topic, "negative", terms)

    for sentence in sentences(liked):
        pol, _ = compound(sentence, rules)
        polarity = "negative" if pol <= t.liked_negative_sentence_threshold else "positive"
        for topic, terms in _matches(sentence, rules).items():
            add(topic, polarity, terms)

    for sentence in sentences(title):
        pol, _ = compound(sentence, rules)
        if abs(pol) < t.title_min_polarity:
            continue
        for topic, terms in _matches(sentence, rules).items():
            add(topic, "positive" if pol > 0 else "negative", terms)

    return [TopicMention(topic, polarity, sorted(terms)) for (topic, polarity), terms in sorted(mentions.items())]
