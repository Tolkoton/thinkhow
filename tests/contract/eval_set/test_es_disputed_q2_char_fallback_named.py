"""DISPUTED — question Q2 (slice eval-set; slice tester, from the contract, not the code).

«`count_tokens` кидає → символи / 4, і звіт це каже». The contract does not say in which words. Reading
taken: the report (`.md` or `.json`) names the fallback with the contract's own «/ 4», and says it only when
`count_tokens` failed.
"""

import re
from pathlib import Path

from es_fakes import Clock, Stand, case, go, md

FALLBACK = re.compile(r"/\s*4\b")


def _boom(text: str) -> int:
    raise RuntimeError("count_tokens is down")


def test_q2_count_tokens_raising_is_named_as_chars_over_four(tmp_path: Path) -> None:
    counted = go([case("x")], Stand({}), tmp_path / "a", Clock(), count=lambda text: 7)
    fallback = go([case("x")], Stand({}), tmp_path / "b", Clock(), count=_boom)
    assert fallback.exit == 0
    said = md(fallback) + Path(fallback.json_path).read_text(encoding="utf-8")
    assert FALLBACK.search(said)
    plain = md(counted) + Path(counted.json_path).read_text(encoding="utf-8")
    assert not FALLBACK.search(plain)
