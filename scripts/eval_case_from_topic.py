"""A failure in the owner's conversation becomes an eval case (task 316, slice eval-set, Goal 4).

Run: `PYTHONPATH=src uv run python scripts/eval_case_from_topic.py --topic <uid>/<topic_id> --turn <N> --id
<id> [--local <dir>] [--owner-uid <uid>]`. Reads `conversation.md` and `documents.json` of the topic from the
`users` bucket (or from `<dir>/users/…` with `--local`) and writes `tests/fixtures/evals/cases/<id>.yaml`:
`draft: true`, the person's turns up to `N` (the turn number of conversation.md, shared by the person and
the system), each document a file under `tests/fixtures/evals/documents/<id>/`, empty `criteria` and
`situation`, and the system's old replies as comments — to show where it failed. The agent then writes
`expect`, `criteria`, `situation` and drops `draft`.
Only the owner's topics: another uid is refused before anything is read (no stranger's text goes into the
repository without their word). An existing case file is never overwritten.
"""

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests" / "fixtures" / "evals" / "cases"
DOCUMENTS = ROOT / "tests" / "fixtures" / "evals" / "documents"
OWNER_UID = (
    "104839836105981044615"  # the uid of the owner's topics (t-b221c6e5024a, t-d824f508a729, t-84d1517cb1c1)
)
CLIP = "📎 "


class Refused(Exception):
    pass


def build(
    read: Any,
    uid: str,
    topic_id: str,
    turn: int,
    case_id: str,
    owner_uid: str = OWNER_UID,
    cases: Path = CASES,
    documents: Path = DOCUMENTS,
) -> Path:
    """Flow: refuse another uid or an existing file → conversation.md and documents.json → the case file.
    `read(path) -> bytes | None` reads `users/<path>`."""
    if uid != owner_uid:
        raise Refused(f"uid {uid} is not the owner's ({owner_uid}): a stranger's conversation is not copied")
    target = cases / f"{case_id}.yaml"
    if target.exists():
        raise Refused(f"{target} exists: not overwritten")
    from thinkhow.workspace import conversation as conv_file
    from thinkhow.workspace.documents import DocumentsFile

    raw = read(f"{uid}/{topic_id}/conversation.md")
    if raw is None:
        raise Refused(f"no conversation.md for {uid}/{topic_id}")
    conv = conv_file.parse(raw.decode("utf-8"))
    docs_raw = read(f"{uid}/{topic_id}/documents.json")
    entries = [] if docs_raw is None else DocumentsFile.model_validate_json(docs_raw).entries
    turns = [t for s in conv.sessions for t in s.turns if t.no <= turn]
    person: list[dict[str, Any]] = []
    old: list[str] = []
    for t in turns:
        if t.role == "model":
            old.append(f"#{t.no} ThinkHow (тоді): {t.text}")
            continue
        entry = _document(entries, t.no, t.text)
        if entry is None:
            person.append({"text": t.text})
            continue
        folder = documents / case_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{t.no}-{_safe(entry.name)}.txt"
        path.write_text(entry.text, encoding="utf-8")
        person.append(
            {"text": t.text, "document": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)}
        )
    body = {
        "id": case_id,
        "source": f"тема власника {topic_id}, репліки до #{turn} (eval_case_from_topic.py)",
        "draft": True,
        "turns": person,
        "expect": {"card": None},
        "criteria": [],
        "situation": "",
    }
    comment = "".join(f"# {line}\n" for text in old for line in text.splitlines())
    cases.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as out:
        out.write("# Старі відповіді системи (де провал):\n" + comment)
        out.write(yaml.safe_dump(body, allow_unicode=True, sort_keys=False, width=110))
    return target


def _document(entries: list[Any], no: int, text: str) -> Any:
    if not text.startswith(CLIP):
        return None
    name = text[len(CLIP) :]
    found = [e for e in entries if e.turn == no and e.name == name]
    return found[-1] if found else None


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in name)[:60]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", required=True, help="<uid>/<topic_id>")
    parser.add_argument("--turn", type=int, required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--local", type=Path, default=None)
    parser.add_argument("--owner-uid", default=OWNER_UID)
    args = parser.parse_args()
    uid, _, topic_id = args.topic.partition("/")
    try:
        if uid != args.owner_uid:
            raise Refused(
                f"uid {uid} is not the owner's ({args.owner_uid}): a stranger's conversation is not copied"
            )
        read = _reader(args.local)
        path = build(read, uid, topic_id, args.turn, args.id, args.owner_uid)
    except Refused as exc:
        print(f"eval_case_from_topic: {exc}", file=sys.stderr)
        return 1
    print(path)
    return 0


def _reader(local: Path | None) -> Any:
    if local is not None:

        def read_local(path: str) -> bytes | None:
            file = local / "users" / path
            return file.read_bytes() if file.exists() else None

        return read_local
    from google.cloud import storage

    bucket = storage.Client(project="pocket-lawyer-431614").bucket("pocket-lawyer-431614-thinkhow-users")

    def read_bucket(path: str) -> bytes | None:
        blob = bucket.blob(path)
        return blob.download_as_bytes() if blob.exists() else None

    return read_bucket


if __name__ == "__main__":
    sys.exit(main())
