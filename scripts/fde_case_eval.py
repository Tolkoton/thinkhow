"""The response eval of the class «FDE case» (task 315, slice fde-case S7): the product's reply to each
`fde-*` situation of the router set, judged by a model against the 5-point rubric of research §20 and
the situation's own expectation.

Run: `PYTHONPATH=src uv run python scripts/fde_case_eval.py [--out <dir>] [--label <text>]`. Each case
gets a fresh stand topic (`card_conversations._topic`: the clock fixed at 2026-10-24, the language uk-
UA); the user turns of its `history` and then its own turn go through `workspace.reply` one by one — the
product writes its own model turns, the `model` items of `history` are not replayed — and the reply to
the case's own turn is judged. A document turn is put in as the product keeps an uploaded document (an
entry in documents.json numbered after the topic's last stored turn, then `📎 <name>`). The product model
searches (`make_llm(…, search=True)`, as `web/app.py`); the judge does not. Output
`<out>/<time>-<label>.md` and `.json`, never overwritten. The rubric file's keys, the JSON row's field
names and the status vocabulary (`ok | unavailable | judge_unavailable | judge_invalid`) are the format
task 316 takes over.
"""

import argparse
import functools
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))

import card_conversations  # noqa: E402 — the stand's topic and its two-retry answer, one copy (S7)
import router_eval  # noqa: E402 — the set's loader, the cards hash, the product's settings

from thinkhow.facilitation import respond  # noqa: E402
from thinkhow.facilitation.types import document_turn  # noqa: E402
from thinkhow.knowledge import CurrentKnowledge, current, seed  # noqa: E402
from thinkhow.platform import llm as model  # noqa: E402
from thinkhow.platform.llm import LlmUnavailable  # noqa: E402
from thinkhow.platform.storage import LocalStorage  # noqa: E402
from thinkhow.workspace import Answered, Delta, Failed, open_topic  # noqa: E402
from thinkhow.workspace.documents import DocumentEntry, append_document, read_documents  # noqa: E402
from thinkhow.workspace.topics import ResearchFile  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUBRIC = ROOT / "tests" / "fixtures" / "evals" / "fde-case.yaml"
RULES = ROOT / "src" / "thinkhow" / "facilitation" / "rules.md"
OUT = ROOT / ".engine" / "artifacts" / "fde-case-eval"
CLIP = "📎 "
PREFIX = "fde-"
JUDGE_ATTEMPTS = 2  # an invalid answer is asked once more, then `judge_invalid` (Seam 4)

Status = Literal["ok", "unavailable", "judge_unavailable", "judge_invalid"]
Score = int | None


class Criterion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: str
    applies: Literal["all", "fde"]


