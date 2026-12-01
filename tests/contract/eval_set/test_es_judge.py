"""The judge `EvalServiceJudge` on a fake HTTP session and the judge's context (slice eval-set, Hardest
seams 5 and 5b, invariant I5; slice tester, from the contract, not the code)."""

import json
from pathlib import Path
from typing import Any

from es_fakes import Clock, Stand, case, er, go, rows

AUTORATER = "projects/pocket-lawyer-431614/locations/global/publishers/google/models/gemini-4-argon"


class _Response:
    def __init__(self, status: int, body: Any) -> None:
        self.status_code = status
        self.text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        self.ok = 200 <= status < 300
        self._body = body

    def json(self) -> Any:
        return json.loads(self.text)

    def raise_for_status(self) -> None:
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


class _Session:
    """A requests-like session (`post(url, json=…)`) answering from a list, the last answer repeating."""

    def __init__(self, *answers: tuple[int, Any]) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, Any]] = []

    def post(self, url: str, json: Any = None, **kwargs: Any) -> _Response:
        self.calls.append((url, json))
        status, body = self.answers[min(len(self.calls) - 1, len(self.answers) - 1)]
        return _Response(status, body)


def _result(score: Any = None, explanation: str = "пояснення") -> dict[str, Any]:
    inner: dict[str, Any] = {"explanation": explanation}
    if score is not None:
        inner["score"] = score
    return {"pointwiseMetricResult": inner}


def test_the_request_carries_template_instance_autorater_and_the_global_endpoint() -> None:
    session = _Session((200, _result(1)))
    verdict = er.EvalServiceJudge(session).score("CRITERION-TEXT-42", "the conversation", "the reply")
    assert verdict.score == 1 and verdict.status == "ok"
    url, body = session.calls[0]
    assert "locations/global" in url and "evaluateInstances" in url
    pmi = body["pointwise_metric_input"]
    assert "CRITERION-TEXT-42" in pmi["metric_spec"]["metric_prompt_template"]
    assert "{prompt}" in pmi["metric_spec"]["metric_prompt_template"]
    assert "{response}" in pmi["metric_spec"]["metric_prompt_template"]
    assert json.loads(pmi["instance"]["json_instance"]) == {
        "prompt": "the conversation",
        "response": "the reply",
    }
    assert body["autorater_config"]["autorater_model"] == AUTORATER


def test_score_zero_point_zero_is_zero() -> None:
    session = _Session((200, _result(0.0)))
    verdict = er.EvalServiceJudge(session).score("c", "ctx", "r")
    assert verdict.score == 0 and verdict.status == "ok"
    assert len(session.calls) == 1


def test_score_outside_zero_one_is_asked_once_more_then_judge_invalid() -> None:
    session = _Session((200, _result(3)))
    verdict = er.EvalServiceJudge(session).score("c", "ctx", "r")
    assert verdict.status == "judge_invalid" and verdict.score is None
    assert len(session.calls) == 2


def test_result_without_score_is_judge_invalid() -> None:
    verdict = er.EvalServiceJudge(_Session((200, _result(None)))).score("c", "ctx", "r")
    assert verdict.status == "judge_invalid" and verdict.score is None


def test_http_500_is_asked_once_more_then_judge_unavailable() -> None:
    session = _Session((500, "boom"))
    verdict = er.EvalServiceJudge(session).score("c", "ctx", "r")
    assert verdict.status == "judge_unavailable" and verdict.score is None
    assert len(session.calls) == 2


def test_http_400_is_judge_unavailable_with_the_code_and_the_first_200_chars() -> None:
    text = "x" * 150 + "TOO-LARGE" + "y" * 200
    verdict = er.EvalServiceJudge(_Session((400, text))).score("c", "ctx", "r")
    assert verdict.status == "judge_unavailable" and verdict.score is None
    assert "400" in verdict.explanation
    assert text[:200] in verdict.explanation


def test_judge_unavailable_reason_reaches_the_row_reasons(tmp_path: Path) -> None:
    stand = Stand({"x": [{"scores": {"c1": "JU"}}]})
    result = go([case("x"), case("y")], stand, tmp_path, Clock())
    r = rows(result)["x"]
    assert r["status"] == "judge_unavailable"
    assert "HTTP 503: down" in json.dumps(r["reasons"], ensure_ascii=False)


def test_the_judge_context_is_the_stand_transcript_with_the_earlier_replies(tmp_path: Path) -> None:
    transcript = [
        {"no": "1", "role": "user", "text": "U-one"},
        {"no": "2", "role": "model", "text": "A1"},
        {"no": "3", "role": "user", "text": "U-two"},
        {"no": "4", "role": "model", "text": "A2"},
        {"no": "5", "role": "user", "text": "U-three"},
    ]
    stand = Stand({"x": [{"transcript": transcript}]})
    go([case("x", ("c1", "c2"), turns=("file one", "file two", "file three"))], stand, tmp_path, Clock())
    contexts = [ctx for cid, ctx in stand.contexts if cid == "x"]
    assert len(contexts) == 3
    for ctx in contexts:
        assert ctx.index("A1") < ctx.index("A2") < ctx.index("U-three")


def test_I5_every_judge_context_holds_every_earlier_reply_in_order(tmp_path: Path) -> None:
    long = [{"no": "1", "role": "user", "text": "📎 plan.pdf\nthe plan text"}]
    for i in range(1, 6):
        long += [
            {"no": str(2 * i), "role": "model", "text": f"ANSWER-{i}-of-five"},
            {"no": str(2 * i + 1), "role": "user", "text": f"turn {i + 1}"},
        ]
    plans: dict[str, list[dict[str, Any]]] = {
        "one": [{"transcript": [{"no": "1", "role": "user", "text": "only turn"}]}],
        "long": [{"transcript": long}],
        "twice": [
            {"transcript": [*long[:3]], "scores": {"c1": 0}},
            {
                "transcript": [
                    {"no": "1", "role": "user", "text": "t"},
                    {"no": "2", "role": "model", "text": "RETRY-A"},
                ]
            },
        ],
    }
    out, clock = tmp_path / "out", Clock()
    cases = [case("one"), case("long", ("c1", "c2")), case("twice")]
    go(cases, Stand({}), out, clock)
    stand = Stand(plans)
    go(cases, stand, out, clock)
    by_case: dict[str, list[str]] = {}
    for cid, ctx in stand.contexts:
        by_case.setdefault(cid, []).append(ctx)
    assert all("only turn" in ctx for ctx in by_case["one"])
    for ctx in by_case["long"]:
        positions = [ctx.index(f"ANSWER-{i}-of-five") for i in range(1, 6)]
        assert positions == sorted(positions)
    twice = by_case["twice"]
    assert any("ANSWER-1-of-five" in ctx for ctx in twice)
    assert any("RETRY-A" in ctx for ctx in twice)
