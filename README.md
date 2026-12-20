# Vaccine DeckWright

An AI agent that turns vaccine market research into a decision deck where **every number is checked
against its source** before a single slide is drawn.

Give it a brief ("should we expand our pharmacy network or invest in clinician engagement?") and a folder
of research files. It plans the storyline, asks you to approve it, writes the slides, and then runs a
deterministic checker over its own work: each quoted figure must appear word-for-word in a source file, each
calculated figure must recompute from its formula, and each number on a slide must trace back to one of
those facts. Failures go back to the model to fix. Only a deck with zero failures is rendered.

You get two files:

| File | What it is |
|---|---|
| `deck.pptx` | Editable PowerPoint: action titles, native charts (edit the data, the chart redraws), KPI cards, next steps |
| `deck-sources.xlsx` | The audit trail: every fact with its source file and verbatim quote; calculated facts are **live Excel formulas** over the sourced cells |

## How it works

```mermaid
flowchart LR
    A([Brief + research files]) --> P[Plan storyline<br/>governing thought, exec summary,<br/>action titles]
    P --> H{{You approve<br/>or give feedback}}
    H -- feedback --> P
    H -- approved --> B[Build deck<br/>slides + facts with quotes]
    B --> C[Deterministic checks]
    C -- failures --> R[Revise]
    R --> C
    C -- all pass --> K[Sceptical-reviewer critique]
    K -- issues --> R
    K -- sound --> O([deck.pptx + deck-sources.xlsx])
```

* **Code drives the loop, not the model.** The model writes; `checks.py` decides whether the work is good
  enough. Up to three revision rounds, then it stops and reports what is still wrong rather than shipping it.
* **Structured outputs.** Each stage returns a validated Pydantic object (`Storyline`, `DeckDraft`,
  `Critique`) through the Claude API, so there is no fragile JSON scraping.
* **Human checkpoint where it is cheapest.** The storyline is approved before any slide is written.
* **Red-team pass.** After the checks pass, a second prompt plays a sceptical executive and looks for
  titles that overclaim, logic gaps, and ignored alternatives.

### The checks

| Code | Fails when |
|---|---|
| F4 | a quote is not found word-for-word in its source file |
| F5 | a fact's value does not appear in its own quote |
| F2 | a calculated fact does not equal its formula's result |
| N1 | a number in a slide title or bullet is not backed by a fact cited on that slide |
| N2 | a number in the governing thought, executive summary or next steps matches no fact |
| T1 | an action title runs over 25 words |
| S1–S2 | a slide cites a fact that does not exist, or a chart series does not match its categories |
| D1–D2 | the executive summary is not 3–5 points, or a point has no slide proving it |

Years and population labels ("2025", "65+", "50–64") are exempt; every other number needs a fact.

## Quick start

```bash
git clone https://github.com/Devaanshraheja/vaccine-deckwright.git
cd vaccine-deckwright
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# No API key needed: check and render the included example
deckwright check  examples/rsv-pharmacy/deck.json
deckwright render examples/rsv-pharmacy/deck.json --theme teal
pytest
```

Build a new deck with the agent (needs Claude API access):

```bash
ant auth login            # or: export ANTHROPIC_API_KEY=...
deckwright build \
  --brief @examples/rsv-pharmacy/brief.md \
  --sources examples/rsv-pharmacy/sources \
  --out out/rsv
```

Options: `--theme teal|indigo|graphite`, `--effort low|medium|high|xhigh|max`, `--model <id>`,
`--yes` to skip the storyline approval. Research files can be `.md`, `.txt` or `.csv`.

## The example

`examples/rsv-pharmacy/` is a five-slide deck for a **fictional** company, Northwind Vaccines, deciding
how to invest in adult RSV vaccine channels. **All of its data is synthetic** and labelled as such in each
source file. It exists to show the format and the checks, not to describe any real market.

## Project layout

```
deckwright/
  agent.py        plan -> approve -> build -> check/critique -> revise loop
  llm.py          Claude API wrapper: structured outputs, adaptive thinking, streaming, refusal fallback
  prompts.py      stage prompts and the storyline / evidence rules
  schema.py       Pydantic models: Storyline, Fact, Slide, Deck
  checks.py       deterministic evidence and storyline checks
  formula.py      safe arithmetic over fact ids, and translation to Excel formulas
  render_pptx.py  python-pptx renderer with native charts
  render_xlsx.py  openpyxl source workbook
  cli.py          `deckwright build | check | render`
examples/rsv-pharmacy/   synthetic sources, brief and a finished spec
tests/                   checks, rendering, and the agent loop with a scripted fake model
```

## Limits

* Sources are local text files; PDFs and web search are not supported yet.
* Text fitting is by layout rules (title length, bullet count), not by measuring rendered text.
* The checker proves a number came from a source, not that the source is right.

## Acknowledgements

The idea of a separate source workbook for a consulting-style deck was inspired by open-source deck
tools such as [hire-your-mck](https://github.com/brianlee0113/hire-your-mck) (MIT). This project's code
is written independently.

## License

MIT
