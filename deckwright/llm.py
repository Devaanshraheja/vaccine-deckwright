"""Thin wrapper around the Claude API that returns validated Pydantic objects."""
from __future__ import annotations

import os
from typing import Type, TypeVar

import anthropic
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

MODEL = os.environ.get("DECKWRIGHT_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("DECKWRIGHT_EFFORT", "high")
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(RuntimeError):
    pass


class LLM:
    """One call = one structured answer.

    * Structured outputs: the response is parsed straight into ``schema``.
    * Adaptive thinking at a configurable effort level.
    * Streaming, so long decks never hit an HTTP timeout.
    * Server-side refusal fallback, so a false-positive safety decline is
      retried on another model inside the same call.
    """

    def __init__(self, model: str = MODEL, effort: str = EFFORT, client: anthropic.Anthropic | None = None):
        self.model = model
        self.effort = effort
        self.client = client or anthropic.Anthropic()
        self.usage = {"input_tokens": 0, "output_tokens": 0}

    def ask(self, system: str, prompt: str, schema: Type[T], max_tokens: int = 64000) -> T:
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort},
                output_format=schema,
                betas=[FALLBACK_BETA],
                fallbacks="default",
            ) as stream:
                message = stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise LLMError("Claude API credentials missing or invalid: run `ant auth login` "
                           "or set ANTHROPIC_API_KEY") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Rate limited by the Claude API after retries; try again shortly") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("Could not reach the Claude API; check your network") from exc

        self.usage["input_tokens"] += message.usage.input_tokens
        self.usage["output_tokens"] += message.usage.output_tokens

        if message.stop_reason == "refusal":
            detail = getattr(message.stop_details, "explanation", None) if message.stop_details else None
            raise LLMError(f"The model declined this request{': ' + detail if detail else ''}")
        if message.stop_reason == "max_tokens":
            raise LLMError(f"Response hit max_tokens={max_tokens} before finishing; use fewer slides or sources")
        parsed = message.parsed_output
        if parsed is None:
            raise LLMError("The model returned no structured output")
        return parsed
