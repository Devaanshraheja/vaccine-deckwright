"""The agent: plan -> approve -> build -> check/critique -> revise -> render.

The loop is driven by code, not by the model. The model writes; deterministic
checks decide whether its work is good enough; only a deck with zero failing
checks is rendered.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, List, Optional

from pydantic import BaseModel, Field

from . import checks, prompts
from .llm import LLM
from .schema import Deck, DeckDraft, Source, Storyline
from .sources import read_texts

MAX_REVISIONS = 3


class Critique(BaseModel):
    issues: List[str] = Field(description="Each a concrete problem and where it is, e.g. 'P4 title: ...'")


Approver = Callable[[Storyline], Optional[str]]
"""Shows a storyline and returns None to approve it, or feedback to re-plan."""

Log = Callable[[str], None]


def _source_block(sources: List[Source], base: Path) -> str:
    texts = read_texts(sources, base)
    return "\n\n".join(
        f'<source id="{s.id}" title="{s.title}">\n{texts[s.id]}\n</source>' for s in sources
    )


class DeckAgent:
    def __init__(self, llm: LLM, log: Log = print):
        self.llm = llm
        self.log = log

    # ------------------------------------------------------------ stages

    def plan(self, brief: str, sources_text: str, feedback: Optional[str] = None,
             previous: Optional[Storyline] = None) -> Storyline:
        prompt = f"<brief>\n{brief}\n</brief>\n\n{sources_text}"
        if previous and feedback:
            prompt += (f"\n\n<previous_storyline>\n{previous.model_dump_json(indent=2)}\n</previous_storyline>"
                       f"\n\n<reviewer_feedback>\n{feedback}\n</reviewer_feedback>\nRevise the storyline.")
        return self.llm.ask(prompts.PLANNER, prompt, Storyline)

    def build(self, storyline: Storyline, sources_text: str) -> DeckDraft:
        prompt = (f"<approved_storyline>\n{storyline.model_dump_json(indent=2)}\n</approved_storyline>\n\n"
                  f"{sources_text}")
        return self.llm.ask(prompts.BUILDER, prompt, DeckDraft)

    def critique(self, deck: Deck) -> List[str]:
        return self.llm.ask(prompts.CRITIC, deck.model_dump_json(indent=2), Critique).issues

    def revise(self, deck: Deck, problems: List[str], sources_text: str) -> DeckDraft:
        listed = "\n".join(f"- {p}" for p in problems)
        prompt = (f"<deck>\n{deck.model_dump_json(indent=2, exclude={'sources'})}\n</deck>\n\n"
                  f"<issues>\n{listed}\n</issues>\n\n{sources_text}")
        return self.llm.ask(prompts.REVISER, prompt, DeckDraft)

    # ------------------------------------------------------------ the loop

    def run(self, brief: str, sources: List[Source], base: Path, approve: Approver) -> Deck:
        sources_text = _source_block(sources, base)

        self.log("Planning the storyline…")
        storyline = self.plan(brief, sources_text)
        while (feedback := approve(storyline)) is not None:
            self.log("Re-planning with your feedback…")
            storyline = self.plan(brief, sources_text, feedback, storyline)

        self.log("Writing slides and collecting evidence…")
        deck = Deck(**self.build(storyline, sources_text).model_dump(), sources=sources)

        critiqued = False
        for attempt in range(MAX_REVISIONS + 1):
            issues = checks.check(deck, base)
            fails = [i for i in issues if i.level == "fail"]
            self.log(f"Check {attempt + 1}: {checks.summary(issues, deck)}")

            problems = [str(i) for i in fails]
            if not fails and not critiqued:
                self.log("Checks pass. Asking a sceptical reviewer to challenge the story…")
                problems = self.critique(deck)
                critiqued = True
                for p in problems:
                    self.log(f"  review: {p}")
            if not problems:
                return deck
            if attempt == MAX_REVISIONS:
                break
            self.log(f"Revising ({len(problems)} issue(s))…")
            deck = Deck(**self.revise(deck, problems, sources_text).model_dump(), sources=sources)

        remaining = [i for i in checks.check(deck, base) if i.level == "fail"]
        if remaining:
            raise RuntimeError(
                f"Deck still fails {len(remaining)} check(s) after {MAX_REVISIONS} revisions:\n"
                + "\n".join(str(i) for i in remaining)
            )
        return deck


def save(deck: Deck, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(deck.model_dump(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load(path: Path) -> Deck:
    return Deck.model_validate_json(path.read_text(encoding="utf-8"))
