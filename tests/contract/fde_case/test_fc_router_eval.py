"""`scripts/router_eval.py` with file-built turns (slice fde-case, Seam S6, Hardest seam 2; slice tester, from
the contract, not the code). The expected turn is built with the product's own `document_turn` on the file's
text, never a hand-copied frame."""

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from fc_fakes import CASE_DOC, CASES, json_strings, script, write_cases

from thinkhow.facilitation import Turn
from thinkhow.facilitation.types import document_turn

DOC_TEXT = "Кейс: побудувати демо за два дні.\nДва стейкхолдери: бізнес і технічний.\n"
DOC_BLOB = "878ea76899bf0d9ca5add5a42025d2b273bb08e9"  # `git hash-object` of DOC_TEXT, run by hand
OTHER_TEXT = "Друга вакансія: інженер, що працює з клієнтом.\n"
OTHER_BLOB = "fd80b47180fc01d404f2e8b847f5b2125e3733e7"


def folder_with_docs(tmp: Path) -> Path:
    folder = tmp / "set"
    (folder / "docs").mkdir(parents=True)
    (folder / "docs" / "brief.txt").write_text(DOC_TEXT, encoding="utf-8")
    (folder / "docs" / "ad.txt").write_text(OTHER_TEXT, encoding="utf-8")
    return folder


def own_doc_case() -> dict[str, Any]:
    return {"id": "x-1", "kind": "positive", "expect": "five-whys", "text": "📎 Бриф.pdf",
            "document": "docs/brief.txt"}  # fmt: skip


def history_doc_case() -> dict[str, Any]:
    return {
        "id": "x-2",
        "kind": "positive",
        "expect": "five-whys",
        "also_ok": ["issue-tree"],
        "history": [
            {"role": "user", "text": "📎 Бриф.pdf", "document": "docs/brief.txt"},
            {"role": "model", "text": "Бачу два стейкхолдери. Скільки у вас часу?"},
        ],
        "text": "📎 Вакансія.docx",
        "document": "docs/ad.txt",
    }


def plain_case() -> dict[str, Any]:
    return {"id": "x-3", "kind": "negative", "expect": "five-whys", "not_first": ["issue-tree"],
            "text": "  Щось зламалося вчора ввечері.  "}  # fmt: skip


def test_context_of_frames_a_document_turn_as_the_cases_turn_and_as_a_history_item(tmp_path: Path) -> None:
    folder = folder_with_docs(tmp_path)
    path = write_cases(folder, [own_doc_case(), history_doc_case()])
    module = script("router_eval")
    own, hist = module.load_cases(path)
    ctx = module.context_of(own)
    assert ctx.text == document_turn("Бриф.pdf", DOC_TEXT)
    assert ctx.history == []
    ctx = module.context_of(hist)
    assert ctx.history == [
        Turn("user", document_turn("Бриф.pdf", DOC_TEXT)),
        Turn("model", "Бачу два стейкхолдери. Скільки у вас часу?"),
    ]
    assert ctx.text == document_turn("Вакансія.docx", OTHER_TEXT)
    assert ctx.turn_no == 3


def test_load_cases_resolves_document_against_the_cases_folder_from_another_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = folder_with_docs(tmp_path)
    path = write_cases(folder, [own_doc_case()])
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    module = script("router_eval")
    (case,) = module.load_cases(path)
    doc = Path(case["document"])
    assert doc.is_absolute()
    assert doc.resolve() == (folder / "docs" / "brief.txt").resolve()
    assert module.context_of(case).text == document_turn("Бриф.pdf", DOC_TEXT)


