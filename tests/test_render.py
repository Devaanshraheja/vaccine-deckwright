from pathlib import Path

from openpyxl import load_workbook
from pptx import Presentation

from deckwright import render_pptx, render_xlsx, theme
from deckwright.agent import load

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "rsv-pharmacy" / "deck.json"


def test_renders_pptx_and_workbook(tmp_path):
    deck = load(EXAMPLE)
    pptx = render_pptx.render(deck, tmp_path / "deck.pptx", theme.get("teal"))
    xlsx = render_xlsx.render(deck, tmp_path / "deck-sources.xlsx", theme.get("teal"))

    prs = Presentation(pptx)
    # cover + exec summary + content slides + next steps + appendix
    assert len(prs.slides) == len(deck.slides) + 4
    charts = sum(1 for s in prs.slides for sh in s.shapes if sh.has_chart)
    assert charts == sum(1 for s in deck.slides if s.kind.endswith("chart"))

    facts = load_workbook(xlsx)["Facts"]
    rows = {r[0]: r for r in facts.iter_rows(min_row=2, values_only=True)}
    assert rows["F11"][2].startswith("=")  # derived facts are live Excel formulas
    assert rows["F13"][5] == "S1"
