import json
from pathlib import Path

import pytest

from deckwright import checks, formula
from deckwright.agent import load

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "rsv-pharmacy" / "deck.json"


@pytest.fixture
def deck():
    return load(EXAMPLE)


def codes(deck):
    return {i.code for i in checks.check(deck, EXAMPLE.parent) if i.level == "fail"}


def test_example_passes(deck):
    assert codes(deck) == set()


def test_quote_must_be_in_source(deck):
    deck.fact("F13").quote = "Among adults aged 60+, 35% were vaccinated."
    assert "F4" in codes(deck)


def test_value_must_be_in_quote(deck):
    deck.fact("F14").value = 26
    deck.fact("F14").display = "26%"
    assert "F5" in codes(deck)


def test_formula_must_recompute(deck):
    deck.fact("F11").value = 61
    assert "F2" in codes(deck)


def test_unbacked_number_in_title_fails(deck):
    deck.slides[0].title += " and grew 12% in a year"
    assert "N1" in codes(deck)


def test_unbacked_number_in_exec_summary_fails(deck):
    deck.exec_summary[0] += ", worth $47M"
    assert "N2" in codes(deck)


def test_long_title_fails(deck):
    deck.slides[0].title = " ".join(["word"] * 30)
    assert "T1" in codes(deck)


def test_series_length_must_match_categories(deck):
    deck.slides[0].chart.series[0].fact_ids.pop()
    assert "S2" in codes(deck)


def test_unknown_fact_fails(deck):
    deck.slides[1].kpis[0].fact_id = "F99"
    assert "S1" in codes(deck)


@pytest.mark.parametrize("text,expected", [
    ("58% in Q4 2025", [58]),
    ("adults 65+ and those aged 50-64", []),
    ("about 9,800 retail locations", [9800]),
    ("1.6 times as many", [1.6]),
])
def test_numbers_in(text, expected):
    assert checks.numbers_in(text) == expected


def test_formula_evaluates_and_converts():
    assert formula.evaluate("(F2 - F1) / F1 * 100", {"F1": 50, "F2": 75}) == 50
    assert formula.to_excel("F1 / F2", {"F1": "C2", "F2": "C3"}) == "=C2/C3"
    with pytest.raises(formula.FormulaError):
        formula.evaluate("__import__('os')", {})
