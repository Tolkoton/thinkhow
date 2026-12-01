"""Slice eval-set, Seam 8: a failure in the owner's conversation becomes a draft eval case (task 316)."""

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str) -> Any:
    """A script of `scripts/` as a module (typed Any: scripts are not a package mypy checks)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ect = _load("eval_case_from_topic")

from thinkhow.workspace import conversation as conv_file  # noqa: E402
from thinkhow.workspace.documents import DocumentEntry, DocumentsFile  # noqa: E402

OWNER = ect.OWNER_UID
T = datetime(2026, 11, 1, 10, 0, tzinfo=UTC)


def topic(tmp: Path, uid: str = OWNER) -> dict[str, bytes]:
    turns = [
        conv_file.Turn(1, "user", T, "Мені треба заробити."),
        conv_file.Turn(2, "model", T, "Час змінити метод.\nДругий рядок."),
        conv_file.Turn(3, "user", T, "📎 план.pdf"),
        conv_file.Turn(4, "model", T, "Бачу план."),
        conv_file.Turn(5, "user", T, "Як це можна взнати?"),
        conv_file.Turn(6, "model", T, "Знову змінити метод."),
        conv_file.Turn(7, "user", T, "Після провалу."),
    ]
    conv = conv_file.Conversation(title="Тема", sessions=[conv_file.SessionDoc(no=1, turns=turns)])
    docs = DocumentsFile(entries=[DocumentEntry(turn=3, name="план.pdf", text="Текст плану.")])
    return {
        f"{uid}/t-1/conversation.md": conv_file.render(conv).encode("utf-8"),
        f"{uid}/t-1/documents.json": docs.model_dump_json().encode("utf-8"),
    }


def build(tmp: Path, files: dict[str, bytes], uid: str = OWNER, turn: int = 5) -> Path:
    path: Path = ect.build(files.get, uid, "t-1", turn, "case-x", cases=tmp / "cases", documents=tmp / "docs")
    return path


def test_a_draft_case_with_the_persons_turns_and_the_document(tmp_path: Path) -> None:
    path = build(tmp_path, topic(tmp_path))
    text = path.read_text(encoding="utf-8")
    body = yaml.safe_load(text)
    assert body["draft"] is True and body["criteria"] == [] and body["situation"] == ""
    texts = [t["text"] for t in body["turns"]]
    assert texts == ["Мені треба заробити.", "📎 план.pdf", "Як це можна взнати?"]
    assert Path(body["turns"][1]["document"]).read_text(encoding="utf-8") == "Текст плану."
    assert "# #2 ThinkHow (тоді): Час змінити метод." in text and "# Другий рядок." in text
    assert "Знову змінити метод" not in text  # turn 6 is after N = 5


def test_an_existing_case_is_not_overwritten(tmp_path: Path) -> None:
    path = build(tmp_path, topic(tmp_path))
    before = path.read_bytes()
    with pytest.raises(ect.Refused):
        build(tmp_path, topic(tmp_path))
    assert path.read_bytes() == before


def test_another_uid_is_refused_before_anything_is_read(tmp_path: Path) -> None:
    reads: list[str] = []

    def read(path: str) -> bytes | None:
        reads.append(path)
        return topic(tmp_path, "stranger").get(path)

    with pytest.raises(ect.Refused):
        ect.build(read, "stranger", "t-1", 5, "case-y", cases=tmp_path / "cases", documents=tmp_path / "docs")
    assert reads == [] and not (tmp_path / "cases").exists()


def test_the_command_refuses_another_uid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    argv = ["x", "--topic", "stranger/t-1", "--turn", "3", "--id", "z", "--local", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", argv)
    assert ect.main() == 1
