"""The run: the confirming retry, open drops, exit codes, one row per case (slice eval-set, Hardest seams 2
and 3, invariants I1, I2, I4; slice tester, from the contract, not the code). Every run is `eval_run.run`
with fake `drive`, `judge`, `count_tokens`, `now`, `repo`; the base is `choose_base(out)`, as `main`
takes it."""

from pathlib import Path
from typing import Any

from es_fakes import Clock, Stand, case, er, go, md, opened, report, rows

X2 = ("c1", "c2")


def _section(text: str, title: str) -> str:
    """The section of the markdown report under the heading that carries `title`, up to the next heading
    (a heading line starts with `#`; with no such heading — from the first mention of `title`)."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("#") and title in line]
    if not starts:
        starts = [i for i, line in enumerate(lines) if title in line]
    assert starts, f"no section {title!r} in the report"
    body: list[str] = []
    for line in lines[starts[0] :]:
        if body and line.startswith("#"):
            break
        body.append(line)
    return "\n".join(body)


# Seam 2: the confirming retry


def test_drop_confirmed_by_the_retry_gives_exit_1_and_a_line_in_worse(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    assert go(cases, Stand({}), tmp_path, clock).exit == 0
    stand = Stand({"x": [{"scores": {"c1": 0}}, {"scores": {"c1": 0}}]})
    result = go(cases, stand, tmp_path, clock)
    assert result.exit == 1
    assert "x" in _section(md(result), "Погіршилось")
    assert stand.calls == {"x": 2, "y": 1}
    r = rows(result)["x"]
    assert r["scores"]["c1"] == 0 and r["retried"] is True and r["first"]["c1"] == 0


def test_drop_the_retry_does_not_confirm_gives_exit_0_and_the_retry_value(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    stand = Stand({"x": [{"scores": {"c1": 0}}, {"scores": {"c1": 1}}]})
    result = go(cases, stand, tmp_path, clock)
    assert result.exit == 0
    assert "x" in _section(md(result), "не підтвердив")
    r = rows(result)["x"]
    assert r["scores"]["c1"] == 1 and r["first"]["c1"] == 0 and r["retried"] is True
    assert opened(result) == set()


def test_drop_the_retry_gives_none_is_confirmed(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    stand = Stand({"x": [{"scores": {"c1": 0}}, {"scores": {"c1": "JU"}}]})
    result = go(cases, stand, tmp_path, clock)
    assert result.exit == 1
    assert ("x", "c1") in opened(result)


def test_status_drop_retry_other_not_ok_status_is_confirmed(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    stand = Stand({"x": [{"status": "unavailable"}, {"scores": {"c1": "JU"}}]})
    result = go(cases, stand, tmp_path, clock)
    assert result.exit == 1
    assert ("x", "status") in opened(result)
    assert stand.calls["x"] == 2


def test_status_drop_retry_ok_is_not_confirmed(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    stand = Stand({"x": [{"status": "unavailable"}, {}]})
    result = go(cases, stand, tmp_path, clock)
    assert result.exit == 0
    assert rows(result)["x"]["status"] == "ok"
    assert opened(result) == set()


# Seam 3: open drops


def test_open_drop_holds_exit_1_without_retry_until_back_to_1(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    zero = {"x": [{"scores": {"c1": 0}}]}
    second = go(cases, Stand(zero), tmp_path, clock)
    assert second.exit == 1 and opened(second) == {("x", "c1")}
    for _ in range(2):
        stand = Stand(zero)
        again = go(cases, stand, tmp_path, clock)
        assert again.exit == 1
        assert opened(again) == {("x", "c1")}
        assert stand.calls["x"] == 1
    back = go(cases, Stand({}), tmp_path, clock)
    assert back.exit == 0 and opened(back) == set()


def test_open_status_drop_holds_until_the_status_is_ok_again(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    down = {"x": [{"status": "unavailable"}]}
    assert opened(go(cases, Stand(down), tmp_path, clock)) == {("x", "status")}
    stand = Stand(down)
    third = go(cases, stand, tmp_path, clock)
    assert third.exit == 1 and opened(third) == {("x", "status")} and stand.calls["x"] == 1
    back = go(cases, Stand({}), tmp_path, clock)
    assert back.exit == 0 and opened(back) == set()


def test_open_drop_whose_criterion_left_the_case_is_closed_in_its_own_section(tmp_path: Path) -> None:
    clock = Clock()
    go([case("x", X2), case("y")], Stand({}), tmp_path, clock)
    assert go([case("x", X2), case("y")], Stand({"x": [{"scores": {"c1": 0}}]}), tmp_path, clock).exit == 1
    third = go([case("x", ("c2",)), case("y")], Stand({}), tmp_path, clock)
    assert third.exit == 0
    assert opened(third) == set()
    closed = _section(md(third), "Закрито зникненням")
    assert "x" in closed and "c1" in closed


def test_one_then_judge_down_then_zero_is_a_drop_from_meta_known(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    b = go(cases, Stand({"x": [{"scores": {"c1": "JU"}}]}), tmp_path, clock)
    assert b.exit == 1
    c = go(cases, Stand({"x": [{"scores": {"c1": 0}}]}), tmp_path, clock)
    assert c.exit == 1
    assert ("x", "c1") in opened(c)


def test_one_then_none_at_ok_then_zero_is_a_drop_from_meta_known(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    go(cases, Stand({"x": [{"scores": {"c1": None}}]}), tmp_path, clock)
    c = go(cases, Stand({"x": [{"scores": {"c1": 0}}]}), tmp_path, clock)
    assert c.exit == 1
    assert ("x", "c1") in opened(c)


def test_open_drop_retried_for_another_drop_closes_when_the_retry_gives_1(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x", X2), case("y")]
    go(cases, Stand({}), tmp_path, clock)
    assert opened(go(cases, Stand({"x": [{"scores": {"c1": 0}}]}), tmp_path, clock)) == {("x", "c1")}
    stand = Stand({"x": [{"scores": {"c1": 0, "c2": 0}}, {"scores": {"c1": 1, "c2": 0}}]})
    third = go(cases, stand, tmp_path, clock)
    assert stand.calls["x"] == 2
    assert third.exit == 1
    assert opened(third) == {("x", "c2")}
    assert rows(third)["x"]["scores"]["c1"] == 1


# exit 2 and --only


def test_exit_2_with_no_case(tmp_path: Path) -> None:
    assert go([], Stand({}), tmp_path, Clock()).exit == 2


def test_exit_2_when_the_product_is_down_on_the_whole_set(tmp_path: Path) -> None:
    down = {"x": [{"status": "unavailable"}], "y": [{"status": "unavailable"}]}
    assert go([case("x"), case("y")], Stand(down), tmp_path, Clock()).exit == 2


def test_exit_2_when_the_judge_is_down_on_the_whole_set(tmp_path: Path) -> None:
    down = {
        "x": [{"scores": {"c1": "JU", "situation": "JU"}}],
        "y": [{"scores": {"c1": "JU", "situation": "JU"}}],
    }
    assert go([case("x"), case("y")], Stand(down), tmp_path, Clock()).exit == 2


def test_only_run_writes_a_report_gives_no_exit_1_and_is_no_base(tmp_path: Path) -> None:
    clock, cases = Clock(), [case("x"), case("y")]
    full = go(cases, Stand({}), tmp_path, clock)
    only = go([cases[0]], Stand({"x": [{"scores": {"c1": 0}}]}), tmp_path, clock, only=["x"])
    assert only.exit == 0
    assert Path(only.json_path).exists() and Path(only.md_path).exists()
    assert report(only)["meta"]["only"] == ["x"]
    base = er.choose_base(tmp_path)
    assert base is not None and Path(base.path) == Path(full.json_path)


# invariants


def test_I1_exit_1_exactly_when_a_drop_is_confirmed(tmp_path: Path) -> None:
    def chain(name: str, cases: list[Any], plans: list[dict[str, Any]], exits: list[int]) -> None:
        out, clock = tmp_path / name, Clock()
        out.mkdir()
        got = [go(cases, Stand(p), out, clock).exit for p in plans]
        assert got == exits, name

    xy = [case("x", X2), case("y")]
    chain("no-base", xy, [{"x": [{"scores": {"c1": 0}}]}], [0])
    chain("noise", xy, [{}, {"x": [{"scores": {"c1": 0}}, {}]}], [0, 0])
    chain("none-both", xy, [{"x": [{"scores": {"c1": None}}]}, {"x": [{"scores": {"c1": None}}]}], [0, 0])
    chain("zero-stays", xy, [{"x": [{"scores": {"c1": 0}}]}, {"x": [{"scores": {"c1": 0}}]}], [0, 0])
    chain("better", xy, [{"x": [{"scores": {"c1": 0}}]}, {}], [0, 0])
    chain("down-confirmed", xy, [{}, {"x": [{"status": "unavailable"}]}], [0, 1])
    chain(
        "judge-down-both", xy, [{"x": [{"scores": {"c2": "JU"}}]}, {"x": [{"scores": {"c2": "JU"}}]}], [0, 0]
    )
    chain("zero-then-none", xy, [{}, {"x": [{"scores": {"c1": 0}}, {"scores": {"c1": "JU"}}]}], [0, 1])
    chain(
        "ratchet",
        xy,
        [{}, {"x": [{"scores": {"c1": 0}}]}, {"x": [{"scores": {"c1": 0}}]}, {}, {}],
        [0, 1, 1, 0, 0],
    )
    chain(
        "status-then-zero",
        xy,
        [{}, {"x": [{"status": "unavailable"}]}, {"x": [{"scores": {"c1": 0}}]}],
        [0, 1, 1],
    )
    out, clock = tmp_path / "draft", Clock()
    out.mkdir()
    assert go(xy, Stand({}), out, clock).exit == 0
    assert go([case("x", X2, draft=True), case("y")], Stand({}), out, clock).exit == 0
    assert go(xy, Stand({}), out, clock).exit == 0
    out, clock = tmp_path / "gone", Clock()
    out.mkdir()
    go(xy, Stand({}), out, clock)
    assert go(xy, Stand({"x": [{"scores": {"c1": 0}}]}), out, clock).exit == 1
    assert go([case("y")], Stand({}), out, clock).exit == 0


def test_I2_every_case_file_has_exactly_one_row(tmp_path: Path) -> None:
    folder = tmp_path / "cases"
    folder.mkdir()
    for cid, draft in (("a", False), ("b", False), ("c", False), ("d", True)):
        (folder / f"{cid}.yaml").write_text(
            f"id: {cid}\nsource: test\ndraft: {str(draft).lower()}\nturns:\n  - text: hello\n"
            "criteria: [class]\nsituation: says hello\n",
            encoding="utf-8",
        )
    criteria = er.load_criteria(er.CRITERIA)
    cases = er.load_cases(folder, criteria, er.ROUTER_CASES)
    names = {text: cid for cid, text in criteria.items()}
    out, clock = tmp_path / "out", Clock()
    plans: list[dict[str, list[dict[str, Any]]]] = [
        {"b": [{"status": "unavailable"}], "c": [{"scores": {"class": "JU"}}]},
        {"a": [{"scores": {"class": 0}}, {"scores": {"class": 0}}], "c": [{"scores": {"class": "JI"}}]},
    ]
    for plan in plans:
        ids = [r["id"] for r in report(go(cases, Stand(plan, names), out, clock))["rows"]]
        assert sorted(ids) == ["a", "b", "c", "d"]


def test_I4_meta_open_is_the_confirmed_drops_and_meta_known_carries_none(tmp_path: Path) -> None:
    clock = Clock()
    xyz = [case("x", X2), case("y"), case("w")]
    first = go(xyz, Stand({}), tmp_path, clock)
    assert opened(first) == set()
    second = go(
        [*xyz, case("z")],
        Stand(
            {
                "x": [{"scores": {"c1": 0}}],
                "y": [{"status": "unavailable"}],
                "z": [{"scores": {"c1": 0}}],
            }
        ),
        tmp_path,
        clock,
    )
    assert second.exit == 1
    assert opened(second) == {("x", "c1"), ("y", "status")}
    known = report(second)["meta"]["known"]
    assert known["x"] == {"c1": 0, "c2": 1, "situation": 1}
    assert known["y"] == {"c1": 1, "situation": 1}
    assert known["z"] == {"c1": 0, "situation": 1}
    third = go([case("y"), case("w"), case("z")], Stand({"y": [{"status": "unavailable"}]}), tmp_path, clock)
    assert third.exit == 1
    assert opened(third) == {("y", "status")}
    assert report(third)["meta"]["known"]["y"] == {"c1": 1, "situation": 1}
