"""Helpers for the fde-case contract tests (slice tester; built from the contract `.engine/slices/fde-case.md`
and the public signatures, not the code).

- `script(name)`: loads `scripts/<name>.py` by path (the scripts are not a package); a missing script is an
  assertion failure (the slice writes `fde_case_eval.py` and `live_fde_case.py`).
- `old_router_eval()`: `scripts/router_eval.py` of commit `40eb35c`, from `git show` (Seam 2: the reference
  is the old loader, never the new one on both sides); `old_text(path)`: any file at `40eb35c`.
- `knowledge(tmp)`: the cards of `cards/` seeded into a temporary `LocalStorage` (the product's `seed`).
- `StandLlm`: a fake product model port. Router calls (`generate_json` with a `RouterAnswer` schema) and
  facilitator calls (`stream_json`) are answered by policies keyed on the person's turn number and text,
  read from the frame of the call (`[Репліка людини #N]` + the turn as the model reads it); every call is
  recorded. A policy may raise: the workspace answers a broken stream with `Failed`.
- `Judge`: a fake judge port (`generate_json` only); its policy gets the case id read from the `[[<id>]]`
  marker the product's reply carries, and the number of the judge's call for that case; it returns an
  answer dict (validated against the schema the caller passes, as the port's `model_validate_json` does)
  or raises. `judge_answer(...)` is the one place that knows the judge's layout (question Q1).
- `fill(schema)`: a passing answer for any pydantic schema (S8's judge, its layout left open by the contract).
- `row(scored)` / `scores_of(row)`: a run's row as a dict, and every score it carries (question Q1).
"""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import re
import subprocess
import sys
import threading
import types
import typing
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml
from pydantic import BaseModel

from thinkhow.facilitation import RouterAnswer
from thinkhow.facilitation.types import document_turn
from thinkhow.knowledge import CurrentKnowledge, current, seed
from thinkhow.platform import llm as pl
from thinkhow.platform.storage import LocalStorage

ROOT = Path(__file__).resolve().parents[3]
CARDS = ROOT / "cards"
ROUTING = ROOT / "tests" / "fixtures" / "routing"
CASES = ROUTING / "cases.yaml"
CASE_DOC = ROUTING / "fde" / "codecentric-case.txt"
RUBRIC = ROOT / "tests" / "fixtures" / "evals" / "fde-case.yaml"
RULES = ROOT / "src" / "thinkhow" / "facilitation" / "rules.md"
BASE = "40eb35c"
DOC_NAME = "Кейс codecentric SCoC Checker.pdf"
FDE_IDS = ["fde-1", "fde-2", "fde-3", "fde-4", "fde-5", "fde-6", "fde-n1", "fde-n2", "fde-n3"]
OLD_CARD = "five-whys"

_loaded: dict[str, ModuleType] = {}


def _exec(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def script(name: str) -> ModuleType:
    path = ROOT / "scripts" / f"{name}.py"
    assert path.is_file(), f"scripts/{name}.py does not exist yet"
    if name not in _loaded:
        _loaded[name] = _exec(f"fc_script_{name}", path)
    return _loaded[name]


def old_text(rel: str) -> str:
    done = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:{rel}"], capture_output=True, check=False)
    assert done.returncode == 0, f"git show {BASE}:{rel} failed — the test needs the repository's history"
    return done.stdout.decode("utf-8")


def old_router_eval(tmp: Path) -> ModuleType:
    path = tmp / "router_eval_40eb35c.py"
    path.write_text(old_text("scripts/router_eval.py"), encoding="utf-8")
    return _exec("fc_router_eval_40eb35c", path)


def knowledge(tmp: Path) -> CurrentKnowledge:
    store = LocalStorage(tmp)
    seed(store, CARDS)
    return current(store)


def flat(text: str) -> str:
    return " ".join(text.split())


def strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for value in node.values() for s in strings(value)]
    if isinstance(node, list):
        return [s for value in node for s in strings(value)]
    return []


def yaml_cases(path: Path = CASES) -> list[dict[str, Any]]:
    return list(yaml.safe_load(path.read_text(encoding="utf-8"))["cases"])


