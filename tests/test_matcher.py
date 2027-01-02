"""Testy silnika na małym korpusie, bez bazy danych."""

import pytest

from src.engine.matcher import ClauseMatcher, split_sentences

CORPUS = [
    {"id_klauzuli": 1, "artykuly": [],
     "tresc_klauzuli": "Sądem właściwym do rozstrzygania sporów jest sąd siedziby spółki."},
    {"id_klauzuli": 2, "artykuly": [],
     "tresc_klauzuli": "Opłata rezerwacyjna nie podlega zwrotowi."},
]


def test_abbreviations_and_wrapped_lines_stay_together() -> None:
    text = "1. Zgodnie z art. 5 ust. 2 umowy najemca płaci\nkaucję w terminie."
    assert split_sentences(text) == [
        "Zgodnie z art. 5 ust. 2 umowy najemca płaci kaucję w terminie."
    ]


def test_identical_clause_is_alert() -> None:
    result = ClauseMatcher(CORPUS).analyze(CORPUS[1]["tresc_klauzuli"])[0]
    assert result.level == "ALERT"
    assert result.matches[0].clause_id == 2


def test_unrelated_sentence_has_no_match() -> None:
    result = ClauseMatcher(CORPUS).analyze("Kot śpi spokojnie na parapecie okna.")[0]
    assert result.level == "NO_MATCH"
    assert "Nie oznacza" in result.note


def test_empty_input_and_empty_corpus() -> None:
    assert ClauseMatcher(CORPUS).analyze("  ") == []
    with pytest.raises(ValueError):
        ClauseMatcher([])