# Оновлення залежностей: що вийшло

Перелік: `.engine/maintain/updates.json` (ffb618b395974ecb369b9548b03630e643b2c6688fc70179a0489bf8737d8e6e). Написав `owner_action.py update-deps` — runner за відповіддю власника «так».

Оновлено 5 з 7.

- `google-cloud-storage` 3.17.1 → 3.17.2, `pydantic` 2.14.3 → 2.14.4, `pyyaml` 6.0.3 → 6.0.4, `ruff` 0.17.5 → 0.17.6 — оновлено, перевірки зелені, commit `5bfbff9`.
- `google-auth[requests]` 2.62.2 → 2.63.1 — СКАСОВАНО: після оновлення gates «не гірше» червоні; файли повернуто з git; `uv sync --frozen` — код завершення 0. Вивід:
  ```
  gate[ci] 2 finding(s), exit 2
    block tests/contract/document_upload/test_du_catchup_smoke.py:119 [tests] _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _
    block tests/contract/document_upload/test_du_catchup_smoke.py:31 [tests] AssertionError
  ```
- `import-linter` 2.16 → 2.17 — оновлено, перевірки зелені, commit `561126e`.
- `playwright` 1.64.1 → 1.65.2 — СКАСОВАНО: команда оновлення завершилась з кодом 1; файли повернуто з git; `uv sync --frozen` — код завершення 0. Вивід:
  ```
  × No solution found when resolving dependencies for split (markers:
    │ python_full_version >= '3.15'):
    ╰─▶ Because thinkhow:dev depends on playwright==1.64.1 and
        playwright==1.65.2, we can conclude that thinkhow:dev's requirements
        are unsatisfiable.
        And because your project requires thinkhow:dev, we can conclude that
        your project's requirements are unsatisfiable.
  
        hint: While the active Python version is 3.13, the resolution failed for
        other Python versions supported by your project. Consider limiting your
        project's supported Python versions using `requires-python`.
  ```
