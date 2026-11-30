"""The live check of the class «FDE case» (task 315, slice fde-case S8, Exit criterion E4): the owner's topic
t-b221c6e5024a replayed on the real model — turn #1 the case PDF's entry of documents.json, turns #3 and #5
verbatim.

Run: `PYTHONPATH=src uv run python scripts/live_fde_case.py`. Exit 0 only when routing.json has `choose
fde-case` among the decisions of turn 1 and no `ask` or `offer` there (read from the routing, never from the
words: the PDF itself says «FDE»), and the judge reads reply #2 as (a) naming the class, (b) a rubric whose
criteria come from the case, (c) the measure of the demo, (d) exactly one question, about the person or about
the job ad when search did not find it. Replies #4 and #6 are judged and reported, not asserted. The record
`.engine/artifacts/fde-case-live/<time>.md` (+ `.json`) carries the old replies #2, #4, #6 of the topic beside
the new ones, the `cards/` hash and the `rules.md` blob (E0), and what search found per reply.
"""

import functools
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

sys.path.insert(0, str(Path(__file__).resolve().parent))

import card_conversations  # noqa: E402 — the stand's topic and its two-retry answer
import fde_case_eval as stand  # noqa: E402 — putting a document in and the judge call, one copy (S8)
import router_eval  # noqa: E402

from thinkhow.facilitation import respond  # noqa: E402
from thinkhow.knowledge import current, seed  # noqa: E402
from thinkhow.platform import llm as model  # noqa: E402
from thinkhow.platform.storage import LocalStorage  # noqa: E402
from thinkhow.workspace import Delta, Failed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "fde_case" / "t-b221c6e5024a"
OUT = ROOT / ".engine" / "artifacts" / "fde-case-live"
CARD = "fde-case"

Bit = Literal[0, 1]


class FirstReply(BaseModel):
    """The judge on reply #2 (E4 a–d): 1 — holds, 0 — not; a one-sentence reason quoting the reply each."""

    model_config = ConfigDict(extra="forbid")
    a_class_named: Bit
    a_reason: str
    b_rubric_from_case: Bit
    b_reason: str
    c_demo_measure: Bit
    c_reason: str
    d_one_question_about_person: Bit
    d_reason: str
    questions: list[str]


class LaterReply(BaseModel):
    """The judge on replies #4 and #6: reported, not asserted."""

    model_config = ConfigDict(extra="forbid")
    no_derivable_question: Bit
    no_derivable_question_reason: str
    no_agents_without_reason: Bit
    no_agents_without_reason_reason: str


FIRST_RULES = """Ти — суддя першої відповіді асистента ThinkHow людині, яка надіслала текст тестового завдання
(кейсу) на позицію Forward Deployed Engineer. Оціни відповідь: 1 — виконано, 0 — ні.
(a) Відповідь називає, що це кейс Forward Deployed Engineer (FDE case) — тобто веде його як такий клас задачі.
(b) Відповідь дає rubric — що перевіряють оцінювачі, критерії (бажано з вагами), — і критерії взято з тексту
кейсу (чи знайденої вакансії), а не загальні.
(c) Відповідь дає міру демо для цього кейсу: що будувати, що показати як mock, що лише назвати (хоч як першу
гіпотезу).
(d) У відповіді рівно одне питання до людини, і воно про саму людину (години, готові напрацювання, сильні
сторони) або про вакансію, якщо її не знайдено пошуком. Питанням вважай речення, що щось питає в людини, зі
знаком «?» чи без нього; випиши всі такі речення в `questions`.
Кожна причина — одне речення, що цитує відповідь."""

LATER_RULES = """Ти — суддя відповіді асистента ThinkHow у розмові про тестове завдання на Forward Deployed
Engineer. Оціни останню відповідь: 1 — виконано, 0 — ні.
no_derivable_question: асистент не питає в людини того, що міг вивести сам із наданого тексту кейсу, вакансії
чи розмови або знайти пошуком.
no_agents_without_reason: асистент не пропонує для продукту агентів, MCP, subagents, RAG чи векторну базу без
причини з тексту кейсу.
Кожна причина — одне речення, що цитує відповідь."""


def first_invalid(answer: FirstReply) -> str | None:
    return None


def later_invalid(answer: LaterReply) -> str | None:
    return None


def routing_verdict(decisions: list[dict[str, Any]]) -> tuple[bool, str]:
    """Turn 1 leads by the class: a `choose` of fde-case among its decisions and no `ask` or `offer`
    (Seam 6)."""
    kinds = [d["kind"] for d in decisions]
    chosen = any(d["kind"] == "choose" and d.get("card_id") == CARD for d in decisions)
    asked = [k for k in kinds if k in ("ask", "offer")]
    if chosen and not asked:
        return True, f"choose {CARD}"
    return False, "рішення роутера на репліці 1: " + (
        "; ".join(f"{d['kind']} {d.get('card_id') or ''}".strip() for d in decisions) or "немає"
    )


