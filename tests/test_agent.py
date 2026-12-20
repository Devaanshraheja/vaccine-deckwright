"""The agent loop, with the model replaced by a scripted fake (no API calls)."""
from pathlib import Path

from deckwright.agent import Critique, DeckAgent, load
from deckwright.schema import DeckDraft, Storyline

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "rsv-pharmacy" / "deck.json"


class FakeLLM:
    def __init__(self, good: DeckDraft, bad: DeckDraft):
        self.good, self.bad, self.calls = good, bad, []

    def ask(self, system, prompt, schema, max_tokens=64000):
        self.calls.append(schema.__name__)
        if schema is Storyline:
            return Storyline(deck_title="t", audience="a", governing_thought="g", exec_summary=["a", "b", "c"], slides=[])
        if schema is Critique:
            return Critique(issues=[])
        if schema is DeckDraft:
            # first draft is broken, the revision is correct
            return self.bad if self.calls.count("DeckDraft") == 1 else self.good
        raise AssertionError(schema)


def test_agent_revises_until_checks_pass():
    deck = load(EXAMPLE)
    good = DeckDraft(**deck.model_dump(exclude={"sources"}))
    bad = good.model_copy(deep=True)
    bad.facts[12].quote = "a quote that is not in the source 31%"

    llm = FakeLLM(good, bad)
    agent = DeckAgent(llm, log=lambda _: None)
    result = agent.run("brief", deck.sources, EXAMPLE.parent, approve=lambda s: None)

    assert result.facts[12].quote == good.facts[12].quote
    assert llm.calls == ["Storyline", "DeckDraft", "DeckDraft", "Critique"]
