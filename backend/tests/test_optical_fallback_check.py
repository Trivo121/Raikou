"""The checks a language model's fallback answer must pass before it is shown for an optical run."""

from __future__ import annotations

import pytest

from app.services.processing import optical_chat as chat
import optical_selection_fixtures as fx

CONTEXT = chat.optical_context_text(fx.record(), limit=10**6)
QUESTION = "Write me a poem about this place since 2021"


def _reasons(text: str) -> list[str]:
    return chat.verify_fallback_text(text, CONTEXT, QUESTION)


def test_numbers_are_read_without_thousands_commas_and_not_from_inside_words():
    assert chat.numbers_in("3,000 ha, 54.8% of 2026-04-13 at km2 and B02") == {"3000", "54.8", "2026", "04", "13"}


@pytest.mark.parametrize(
    "text",
    [
        "Forest covers 54.8% of the mapped area, the largest class.",
        "The image is from 2026-04-13 and each pixel is 10 m.",  # the date is in the record, 10 m is a fixed fact
        "Regions under about 400 m² are merged into their neighbours.",
        "You asked about 2021, which is the WorldCover reference year.",  # a number from the question is allowed
        "The map has five classes, and Forest & natural vegetation is the largest.",
        "Objects such as buildings, vehicles and ships are not detected or counted.",  # the record's own limitation
        "Differences from WorldCover 2021 mix real change with errors in both maps.",  # 'change' without a claim of change
        "Scores are calibrated agreement with WorldCover-2021-derived labels, not field-verified accuracy.",
    ],
)
def test_an_answer_that_stays_inside_the_record_passes(text):
    assert _reasons(text) == []


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("About 4817 hectares are water.", "it has numbers that are not in the record: 4817"),
        ("Forest covers 55% of the area.", "it has numbers that are not in the record: 55"),
        ("The map is 90% accurate.", "it says accuracy"),
        ("Its accuracy is high.", "it says accuracy"),
        ("The forest has changed since the last image.", "it claims change"),
        ("Change was detected in the north.", "it claims change"),
        ("Farmland expanded into the forest.", "it claims change"),
        ("There is a small ship near the coast.", "it names objects the map cannot see"),
        ("Several buildings are visible here.", "it names objects the map cannot see"),
        ("A military base would show as Built-up.", "it mentions a use the licence bars"),
        ("The SAR backscatter suggests open water.", "it talks about radar"),
        ("   ", "it is empty"),
    ],
)
def test_an_answer_that_leaves_the_record_is_turned_down_with_the_reason(text, reason):
    assert reason in _reasons(text)


def test_every_reason_is_listed_not_just_the_first():
    reasons = _reasons("The map is 97% accurate and shows a ship.")

    assert len(reasons) == 3 and any("97" in r for r in reasons) and "it says accuracy" in reasons


def test_the_fixed_reply_says_what_can_be_answered_and_makes_no_claim():
    assert _reasons(chat.REJECTED_ANSWER) == []  # it would pass its own checks
    assert "I can't answer that reliably" in chat.REJECTED_ANSWER and "stored layers" in chat.REJECTED_ANSWER
    assert "optical_grounded_rejected" in chat.MESSAGE_MODES
