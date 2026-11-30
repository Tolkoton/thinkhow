"""Slice fde-case, Hardest seam 7 (the builder's own test): the new card does not copy the case it is
judged on.

The set's guard (`product_cards/test_pc_invariants.py::test_I3_…`) reads only `case["text"]`; the
codecentric document lives in a `document` file and the topic's model turn #2 in the `history` of the
`fde-*` cases, which that guard does not see. Here no six words in a row of any `document` file of the set,
nor of any `history` text of an `fde-*` case, stand in one router item of `fde-case`.
"""

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
ROUTING = ROOT / "tests" / "fixtures" / "routing"


def _normalise() -> Any:
    path = ROOT / "tests" / "live" / "test_router_live.py"
    spec = importlib.util.spec_from_file_location("fde_seam7_live", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.normalise


normalise = _normalise()


def six_grams(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"[\w']+", normalise(text))
    return {tuple(words[i : i + 6]) for i in range(len(words) - 5)}


def case_sources() -> list[str]:
    cases = yaml.safe_load((ROUTING / "cases.yaml").read_text(encoding="utf-8"))["cases"]
    texts: list[str] = []
    for case in cases:
        for turn in [case, *case.get("history", [])]:
            if "document" in turn:
                texts.append((ROUTING / turn["document"]).read_text(encoding="utf-8"))
        if str(case["id"]).startswith("fde-"):
            texts += [str(t["text"]) for t in case.get("history", [])]
    return texts


def router_items() -> list[str]:
    router = yaml.safe_load((ROOT / "cards" / "fde-case.yaml").read_text(encoding="utf-8"))["router"]
    return [router["needs"], *router["when_yes"], *router["when_no"], *router["signals"]]


def test_the_guard_sees_the_document_and_the_history_texts() -> None:
    sources = case_sources()
    assert any("codecentric" in s.lower() for s in sources), "the case document is not among the sources"
    assert len(sources) >= 2, "the history texts of the fde-* cases are not among the sources"


def test_the_guard_catches_a_quoted_line_of_the_document() -> None:
    document = (ROUTING / "fde" / "codecentric-case.txt").read_text(encoding="utf-8")
    words = re.findall(r"[\w']+", normalise(document))
    quoted = "Ознака: " + " ".join(words[40:47])
    grams = set().union(*(six_grams(s) for s in case_sources()))
    assert six_grams(quoted) & grams, "a seven-word quote of the document is not caught"


def test_no_six_words_of_a_document_or_an_fde_history_stand_in_a_router_item_of_fde_case() -> None:
    grams: set[tuple[str, ...]] = set().union(*(six_grams(s) for s in case_sources()))
    assert grams
    for item in router_items():
        hit = six_grams(item) & grams
        assert not hit, (item[:80], sorted(hit)[:3])
