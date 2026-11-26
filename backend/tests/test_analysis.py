import json

import pytest

from app.services.analysis.rule_sentiment import analyse, compound
from app.services.analysis.rules import DEFAULT_RULES_PATH, get_rules, load_rules
from app.services.analysis.topics import classify


def topics_of(liked=None, disliked=None, title=None, rules=None) -> set[tuple[str, str]]:
    return {(m.topic, m.polarity) for m in classify(liked, disliked, title, rules)}


class TestSentiment:
    def test_high_score_with_praise_is_positive(self):
        r = analyse(9, "Friendly staff and a spotless room.", "Nothing at all.")
        assert r.sentiment == "positive" and r.score > 0.6

    def test_low_score_with_complaints_is_negative(self):
        assert analyse(3, "", "The room was dirty and the staff were rude.").sentiment == "negative"

    def test_clear_praise_and_clear_complaints_is_mixed(self):
        r = analyse(6, "Great location and lovely staff.", "Very noisy at night and the bathroom was dirty.")
        assert r.sentiment == "mixed"
        assert r.praise_evidence >= 0.3 and r.complaint_evidence <= -0.3

    def test_middling_review_without_strong_text_is_neutral(self):
        assert analyse(6, "Location.", "").sentiment == "neutral"
        assert analyse(6, None, None).sentiment == "neutral"

    def test_strong_rating_wins_over_mixed_text(self):
        r = analyse(9, "Great location and lovely staff.", "The wifi was a bit slow.")
        assert r.sentiment == "positive"

    def test_negation_flips_polarity(self):
        assert compound("The room was not clean")[0] < 0
        assert compound("not bad at all")[0] > 0

    def test_negation_does_not_cross_sentences(self):
        assert compound("No complaints. Great stay")[0] > 0

    def test_nothing_in_disliked_means_no_complaint(self):
        assert analyse(7, "Nice room.", "Nothing, everything was great.").text_part == analyse(7, "Nice room.", "").text_part

    def test_neutral_worded_complaint_still_counts_against(self):
        assert analyse(7, "Nice room.", "Room was on the small side").text_part < analyse(7, "Nice room.", "").text_part

    def test_score_only_reviews(self):
        assert analyse(10, None, None).sentiment == "positive"
        assert analyse(2, None, None).sentiment == "negative"

    def test_score_is_bounded(self):
        r = analyse(10, "Amazing amazing perfect perfect wonderful!", "", "Exceptional")
        assert -1 <= r.score <= 1

    def test_details_are_explainable(self):
        d = analyse(7, "Good", "Noisy").details()
        assert set(d) == {"rating_part", "text_part", "praise_evidence", "complaint_evidence"}


class TestTopics:
    def test_polarity_comes_from_field(self):
        found = topics_of("The staff were lovely.", "The shower had no hot water.")
        assert ("staff", "positive") in found and ("bathroom", "negative") in found

    def test_review_can_have_many_topics(self):
        found = topics_of(
            "Great location and breakfast.",
            "The receptionist was rude, the wifi kept dropping, the room was dirty and it was overpriced.",
        )
        assert found >= {
            ("location", "positive"), ("breakfast", "positive"), ("receptionist", "negative"),
            ("wifi", "negative"), ("cleanliness", "negative"), ("value", "negative"),
        }

    def test_receptionist_is_separate_from_general_staff(self):
        assert topics_of(None, "Nobody at the front desk when we arrived") >= {("receptionist", "negative")}
        assert ("receptionist", "negative") not in topics_of(None, "Housekeepers were noisy")

    def test_facilities_and_room_condition(self):
        found = topics_of(None, "No lift, the air con was broken and the carpet was worn")
        assert ("facilities", "negative") in found and ("room_condition", "negative") in found

    def test_air_con_spellings(self):
        for text in ("The air con was loud", "aircon broken", "air-conditioning failed", "Air conditioning weak"):
            assert ("facilities", "negative") in topics_of(None, text), text

    def test_check_in(self):
        assert ("check_in", "negative") in topics_of(None, "Check-in took ages and the key card failed")

    def test_no_complaint_field_yields_no_negative_topics(self):
        assert all(p == "positive" for _, p in topics_of("Great location.", "Nothing to dislike about the room."))

    def test_clearly_negative_sentence_in_liked_field_is_negative(self):
        found = topics_of("Great location. The bathroom was dirty and disgusting.")
        assert ("location", "positive") in found and ("bathroom", "negative") in found

    def test_word_boundaries(self):
        found = topics_of(None, "Parking nearby was expensive. The bathroom was tiny")
        assert ("location", "negative") not in found  # "nearby" is not a location keyword
        assert {("facilities", "negative"), ("bathroom", "negative")} <= found

    def test_each_topic_counted_once_with_all_terms(self):
        wifi = [m for m in classify(None, "Wifi was slow and the internet connection dropped.") if m.topic == "wifi"]
        assert len(wifi) == 1
        assert set(wifi[0].matched_terms) == {"wifi", "internet", "connection"}

    def test_title_used_only_when_clearly_polar(self):
        assert ("location", "positive") in topics_of(title="Fantastic location")
        assert topics_of(title="Location") == set()

    def test_all_required_topics_are_configured(self):
        assert set(get_rules().topic_labels) == {
            "cleanliness", "check_in", "staff", "receptionist", "noise", "facilities", "location",
            "room_condition", "value", "breakfast", "wifi", "bathroom",
        }


class TestConfigurableRules:
    def test_custom_rules_file_changes_classification(self, tmp_path):
        rules = json.loads(DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
        rules["version"] = "custom-1"
        rules["topics"]["definitions"]["wifi"]["keywords"].append("hotspot")
        path = tmp_path / "rules.json"
        path.write_text(json.dumps(rules), encoding="utf-8")

        custom = load_rules(path)
        assert custom.version == "custom-1"
        assert ("wifi", "negative") in topics_of(None, "The hotspot was useless", rules=custom)
        assert ("wifi", "negative") not in topics_of(None, "The hotspot was useless")

    @pytest.mark.parametrize("mutate, message", [
        (lambda r: r["sentiment"].update(rating_weight=0.9), "must equal 1"),
        (lambda r: r["topics"]["definitions"].update({"Bad Key": {"label": "x", "keywords": ["x"]}}), "snake_case"),
        (lambda r: r["topics"]["definitions"]["wifi"].update(keywords=["(unclosed"]), "Invalid analysis rules"),
    ])
    def test_invalid_rules_are_rejected(self, tmp_path, mutate, message):
        rules = json.loads(DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
        mutate(rules)
        path = tmp_path / "rules.json"
        path.write_text(json.dumps(rules), encoding="utf-8")
        with pytest.raises(RuntimeError, match=message):
            load_rules(path)
