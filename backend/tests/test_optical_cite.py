"""How to credit and cite a map from a run, as a chat answer: the lines of the page's "Cite this map" card, with numbered sources."""

from __future__ import annotations

import re

import pytest

from app.schemas.evidence import EvidenceCitation
from app.services.optical import citation
from app.services.optical.citation_data import REFERENCES
from app.services.optical.corpus_data import SOURCES
from app.services.processing import optical_chat as chat
from app.services.processing import optical_selection_chat as sel
from app.services.processing.optical_cite import CITE_MODE, NO_BLOCK, compose_cite_answer, plain_cite_answer
import optical_selection_fixtures as fx

ANSWER = """Put these lines on a figure or map made from this run:
- Contains modified Copernicus Sentinel data 2026 [1]
- Land cover from Raikou, built on OlmoEarth v1.2 Base by Ai2 [2]
If the figure shows the WorldCover or Differs layer, or sets the map beside WorldCover, add:
- © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium [3]

To cite what the map rests on:
- Drusch et al. (2012): Sentinel-2: ESA's optical high-resolution mission for GMES operational services [4]
- Herzog et al. (2025): OlmoEarth: Stable latent image modeling for multimodal Earth observation [5]
- Tseng et al. (2026): OlmoEarth v1.2: A more efficient family of OlmoEarth models [6]
- Zanaga et al. (2022): ESA WorldCover 10 m 2021 v200 [7]

The model's licence asks you to cite Ai2 as the source when you distribute the model or work derived from it, and to pass on its use restrictions: no military or defence use, including intelligence gathering, human surveillance and policing, and no extractive use such as mining, drilling or deforestation. If you are unsure whether it covers what you share, read it. [2]

The “Cite this map” card under Land cover has the full APA 7 references, BibTeX and a methods sentence, ready to copy."""

CITE_QUESTIONS = [
    "How do I cite this map?", "How should I credit this map?", "What attribution do I need?", "What credit lines do I need?",
    "Give me the BibTeX", "Can you give me the references in APA?", "What should I put in the methods section of my paper?",
    "Can I publish this map?", "How do I cite WorldCover?", "How do I cite Sentinel-2?", "How do I cite OlmoEarth?",
    "Which paper describes the model?", "I need an acknowledgement for my thesis", "How do I reference this in a manuscript?",
]
NOT_CITE = [
    ("What licence does the model use?", "method"), ("Which classes are there?", "method"), ("How was this map made?", "method"),
    ("What does NDVI mean?", "learn"), ("How accurate is WorldCover 2021?", "learn"), ("Download the bundle", "download"),
    ("How much of the area is water?", "area"), ("Is the score credible?", "trust"), ("When was the image taken?", "imagery"),
    ("Is this military land?", "refuse_security"),
]


def _reply():
    return compose_cite_answer(fx.record(), scene_id=fx.SCENE_ID)


def test_the_answer_is_the_cards_own_lines_with_the_sources_numbered_in_order_of_use():
    reply = _reply()

    assert reply.mode == CITE_MODE == chat.message_mode("cite") == "optical_record_cite"
    assert reply.text == ANSWER


def test_every_marker_points_at_a_source_card_and_the_page_shows_them_all():
    reply = _reply()

    markers = [int(n) for n in re.findall(r"\[(\d+)\]", reply.text)]
    assert sorted(set(markers)) == list(range(1, len(reply.citations) + 1)) and 1 <= len(reply.citations) <= 8
    first_use = list(dict.fromkeys(markers))
    assert first_use == sorted(first_use)  # numbered in the order they are first used


def test_the_cards_are_reference_documents_that_validate_and_can_be_opened():
    reply = _reply()

    parsed = [EvidenceCitation.model_validate(c) for c in reply.citations]
    assert {c.source_type for c in parsed} == {"reference_doc"}
    assert [c.provenance["label"] for c in parsed] == [
        SOURCES[i].title for i in ("sentinel-notice", "olmoearth-licence", "wc-pum", "drusch-2012", "olmoearth-v1", "olmoearth-v12", "wc-zenodo")
    ]
    for card in parsed:
        assert card.provenance["entry"] == "cite" and card.provenance["url"].startswith("https://") and card.provenance["verified_on"]
        assert card.why_provided.startswith("Cited for: ") and card.provenance["is_detector_evidence"] is False
        assert str(card.scene_id) == fx.SCENE_ID


def test_it_says_what_the_page_card_says():
    block = citation.compose(fx.record())
    text = _reply().text

    for line in block["credit_lines"]:
        assert f"- {line['text']}" in text
    for ref in block["references"]:
        assert f"- {citation.narrative(REFERENCES[ref['id']])}: {REFERENCES[ref['id']].apa_title}" in text
    assert next(c for c in block["conditions"] if c["id"] == "olmoearth")["text"] in text


def test_plain_text_is_the_same_answer_without_markers():
    plain = plain_cite_answer(fx.record())

    assert not re.search(r"\[\d+\]", plain) and "- Contains modified Copernicus Sentinel data 2026\n" in plain
    assert re.sub(r"[ \t]*\[\d+\]", "", ANSWER) == plain
    assert chat.compose_optical_answer("cite", fx.record()) == plain


def test_a_record_that_is_not_a_land_cover_record_gets_a_plain_reply_and_no_sources():
    reply = compose_cite_answer({"record_type": "other"}, scene_id=fx.SCENE_ID)

    assert reply.mode == CITE_MODE and reply.text == NO_BLOCK and reply.citations == []


def test_a_base_model_whose_report_is_not_listed_still_gets_the_other_sources():
    record = fx.record()
    record["lulc"]["model"]["base_model"] = "allenai/OlmoEarth-v1_3-Base"

    reply = compose_cite_answer(record, scene_id=fx.SCENE_ID)

    assert "Tseng" not in reply.text and "Herzog" not in reply.text and "Drusch et al. (2012)" in reply.text and "Zanaga et al. (2022)" in reply.text
    assert [c["provenance"]["label"] for c in reply.citations][-2:] == [SOURCES["drusch-2012"].title, SOURCES["wc-zenodo"].title]
    assert "OlmoEarth v1.3 Base by Ai2" in reply.text


def test_the_wording_rules_hold_agreement_never_accuracy_and_no_change_detection():
    text = _reply().text

    assert not re.search(r"accura|change detection|has changed|detected change", text, flags=re.I)


@pytest.mark.parametrize("question", CITE_QUESTIONS)
def test_a_question_about_crediting_or_citing_the_map_is_a_cite_question(question):
    assert chat.classify_optical_query(question) == "cite", question
    for selection in (None, "point", "area"):
        route = sel.route_question(question, selection)
        assert (route.scope, route.intent) == ("run", "cite"), (question, selection)


@pytest.mark.parametrize(("question", "intent"), NOT_CITE)
def test_nearby_questions_keep_the_intents_they_had(question, intent):
    assert chat.classify_optical_query(question) == intent, question


def test_citing_the_map_is_answered_without_the_language_model_in_every_mode_the_database_knows():
    assert "optical_record_cite" in chat.MESSAGE_MODES and "cite" in chat.ANSWER_INTENTS
    assert chat.compose_optical_answer("cite", fx.record()) is not None
