"""`eval_case_from_topic.py`: an owner's topic becomes a draft case (slice eval-set, Hardest seam 8; slice
tester, from the contract, not the code). The topic is written with the product's own `conversation.md`
renderer and `documents.json` model, and read through the injected `read`."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import pytest
import yaml
from es_fakes import ecft

from thinkhow.workspace import conversation as conv
from thinkhow.workspace.documents import DocumentEntry, DocumentsFile

OWNER = "104839836105981044615"
AT = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
TURNS: list[tuple[int, Literal["user", "model"], str]] = [
    (1, "user", "📎 plan.pdf"),
    (2, "model", "OLD-REPLY-TWO"),
    (3, "user", "Second person turn"),
    (4, "model", "OLD-REPLY-FOUR"),
    (5, "user", "Як це можна взнати?"),
    (6, "model", "OLD-REPLY-SIX"),
    (7, "user", "Beyond the cut"),
]


class _Reader:
    def __init__(self, uid: str, topic: str) -> None:
        doc = conv.Conversation(
            title="Topic",
            sessions=[
                conv.SessionDoc(no=1, turns=[conv.Turn(no=n, role=r, at=AT, text=t) for n, r, t in TURNS])
            ],
        )
        docs = DocumentsFile(entries=[DocumentEntry(turn=1, name="plan.pdf", text="THE PLAN TEXT")])
        self.files = {
            f"{uid}/{topic}/conversation.md": conv.render(doc).encode("utf-8"),
            f"{uid}/{topic}/documents.json": docs.model_dump_json().encode("utf-8"),
        }
        self.calls: list[str] = []

    def __call__(self, path: str) -> bytes | None:
        self.calls.append(path)
        key = path.removeprefix("users/")
        return self.files.get(key)


def _build(tmp_path: Path, read: _Reader, uid: str = OWNER, case_id: str = "owner-new") -> Path:
    path: Path = ecft.build(
        read,
        uid,
        "t-abc",
        5,
        case_id,
        owner_uid=OWNER,
        cases=tmp_path / "cases",
        documents=tmp_path / "documents",
    )
    return path


def test_the_owner_topic_becomes_a_draft_with_the_person_turns_up_to_n(tmp_path: Path) -> None:
    (tmp_path / "cases").mkdir()
    path = _build(tmp_path, _Reader(OWNER, "t-abc"))
    assert path == tmp_path / "cases" / "owner-new.yaml"
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert data["id"] == "owner-new" and data["draft"] is True
    assert data["source"]
    assert not data.get("criteria") and not data.get("situation")
    assert [t["text"] for t in data["turns"]] == ["📎 plan.pdf", "Second person turn", "Як це можна взнати?"]
    assert data["turns"][0]["document"] and not data["turns"][1].get("document")
    copied = [p for p in (tmp_path / "documents" / "owner-new").rglob("*") if p.is_file()]
    assert len(copied) == 1 and copied[0].read_text(encoding="utf-8") == "THE PLAN TEXT"
    assert "OLD-REPLY-TWO" in text and "OLD-REPLY-FOUR" in text
    assert "OLD-REPLY-TWO" not in yaml.safe_dump(data, allow_unicode=True)


def test_an_existing_case_file_is_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / "cases").mkdir()
    existing = tmp_path / "cases" / "owner-new.yaml"
    existing.write_text("id: owner-new\nkept: yes\n", encoding="utf-8")
    with pytest.raises(ecft.Refused):  # the script's docstring: «refuse another uid or an existing file»
        _build(tmp_path, _Reader(OWNER, "t-abc"))
    assert existing.read_text(encoding="utf-8") == "id: owner-new\nkept: yes\n"


def test_another_uid_is_refused_before_anything_is_read_or_written(tmp_path: Path) -> None:
    (tmp_path / "cases").mkdir()
    stranger = "999999999999999999999"
    read = _Reader(stranger, "t-abc")
    with pytest.raises(ecft.Refused):
        _build(tmp_path, read, uid=stranger)
    assert read.calls == []
    assert list((tmp_path / "cases").iterdir()) == []
    assert not (tmp_path / "documents").exists() or not any((tmp_path / "documents").rglob("*"))