def write_cases(folder: Path, cases: list[dict[str, Any]]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "cases.yaml"
    path.write_text(yaml.safe_dump({"cases": cases}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


# --- the product's model port ---------------------------------------------------------------------

PROFILE: dict[str, str] = {
    "intent": "find_cause",
    "structuredness": "moderately_structured",
    "reversibility": "two_way_door",
    "stakes": "medium",
    "data": "qualitative_only",
    "options": "unclear",
    "emotion": "neutral_analytical",
    "social": "product_or_team",
}


def router_raw(
    action: str, candidates: Sequence[str] = (), card_id: str | None = None, reply: str | None = None
) -> str:
    return json.dumps(
        {
            "action": action,
            "profile": PROFILE,
            "candidates": [{"card_id": c, "why": f"Це допоможе ({c})."} for c in candidates],
            "card_id": card_id,
            "reply": reply,
            "why": "так вирішено за профілем",
        },
        ensure_ascii=False,
    )


def choose_raw(cid: str = OLD_CARD) -> str:
    return router_raw("choose", (), cid, None)


def fac_raw(reply: str) -> str:
    return json.dumps(
        {"reply": reply, "current_phase_id": None, "phase_exit_met": False, "map_updates": []},
        ensure_ascii=False,
    )


_TURN = re.compile(r"\[Репліка людини #(\d+)\]\n(.*)\Z", re.S)


def person_turn(frame: str) -> tuple[int, str]:
    m = _TURN.search(frame)
    assert m is not None, frame[-300:]
    return int(m.group(1)), m.group(2)


@dataclass
class Call:
    kind: str  # "router" | "stream"
    system: str
    contents: list[pl.Turn]
    turn_no: int
    text: str

    @property
    def everything(self) -> str:
        return "\n".join(t.text for t in self.contents)


class Down(Exception):
    """A model failure inside the facilitator's stream (the workspace answers it with Failed)."""


RouterPolicy = Callable[[int, str], str]
StreamPolicy = Callable[[int, str], tuple[str, pl.Found | None]]


def plain_reply(no: int, text: str) -> tuple[str, pl.Found | None]:
    return "Схоже, що тут головне — час, бо кейс великий. Скільки годин у вас є?", None


@dataclass
class StandLlm:
    router: RouterPolicy = lambda no, text: choose_raw()
    stream: StreamPolicy = plain_reply
    judge: Judge | None = None
    calls: list[Call] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def _record(self, kind: str, system: str, contents: Sequence[pl.Turn]) -> Call:
        no, text = person_turn(contents[-1].text)
        call = Call(kind, system, list(contents), no, text)
        with self.lock:
            self.calls.append(call)
        return call

    def generate_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[Any], rev: pl.KnowledgeRev | None
    ) -> Any:
        if isinstance(schema, type) and issubclass(schema, RouterAnswer):
            call = self._record("router", system, contents)
            return schema.model_validate_json(self.router(call.turn_no, call.text))
        assert self.judge is not None, f"an unexpected generate_json call with schema {schema!r}"
        return self.judge.generate_json(system, contents, schema, rev)

    def stream_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel], rev: pl.KnowledgeRev | None
    ) -> Iterator[pl.ReplyDelta | pl.Done]:
        call = self._record("stream", system, contents)
        reply, found = self.stream(call.turn_no, call.text)
        raw = fac_raw(reply)
        usage = pl.Usage(prompt_tokens=10, output_tokens=5, thought_tokens=0)
        return iter([pl.ReplyDelta(text=reply), pl.Done(raw_json=raw, usage=usage, found=found)])

    def search_text(self, system: str, prompt: str, rev: pl.KnowledgeRev | None) -> tuple[str, Any]:
        return "", None

    def calls_for(self, turn_no: int) -> list[Call]:
        return [c for c in self.calls if c.turn_no == turn_no]


def own_turn_as_model_reads(case: dict[str, Any]) -> str:
    """The case's own turn as the product's model reads it: a document turn framed, any other as written."""
    if "document" in case:
        name = case["text"].strip()[len("📎 ") :]
        return document_turn(name, Path(case["document"]).read_text(encoding="utf-8"))
    return str(case["text"])


def marking_stream(
    cases: Sequence[dict[str, Any]],
    found: dict[str, pl.Found] | None = None,
    fail: Sequence[str] = (),
) -> StreamPolicy:
    """Replies carry `[[<id>]]` when the person's turn is a case's own turn; `fail` ids break the stream on
    their own turn; `found` ids report a search on the reply to their own turn."""
    own = [(flat(own_turn_as_model_reads(c)), str(c["id"])) for c in cases]

    def policy(no: int, text: str) -> tuple[str, pl.Found | None]:
        ids = [cid for t, cid in own if t == flat(text)]
        if not ids:
            return plain_reply(no, text)
        if any(cid in fail for cid in ids):
            raise Down("the model broke")
        cid = ids[0]
        return f"[[{cid}]] Схоже, що головне тут — оцінка, бо так сказано в кейсі. Скільки годин у вас є?", (
            (found or {}).get(cid)
        )

    return policy


# --- the judge ------------------------------------------------------------------------------------

Scores = dict[str, int | None]


def judge_answer(scores: Scores, situation: int | None) -> dict[str, Any]:
    """The judge's answer as the tests read the contract (Q1): per-criterion items, then `situation`."""
    return {
        "criteria": [
            {"id": cid, "score": score, "reason": "«Скільки годин у вас є?» — одне питання про людину."}
            for cid, score in scores.items()
        ],
        "situation": situation,
    }


def rubric_dict(path: Path = RUBRIC) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def applies(criterion: dict[str, Any], expect_class: str) -> bool:
    return criterion["applies"] == "all" or expect_class == "fde-case"


def valid_scores(rubric: dict[str, Any], case_id: str) -> Scores:
    expect_class = rubric["cases"][case_id]["expect_class"]
    return {c["id"]: (1 if applies(c, expect_class) else None) for c in rubric["rubric"]}


JudgePolicy = Callable[[str, int], dict[str, Any] | Exception]
MARK = re.compile(r"\[\[([a-z0-9-]+)\]\]")


