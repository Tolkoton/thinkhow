"""`--due`: whether a run is needed after the base's commit (slice eval-set, Hardest seam 7; slice tester,
from the contract, not the code). A temporary git repository; the base is a report written by
`eval_run.run` with `GitRepo` on that repository."""

import subprocess
from pathlib import Path

from es_fakes import Clock, Stand, case, er, go


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "cards").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "cards" / "x.yaml").write_text("id: x\n", encoding="utf-8")
    (root / "tests" / "test_a.py").write_text("x = 1\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "start")
    return root


def _base(root: Path, out: Path) -> None:
    result = go([case("x")], Stand({}), out, Clock(), repo=er.GitRepo(root))
    assert result.exit == 0


def test_a_watched_file_changed_after_the_base_commit_means_due(tmp_path: Path) -> None:
    root, out = _repo(tmp_path), tmp_path / "out"
    _base(root, out)
    (root / "cards" / "x.yaml").write_text("id: x\nchanged: true\n", encoding="utf-8")
    code, files = er.due(er.GitRepo(root), out)
    assert code == 1
    assert any(f.endswith("cards/x.yaml") for f in files)


def test_a_change_under_tests_only_means_not_due(tmp_path: Path) -> None:
    root, out = _repo(tmp_path), tmp_path / "out"
    _base(root, out)
    (root / "tests" / "test_a.py").write_text("x = 2\n", encoding="utf-8")
    _git(root, "commit", "-q", "-am", "tests only")
    code, _ = er.due(er.GitRepo(root), out)
    assert code == 0


def test_a_new_untracked_watched_file_means_due(tmp_path: Path) -> None:
    root, out = _repo(tmp_path), tmp_path / "out"
    _base(root, out)
    (root / "cards" / "y.yaml").write_text("id: y\n", encoding="utf-8")
    code, files = er.due(er.GitRepo(root), out)
    assert code == 1
    assert any(f.endswith("cards/y.yaml") for f in files)


def test_a_dirty_base_with_no_change_since_its_commit_means_due(tmp_path: Path) -> None:
    root, out = _repo(tmp_path), tmp_path / "out"
    (root / "cards" / "x.yaml").write_text("id: x\nwip: true\n", encoding="utf-8")
    _base(root, out)
    _git(root, "checkout", "--", "cards/x.yaml")
    code, _ = er.due(er.GitRepo(root), out)
    assert code == 1


def test_no_run_yet_means_exit_2(tmp_path: Path) -> None:
    root, out = _repo(tmp_path), tmp_path / "out"
    out.mkdir()
    code, _ = er.due(er.GitRepo(root), out)
    assert code == 2
