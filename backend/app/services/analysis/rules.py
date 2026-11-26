"""Load and validate the classification rules (rules.json by default).

Set ANALYSIS_RULES_PATH to use a different rules file. Bump "version" in the
file whenever rules change, then run `python -m app.cli reanalyze` (or
POST /api/reviews/analyze) so stored analyses match the new rules.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, field_validator, model_validator

from app.config import get_settings

DEFAULT_RULES_PATH = Path(__file__).with_name("rules.json")


class SentimentRules(BaseModel):
    rating_weight: float = Field(ge=0, le=1)
    text_weight: float = Field(ge=0, le=1)
    positive_threshold: float = Field(gt=0, lt=1)
    negative_threshold: float = Field(gt=-1, lt=0)
    mixed_min_evidence: float = Field(gt=0, le=1)
    title_weight: float = Field(ge=0, le=1)
    unscored_praise: float
    unscored_complaint: float
    liked_nothing_penalty: float
    negation_window: int = Field(ge=0, le=10)
    negation_factor: float
    normalisation_alpha: float = Field(gt=0)
    no_complaint_pattern: str
    negators: set[str]
    boosters: dict[str, float]
    lexicon: dict[str, float]

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> "SentimentRules":
        if abs(self.rating_weight + self.text_weight - 1) > 1e-9:
            raise ValueError("rating_weight + text_weight must equal 1")
        return self


class TopicDefinition(BaseModel):
    label: str
    keywords: list[str] = Field(min_length=1)


class TopicRules(BaseModel):
    liked_negative_sentence_threshold: float
    title_min_polarity: float = Field(ge=0, le=1)
    definitions: dict[str, TopicDefinition] = Field(min_length=1)

    @field_validator("definitions")
    @classmethod
    def keys_are_slugs(cls, v: dict[str, TopicDefinition]) -> dict[str, TopicDefinition]:
        for key in v:
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,49}", key):
                raise ValueError(f"Topic key '{key}' must be lower_snake_case (max 50 chars)")
        return v


class Rules(BaseModel):
    version: str = Field(min_length=1, max_length=64)
    sentiment: SentimentRules
    topics: TopicRules


class CompiledRules:
    """Rules plus pre-compiled regular expressions."""

    def __init__(self, rules: Rules):
        self.version = rules.version
        self.sentiment = rules.sentiment
        self.topics = rules.topics
        self.no_complaint_re = re.compile(rules.sentiment.no_complaint_pattern, re.IGNORECASE)
        self.topic_labels = {k: d.label for k, d in rules.topics.definitions.items()}
        self.topic_patterns = {
            key: re.compile(r"(?<![\w-])(" + "|".join(d.keywords) + r")(?![\w-])", re.IGNORECASE)
            for key, d in rules.topics.definitions.items()
        }


def load_rules(path: Path) -> CompiledRules:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read analysis rules from {path}: {exc}") from exc
    try:
        return CompiledRules(Rules.model_validate(raw))
    except (ValueError, re.error) as exc:
        raise RuntimeError(f"Invalid analysis rules in {path}: {exc}") from exc


@lru_cache
def get_rules() -> CompiledRules:
    configured = get_settings().analysis_rules_path
    return load_rules(Path(configured) if configured else DEFAULT_RULES_PATH)