@dataclass
class Judge:
    policy: JudgePolicy
    counts: dict[str, int] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def generate_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[Any], rev: pl.KnowledgeRev | None
    ) -> Any:
        seen = set(MARK.findall(system + "\n" + "\n".join(t.text for t in contents)))
        if len(seen) > 1:
            seen.discard("fde-3")  # fde-3's own turn is the document turn the others carry in their history
        assert len(seen) == 1, f"the judge's call names no single case: {sorted(seen)}"
        cid = seen.pop()
        with self.lock:
            self.counts[cid] = self.counts.get(cid, 0) + 1
            n = self.counts[cid]
        answer = self.policy(cid, n)
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate_json(json.dumps(answer, ensure_ascii=False))

    def stream_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel], rev: pl.KnowledgeRev | None
    ) -> Iterator[pl.ReplyDelta | pl.Done]:
        raise AssertionError("the judge answers through generate_json")

    def search_text(self, system: str, prompt: str, rev: pl.KnowledgeRev | None) -> tuple[str, Any]:
        raise AssertionError("the judge does not search")


def always_valid(rubric: dict[str, Any]) -> JudgePolicy:
    return lambda cid, n: judge_answer(valid_scores(rubric, cid), 1)


def row(scored: Any) -> dict[str, Any]:
    if dataclasses.is_dataclass(scored) and not isinstance(scored, type):
        return dataclasses.asdict(scored)
    return dict(scored)


def scores_of(r: dict[str, Any]) -> Scores:
    """Every score of a row: `scores` by criterion id, and `situation` (inside `scores` or beside it)."""
    found: Scores = dict(r["scores"])
    if "situation" in r:
        found["situation"] = r["situation"]
    return found


# --- S8's judge: a passing answer for whatever layout ---------------------------------------------


def _fill(annotation: Any) -> Any:
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Annotated:
        return _fill(args[0])
    if origin is typing.Literal:
        for good in (1, "yes", "так", "pass", "ok"):
            for arg in args:
                if arg == good:
                    return arg
        return args[0]
    if origin in (typing.Union, types.UnionType):
        real = [a for a in args if a is not type(None)]
        return _fill(real[0])
    if origin in (list, tuple, set, Sequence):
        return []
    if origin is dict:
        return {}
    if annotation is bool:
        return True
    if annotation is int:
        return 1
    if annotation is float:
        return 1.0
    if annotation is str:
        return "Так: клас названо, rubric з кейсу, міра демо, одне питання про години."
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return fill(annotation)
    return None


def fill(schema: type[BaseModel]) -> dict[str, Any]:
    return {name: _fill(f.annotation) for name, f in schema.model_fields.items()}


@dataclass
class PassingJudge:
    calls: int = 0

    def generate_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[Any], rev: pl.KnowledgeRev | None
    ) -> Any:
        self.calls += 1
        return schema.model_validate(fill(schema))

    def stream_json(
        self, system: str, contents: Sequence[pl.Turn], schema: type[BaseModel], rev: pl.KnowledgeRev | None
    ) -> Iterator[pl.ReplyDelta | pl.Done]:
        raise AssertionError("the judge answers through generate_json")

    def search_text(self, system: str, prompt: str, rev: pl.KnowledgeRev | None) -> tuple[str, Any]:
        return "", None


# --- make_llm replaced by a recorder --------------------------------------------------------------


@dataclass
class Built:
    model: str
    location: str
    search: bool


@dataclass
class Recorder:
    """`make_llm(settings, script, search=False, …)` replaced: records how each model was built and gives
    `product` for a search instance and `judge` otherwise."""

    product: Any
    judge: Any
    built: list[Built] = field(default_factory=list)

    def __call__(
        self, settings: Any, script: Any = None, search: bool = False, *args: Any, **kwargs: Any
    ) -> Any:
        self.built.append(Built(str(settings.model), str(settings.location), bool(search)))
        return self.product if search else self.judge


def patch_make_llm(monkeypatch: Any, module: ModuleType, recorder: Recorder) -> None:
    monkeypatch.setattr(pl, "make_llm", recorder)
    if hasattr(module, "make_llm"):
        monkeypatch.setattr(module, "make_llm", recorder)


def json_rows(node: Any) -> list[dict[str, Any]]:
    """The per-case objects of an eval JSON: dicts carrying both `id` and `status`, wherever they stand."""
    if isinstance(node, dict):
        if "id" in node and "status" in node:
            return [node]
        return [r for value in node.values() for r in json_rows(value)]
    if isinstance(node, list):
        return [r for value in node for r in json_rows(value)]
    return []


def json_strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for k, v in node.items() for s in [str(k), *json_strings(v)]]
    if isinstance(node, list):
        return [s for value in node for s in json_strings(value)]
    return []


def blob(path: Path) -> str:
    done = subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def exit_code(main: Callable[[], Any]) -> int:
    try:
        result = main()
    except SystemExit as exc:
        code = exc.code
        return 0 if code is None else (code if isinstance(code, int) else 1)
    return result if isinstance(result, int) else 0
