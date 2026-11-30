"""answer-trace — disputed (Q1): the names of the token attributes of the span `llm`.

The contract says the span `llm` carries «токени (= полям рядка `llm_call`)» without naming the attributes.
Reading taken: each token field of the `llm_call` line is an attribute `thinkhow.<field>` —
`thinkhow.prompt_tokens`, `thinkhow.output_tokens`, `thinkhow.thought_tokens` — with the line's value.
Sealed only after the slice planner answers Q1.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from at_fakes import Gemini, attrs, configure, llm_calls, memory, one, reset_tracing, spans, vertex

from thinkhow.facilitation.types import StepOutcome
from thinkhow.platform import llm as pl

STEP = '{"answered": true, "outcome": "worked", "clearer": "yes", "said": "вийшло"}'
TOKENS = ("prompt_tokens", "output_tokens", "thought_tokens")


@pytest.fixture(autouse=True)
def fresh_trace() -> Iterator[None]:
    reset_tracing()
    yield
    reset_tracing()


# «`thinkhow.outcome`, `thinkhow.attempts`, токени; рядок `llm_call` пишеться всередині span-а»
def test_llm_span_token_attributes_are_named_after_the_llm_call_fields(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exporter = memory()
    tr = configure(exporter)
    llm = vertex(Gemini(generate_raw=STEP, stream_raw=STEP))
    capsys.readouterr()
    with tr.root("reply"):
        llm.generate_json("sys", [pl.Turn("user", "Чи вийшло?")], StepOutcome, None)
    tr.flush()
    [line] = llm_calls(capsys.readouterr().out)
    a = attrs(one(spans(exporter), "llm"))
    assert [line[t] for t in TOKENS] == [11, 7, 5]
    assert {t: a.get(f"thinkhow.{t}") for t in TOKENS} == {t: line[t] for t in TOKENS}