def test_load_cases_changes_only_the_document_fields(tmp_path: Path) -> None:
    folder = folder_with_docs(tmp_path)
    written = [own_doc_case(), history_doc_case(), plain_case()]
    path = write_cases(folder, written)
    own, hist, plain = script("router_eval").load_cases(path)
    assert plain == plain_case()
    assert Path(own["document"]).resolve() == (folder / "docs" / "brief.txt").resolve()
    assert {k: v for k, v in own.items() if k != "document"} == {
        k: v for k, v in own_doc_case().items() if k != "document"
    }
    expected = history_doc_case()
    assert Path(hist["document"]).resolve() == (folder / "docs" / "ad.txt").resolve()
    assert Path(hist["history"][0]["document"]).resolve() == (folder / "docs" / "brief.txt").resolve()
    assert {k: v for k, v in hist["history"][0].items() if k != "document"} == {
        "role": "user",
        "text": "📎 Бриф.pdf",
    }
    assert hist["history"][1] == expected["history"][1]
    assert {k: v for k, v in hist.items() if k not in ("document", "history")} == {
        k: v for k, v in expected.items() if k not in ("document", "history")
    }


def test_a_missing_document_file_stops_the_load_with_file_not_found(tmp_path: Path) -> None:
    folder = folder_with_docs(tmp_path)
    case = own_doc_case() | {"document": "docs/no-such.txt"}
    path = write_cases(folder, [plain_case(), case])
    with pytest.raises(FileNotFoundError):
        script("router_eval").load_cases(path)


def test_a_document_on_a_turn_that_is_not_a_clip_turn_stops_the_load_with_value_error(tmp_path: Path) -> None:
    folder = folder_with_docs(tmp_path)
    module = script("router_eval")
    own = own_doc_case() | {"text": "Ось мій кейс, подивіться."}
    with pytest.raises(ValueError):
        module.load_cases(write_cases(folder / "a", [own]))
    hist = history_doc_case()
    hist["history"][0]["text"] = "Кейс у вкладенні"
    (folder / "b" / "docs").mkdir(parents=True)
    (folder / "b" / "docs" / "brief.txt").write_text(DOC_TEXT, encoding="utf-8")
    (folder / "b" / "docs" / "ad.txt").write_text(OTHER_TEXT, encoding="utf-8")
    with pytest.raises(ValueError):
        module.load_cases(write_cases(folder / "b", [hist]))


def test_the_real_set_frames_the_codecentric_document_in_fde_3_and_in_fde_1s_history() -> None:
    module = script("router_eval")
    cases = {c["id"]: c for c in module.load_cases(CASES)}
    assert "fde-3" in cases and "fde-1" in cases, "the fde-* cases are not in the set yet"
    text = CASE_DOC.read_text(encoding="utf-8")
    three = cases["fde-3"]
    name = three["text"].strip()[len("📎 ") :]
    assert module.context_of(three).text == document_turn(name, text)
    one = cases["fde-1"]
    first = one["history"][0]
    ctx = module.context_of(one)
    assert ctx.history[0] == Turn("user", document_turn(first["text"].strip()[len("📎 ") :], text))
    assert ctx.history[1] == Turn("model", one["history"][1]["text"])


class NoModel:
    def _fail(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no model call is expected in this run")

    generate_json = stream_json = search_text = _fail


def test_main_report_meta_carries_the_hash_object_of_every_document_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from thinkhow.platform import llm as pl

    folder = folder_with_docs(tmp_path)
    path = write_cases(folder, [history_doc_case(), plain_case()])
    module = script("router_eval")
    monkeypatch.setattr(module, "run", lambda cases, knowledge, llm, workers=4: [])
    monkeypatch.setattr(pl, "make_llm", lambda *args, **kwargs: NoModel())
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys, "argv", ["router_eval.py", "--cases", str(path), "--out", str(out), "--label", "т"]
    )
    module.main()
    (report,) = [p for p in os.listdir(out) if p.endswith(".json")]
    meta = json.loads((out / report).read_text(encoding="utf-8"))["meta"]
    assert "cases_blob" in meta
    found = json_strings(meta)
    assert DOC_BLOB in found and OTHER_BLOB in found, meta
