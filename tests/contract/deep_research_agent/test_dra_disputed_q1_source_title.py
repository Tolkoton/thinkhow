"""Disputed (Q1): one address under two link texts in a report — its source takes the FIRST link's text."""

from __future__ import annotations

from typing import Any

from thinkhow.facilitation import deep
from thinkhow.facilitation.types import DeepReady, Source
from thinkhow.platform.research import Planned, Ready


class Fixed:
    def __init__(self, state: Any) -> None:
        self.value = state

    def plan(self, brief: str, previous: str | None) -> Planned:
        raise AssertionError("collect only asks the state")

    def start(self, plan_id: str, plan: str, brief: str, deepest: bool) -> str:
        raise AssertionError("collect only asks the state")

    def state(self, research_id: str) -> Any:
        return self.value


def test_q1_a_repeated_address_keeps_the_title_of_its_first_link() -> None:
    text = "Звіт.\n\n1. [Перша назва](https://a.example/x)\n2. [b.example](https://b.example/y)\n3. [Друга](https://a.example/x)"
    got = deep.collect(Fixed(Ready(text)), "r1")
    assert got == DeepReady(
        text, (Source("Перша назва", "https://a.example/x"), Source("b.example", "https://b.example/y"))
    )