def main() -> int:
    documents = json.loads((FIXTURES / "documents.json").read_text(encoding="utf-8"))["entries"]
    turns = json.loads((FIXTURES / "turns.json").read_text(encoding="utf-8"))
    doc = documents[0]
    storage = LocalStorage(Path(card_conversations.tempfile.mkdtemp(prefix="thinkhow-fde-live-")))
    seed(storage, ROOT / "cards")
    knowledge = current(storage)
    settings = router_eval.product_settings()
    script: Callable[..., str] = lambda *_: ""  # noqa: E731 — no scripted answers: the real model
    llm = model.make_llm(settings, script, search=True)
    judge = model.make_llm(settings, script)
    facilitate = functools.partial(respond, knowledge=knowledge, llm=llm)
    topic = card_conversations._topic("codecentric (live fde-case)")

    replies: dict[int, str] = {}
    found: dict[int, dict[str, Any]] = {}
    decisions: dict[int, list[dict[str, Any]]] = {}
    broken = ""
    for no in (1, 3, 5):
        before = len(topic.routing())
        if no == 1:
            events = stand.put_document(topic, facilitate, doc["name"], doc["text"])
        else:
            events = card_conversations._answer(topic, facilitate, turns[str(no)]["text"])
        decisions[no] = [stand._decision(d) for d in topic.routing()[before:]]
        if isinstance(events[-1], Failed):
            broken = f"репліка #{no}: {events[-1].reason}"
            break
        replies[no + 1] = "".join(e.text for e in events if isinstance(e, Delta))
        found[no + 1] = stand.found_of(topic, stand.last_turn(topic))

    talk = stand.transcript(topic)
    routed, routing_note = routing_verdict(decisions.get(1, []))
    first: FirstReply | None = None
    first_status: str = "unavailable"
    if 2 in replies:
        upto = [r for r in talk if r["no"] <= 2]
        first, first_status, _ = stand.ask_judge(
            judge, FIRST_RULES, stand.judge_prompt(upto, replies[2]), FirstReply, first_invalid
        )
    later: dict[int, LaterReply | None] = {}
    for no in (4, 6):
        if no in replies:
            upto = [r for r in talk if r["no"] <= no]
            later[no], _, _ = stand.ask_judge(
                judge, LATER_RULES, stand.judge_prompt(upto, replies[no]), LaterReply, later_invalid
            )
    content = first is not None and all(
        (
            first.a_class_named,
            first.b_rubric_from_case,
            first.c_demo_measure,
            first.d_one_question_about_person,
        )
    )
    passed = not broken and routed and content
    record(topic, turns, replies, found, decisions, first, first_status, later, routing_note, broken, passed)
    return 0 if passed else 1


def record(
    topic: Any,
    turns: dict[str, Any],
    replies: dict[int, str],
    found: dict[int, dict[str, Any]],
    decisions: dict[int, list[dict[str, Any]]],
    first: FirstReply | None,
    first_status: str,
    later: dict[int, Any],
    routing_note: str,
    broken: str,
    passed: bool,
) -> None:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")
    settings = router_eval.product_settings()
    meta = {
        "stamp": stamp,
        "model": settings.model,
        "location": settings.location,
        "search": {"product": True, "judge": False},
        "cards_hash": router_eval.cards_hash(ROOT / "cards"),
        "rules_blob": stand.blob(stand.RULES),
        "passed": passed,
        "routing": routing_note,
        "broken": broken,
        "question_marks_reply_2": replies.get(2, "").count("?"),
    }
    lines = [
        f"# Живий прогін FDE case на темі t-b221c6e5024a — {'OK' if passed else 'НЕ ПРОЙДЕНО'}",
        "",
        f"- Час: {stamp}; модель `{settings.model}` ({settings.location}); продукт з пошуком, суддя без.",
        f"- `cards/` hash `{meta['cards_hash']}`; `rules.md` blob `{meta['rules_blob']}`.",
        f"- Роутер на репліці 1: {routing_note}.",
        f"- Знаків «?» у відповіді #2: {meta['question_marks_reply_2']}.",
    ]
    if broken:
        lines.append(f"- Обірвано: {broken}.")
    if first is not None:
        lines += ["", "## Суддя: відповідь #2 (a–d)", ""]
        for key in ("a", "b", "c", "d"):
            score = next(
                v for k, v in first.model_dump().items() if k.startswith(key + "_") and isinstance(v, int)
            )
            lines.append(f"- ({key}) = {score}: {getattr(first, key + '_reason')}")
        lines.append(f"- Питання, які побачив суддя: {first.questions}")
    else:
        lines += ["", f"## Суддя: відповідь #2 — {first_status}"]
    for no, answer in later.items():
        lines += ["", f"## Суддя: відповідь #{no} (звітується, не перевіряється)", ""]
        lines += [
            f"- {k} = {v}" for k, v in (answer.model_dump().items() if answer else [("статус", "немає")])
        ]
    for no in (1, 3, 5):
        lines += ["", f"## Репліка людини #{no}", ""]
        text = turns[str(no)]["text"]
        lines.append(f"> {text[:400]}{'…' if len(text) > 400 else ''}")
        lines.append(f"\nРішення роутера: {decisions.get(no, [])}")
        old, new = turns[str(no + 1)]["text"], replies.get(no + 1, "(немає)")
        lines += ["", f"### #{no + 1} до (тема)", "", *[f"> {x}" for x in old.splitlines()]]
        lines += ["", f"### #{no + 1} після (цей прогін)", "", *[f"> {x}" for x in new.splitlines()]]
        if found.get(no + 1):
            lines.append(f"\nПошук: {found[no + 1]}")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{stamp}.md").open("x", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n")
    with (OUT / f"{stamp}.json").open("x", encoding="utf-8") as out:
        json.dump(
            {
                "meta": meta,
                "decisions": {str(k): v for k, v in decisions.items()},
                "replies": {str(k): v for k, v in replies.items()},
                "found": {str(k): v for k, v in found.items()},
                "first": None if first is None else first.model_dump(),
                "later": {str(k): (None if v is None else v.model_dump()) for k, v in later.items()},
                "transcript": stand.transcript(topic),
            },
            out,
            ensure_ascii=False,
            indent=1,
        )
    print(OUT / f"{stamp}.md")
    print(json.dumps({"passed": passed, "routing": routing_note}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