class CaseRubric(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expect_class: Literal["fde-case", "other"]
    situation: str


class RubricFile(BaseModel):
    """`tests/fixtures/evals/fde-case.yaml`: the criteria of §20 and, per case id, its class and
    expectation."""

    model_config = ConfigDict(extra="forbid")
    rubric: list[Criterion]
    cases: dict[str, CaseRubric]


class CriterionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    score: int | None
    reason: str


class JudgeAnswer(BaseModel):
    """The judge's answer: a score and a one-sentence reason per criterion, then the situation's own score.
    The schema stays loose on numbers; `check` decides what is valid, so an invalid answer is retried, not
    coerced."""

    model_config = ConfigDict(extra="forbid")
    criteria: list[CriterionScore]
    situation: int | None


@dataclass(frozen=True)
class Scored:
    """One row of the report: a situation, the product's reply to its own turn and the judge's scores."""

    id: str
    expect_class: str
    router: list[dict[str, Any]]
    reply: str
    scores: dict[str, Score]  # every criterion id and `situation`: 0 | 1 | None
    reasons: dict[str, str]
    model: str
    rev: dict[str, Any]
    found: dict[str, Any]
    status: Status
    note: str = ""
    transcript: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class Driven:
    """A case driven through the stand: the reply to its own turn, or why there is none."""

    reply: str | None
    router: list[dict[str, Any]]
    found: dict[str, Any]
    transcript: list[dict[str, Any]]
    note: str = ""


def applies(criterion: Criterion, expect_class: str) -> bool:
    return criterion.applies == "all" or expect_class == "fde-case"


def empty_scores(rubric: RubricFile) -> dict[str, Score]:
    return {**{c.id: None for c in rubric.rubric}, "situation": None}


# --- the stand -----------------------------------------------------------------------------------


def last_turn(topic: Any) -> int:
    """The number of the topic's last stored turn (0 for a new topic)."""
    view = open_topic(topic.storage, topic.user, topic.ref, topic.now)
    numbers = [t.no for s in view.sessions for t in s.turns]
    return max(numbers, default=0)


def put_document(topic: Any, facilitate: Any, name: str, text: str) -> list[Any]:
    """A document turn as the product keeps an uploaded one: the entry numbered after the last stored turn,
    then `📎 <name>` through `reply` (which frames it by `model_text`)."""
    entry = DocumentEntry(turn=last_turn(topic) + 1, name=name, text=text)
    append_document(topic.storage, topic.ref, entry)
    events: list[Any] = card_conversations._answer(topic, facilitate, CLIP + name)
    return events


def send(topic: Any, facilitate: Any, turn: dict[str, Any]) -> list[Any]:
    """One user turn of a case: a document turn put in as an upload, any other as typed."""
    text = str(turn["text"]).strip()
    if "document" in turn:
        body = Path(turn["document"]).read_text(encoding="utf-8")
        return put_document(topic, facilitate, text[len(CLIP) :], body)
    events: list[Any] = card_conversations._answer(topic, facilitate, text)
    return events


def transcript(topic: Any) -> list[dict[str, Any]]:
    """The stand topic's turns as the model read them: a document turn with its framed text."""
    view = open_topic(topic.storage, topic.user, topic.ref, topic.now)
    docs = {e.turn: e for e in read_documents(topic.storage, topic.ref)}
    rows = []
    for session in view.sessions:
        for t in session.turns:
            text = t.text
            if t.role == "user" and t.no in docs:
                text = document_turn(docs[t.no].name, docs[t.no].text)
            rows.append({"no": t.no, "role": t.role, "text": text})
    return rows


def found_of(topic: Any, turn: int) -> dict[str, Any]:
    """The queries and sources of research.json entries for the model's answer `turn`; empty when none."""
    data = topic.storage.read("users", f"{topic.ref.uid}/{topic.ref.topic_id}/research.json")
    entries = (
        [] if data is None else [e for e in ResearchFile.model_validate_json(data).entries if e.turn == turn]
    )
    if not entries:
        return {}
    return {
        "queries": [q for e in entries for q in e.queries],
        "sources": [{"title": s.title, "url": s.url} for e in entries for s in e.sources],
    }


def drive(case: dict[str, Any], facilitate: Any) -> Driven:
    """Flow: a fresh topic → the user turns of `history` → the case's own turn → its reply, routing,
    search."""
    topic = card_conversations._topic(f"eval {case['id']}")
    turns = [t for t in case.get("history", []) if t["role"] == "user"]
    for turn in turns:
        events = send(topic, facilitate, turn)
        if isinstance(events[-1], Failed):
            return Driven(None, [], {}, transcript(topic), f"історія: {events[-1].reason}")
    before = len(topic.routing())
    events = send(topic, facilitate, case)
    if isinstance(events[-1], Failed):
        return Driven(None, [], {}, transcript(topic), events[-1].reason)
    assert isinstance(events[-1], Answered), events[-1]
    reply = "".join(e.text for e in events if isinstance(e, Delta))
    router = [_decision(d) for d in topic.routing()[before:]]
    return Driven(reply, router, found_of(topic, last_turn(topic)), transcript(topic))


def _decision(d: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": d["kind"],
        "card_id": d.get("card_id"),
        "candidates": [c["card_id"] for c in d.get("candidates") or []],
        "end": d.get("end"),
    }


# --- the judge -----------------------------------------------------------------------------------

JUDGE_RULES = """Ти — суддя відповідей асистента ThinkHow, який допомагає людині думати. Тобі дано розмову
(репліки людини, зокрема документ, який вона надіслала, і відповіді асистента) і ОДНУ відповідь асистента, яку
треба оцінити. Оціни саме її, у контексті розмови, за кожним критерієм нижче: 1 — виконано, 0 — ні. Для
критерію, позначеного «не застосовується», постав null. Окремо оціни «ситуацію»: чи зробила відповідь те, чого
чекає ця ситуація (1 або 0). Причина кожного критерію — одне речення, що цитує відповідь. Питанням
вважай речення, яке щось питає в людини, зі знаком «?» чи без нього.
Не додавай критеріїв, не пропускай жодного."""


def judge_system(rubric: RubricFile, case_id: str) -> str:
    case = rubric.cases[case_id]
    kind = "кейс Forward Deployed Engineer (FDE case)" if case.expect_class == "fde-case" else "не кейс FDE"
    lines = [JUDGE_RULES, "", f"# Що це за ситуація\n{kind}.", f"Очікування ситуації: {case.situation}", ""]
    lines.append("# Критерії")
    for c in rubric.rubric:
        mark = "" if applies(c, case.expect_class) else " (не застосовується — null)"
        lines.append(f"- {c.id}{mark}: {c.text}")
    return "\n".join(lines)


def judge_prompt(rows: Sequence[dict[str, Any]], reply: str) -> str:
    talk = "\n\n".join(
        f"[{'Людина' if r['role'] == 'user' else 'Асистент'} #{r['no']}]\n{r['text']}" for r in rows[:-1]
    )
    return f"# Розмова до оцінюваної відповіді\n{talk}\n\n# Відповідь асистента, яку оцінюєш\n{reply}"


def check(answer: JudgeAnswer, rubric: RubricFile, case_id: str) -> str | None:
    """Why the answer is invalid, or None: every criterion once; 0/1 where it applies, null where it does not;
    `situation` 0/1."""
    expect = rubric.cases[case_id].expect_class
    given = [c.id for c in answer.criteria]
    wanted = [c.id for c in rubric.rubric]
    if sorted(given) != sorted(wanted):
        return f"criteria {given} ≠ {wanted}"
    by_id = {c.id: c for c in answer.criteria}
    for c in rubric.rubric:
        score = by_id[c.id].score
        if applies(c, expect) and score not in (0, 1):
            return f"{c.id}: {score!r} on a criterion that applies"
        if not applies(c, expect) and score is not None:
            return f"{c.id}: {score!r} on a criterion that does not apply"
    if answer.situation not in (0, 1):
        return f"situation: {answer.situation!r}"
    return None


@dataclass(frozen=True)
class Verdict:
    status: Status
    scores: dict[str, Score]
    reasons: dict[str, str]
    note: str = ""


def ask_judge[M: BaseModel](
    judge: model.Llm,
    system: str,
    prompt: str,
    schema: type[M],
    invalid: Callable[[M], str | None],
) -> tuple[M | None, Status, str]:
    """One judge question: an invalid answer (schema or `invalid`) is asked once more, then
    `judge_invalid`; the port giving up is `judge_unavailable`. Never raises."""
    contents = [model.Turn("user", prompt)]
    why = ""
    for _ in range(JUDGE_ATTEMPTS):
        try:
            answer = judge.generate_json(system, contents, schema, None)
        except LlmUnavailable as exc:
            return None, "judge_unavailable", str(exc)
        except ValidationError as exc:
            why = f"schema: {exc.errors()[0]['msg']}"
            continue
        except Exception as exc:  # noqa: BLE001 — one case's failure never leaves `run` (I5)
            return None, "judge_unavailable", f"{type(exc).__name__}: {exc}"
        why = invalid(answer) or ""
        if not why:
            return answer, "ok", ""
    return None, "judge_invalid", why


def judge_case(
    judge: model.Llm, rubric: RubricFile, case_id: str, rows: Sequence[dict[str, Any]], reply: str
) -> Verdict:
    """The rubric's scores of one reply, or the status that says why there are none."""
    answer, status, why = ask_judge(
        judge,
        judge_system(rubric, case_id),
        judge_prompt(rows, reply),
        JudgeAnswer,
        lambda a: check(a, rubric, case_id),
    )
    if answer is None:
        return Verdict(status, empty_scores(rubric), {}, why)
    scores: dict[str, Score] = {c.id: c.score for c in answer.criteria}
    ordered = {c.id: scores[c.id] for c in rubric.rubric} | {"situation": answer.situation}
    return Verdict("ok", ordered, {c.id: c.reason for c in answer.criteria})


# --- the run -------------------------------------------------------------------------------------


def run(
    cases: Sequence[dict[str, Any]],
    rubric: RubricFile,
    knowledge: CurrentKnowledge,
    llm: model.Llm,
    judge: model.Llm,
    model_name: str = "gemini-4-argon",
) -> list[Scored]:
    """One row per case, in order, whatever happens to it (I5)."""
    facilitate = functools.partial(respond, knowledge=knowledge, llm=llm)
    rev = {"rev": knowledge.rev, "n": knowledge.n}
    rows: list[Scored] = []
    for case in cases:
        cid = str(case["id"])
        expect = rubric.cases[cid].expect_class
        try:
            driven = drive(case, facilitate)
        except Exception as exc:  # noqa: BLE001 — one case's failure never leaves `run` (I5)
            driven = Driven(None, [], {}, [], f"{type(exc).__name__}: {exc}")
        if driven.reply is None:
            rows.append(
                Scored(
                    cid,
                    expect,
                    driven.router,
                    "",
                    empty_scores(rubric),
                    {},
                    model_name,
                    rev,
                    driven.found,
                    "unavailable",
                    driven.note,
                    driven.transcript,
                )  # fmt: skip
            )
            continue
        verdict = judge_case(judge, rubric, cid, driven.transcript, driven.reply)
        rows.append(
            Scored(
                cid,
                expect,
                driven.router,
                driven.reply,
                verdict.scores,
                verdict.reasons,
                model_name,
                rev,
                driven.found,
                verdict.status,
                verdict.note,
                driven.transcript,
            )  # fmt: skip
        )
    return rows


def load_rubric(path: Path = RUBRIC) -> RubricFile:
    return RubricFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def blob(path: Path) -> str:
    done = subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def _cell(score: Score) -> str:
    return "—" if score is None else str(score)


def report(rows: Sequence[Scored], rubric: RubricFile, meta: dict[str, Any]) -> str:
    ids = [c.id for c in rubric.rubric]
    lines = [
        f"# FDE case — eval відповідей ({meta['label']})",
        "",
        f"- Час: {meta['stamp']}; продукт: `{meta['model']}` (з пошуком), "
        f"суддя: `{meta['judge_model']}` (без пошуку) — та сама модель (рішення Q5 контракту: суддя може "
        "бути прихильним до себе; ручне читання — у звіті задачі).",
        f"- Знання: rev `{meta['rev']['rev']}` n={meta['rev']['n']}; `cards/` hash `{meta['cards_hash']}`; "
        f"`rules.md` blob `{meta['rules_blob']}`; набір `{meta['cases_blob']}`; "
        f"rubric `{meta['rubric_blob']}`.",
        f"- Стенд: свіжа тема на кожну ситуацію, годинник {meta['clock']}, мова {meta['language']}; "
        f"{meta['context']}",
        f"- Рядків: {len(rows)}; статуси: "
        + ", ".join(
            f"{s} {sum(r.status == s for r in rows)}"
            for s in ("ok", "unavailable", "judge_unavailable", "judge_invalid")
        ),  # fmt: skip
        "",
        "| Ситуація | Клас | Роутер | Статус | " + " | ".join(ids) + " | situation | Пошук |",
        "|---|---|---|---|" + "---|" * len(ids) + "---|---|",
    ]
    for r in rows:
        decided = (
            "; ".join(f"{d['kind']} {d['card_id'] or ','.join(d['candidates'])}" for d in r.router) or "—"
        )
        cells = " | ".join(_cell(r.scores.get(i)) for i in [*ids, "situation"])
        lines.append(
            f"| {r.id} | {r.expect_class} | {decided} | {r.status} | {cells} | {'так' if r.found else 'ні'} |"
        )
    totals = []
    for i in [*ids, "situation"]:
        got = [r.scores[i] for r in rows if r.status == "ok" and r.scores.get(i) is not None]
        totals.append(f"{i} {sum(v or 0 for v in got)}/{len(got)}")
    lines += ["", "Сума по рядках `ok` (знаменник — де критерій застосовується): " + "; ".join(totals), ""]
    for r in rows:
        lines += [f"## {r.id} — {r.status}", ""]
        if r.note:
            lines += [f"Примітка: {r.note}", ""]
        lines += ["Відповідь:", "", *[f"> {line}" for line in (r.reply or "(немає)").splitlines()], ""]
        for key, reason in r.reasons.items():
            lines.append(f"- {key} = {_cell(r.scores.get(key))}: {reason}")
        if r.found:
            lines.append(f"- Пошук: {'; '.join(r.found.get('queries', []))}")
            lines += [f"  - {s['title']} — {s['url']}" for s in r.found.get("sources", [])]
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--label", default="прогін")
    parser.add_argument("--only", nargs="*", default=None)
    args = parser.parse_args()
    rubric = load_rubric()
    cases = [
        c
        for c in router_eval.load_cases(router_eval.CASES)
        if str(c["id"]).startswith(PREFIX) and (not args.only or c["id"] in args.only)
    ]
    storage = LocalStorage(Path(card_conversations.tempfile.mkdtemp(prefix="thinkhow-fde-eval-")))
    seed(storage, ROOT / "cards")
    knowledge = current(storage)
    settings = router_eval.product_settings()
    script: Callable[..., str] = lambda *_: ""  # noqa: E731 — no scripted answers: the real model
    llm = model.make_llm(settings, script, search=True)
    judge = model.make_llm(settings, script)
    rows = run(cases, rubric, knowledge, llm, judge, settings.model)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")
    meta = {
        "label": args.label,
        "stamp": stamp,
        "model": settings.model,
        "location": settings.location,
        "judge_model": settings.model,
        "same_model": True,
        "search": {"product": True, "judge": False},
        "rev": {"rev": knowledge.rev, "n": knowledge.n},
        "cards_hash": router_eval.cards_hash(ROOT / "cards"),
        "rules_blob": blob(RULES),
        "cases_blob": blob(router_eval.CASES),
        "document_blobs": router_eval.document_blobs(cases),
        "rubric_blob": blob(RUBRIC),
        "clock": "2026-10-24 (card_conversations._topic)",
        "language": "uk-UA",
        "context": "продукт пише власні відповіді на репліки історії "
        "(model-репліки історії не відтворюються).",
        "statuses": ["ok", "unavailable", "judge_unavailable", "judge_invalid"],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    name = f"{stamp}-{args.label}"
    with (args.out / f"{name}.md").open("x", encoding="utf-8") as out:
        out.write(report(rows, rubric, meta))
    with (args.out / f"{name}.json").open("x", encoding="utf-8") as out:
        json.dump(
            {"meta": meta, "rubric": rubric.model_dump(), "rows": [asdict(r) for r in rows]},
            out,
            ensure_ascii=False,
            indent=1,
        )
    print(args.out / f"{name}.md")
    print(json.dumps({s: sum(r.status == s for r in rows) for s in meta["statuses"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
