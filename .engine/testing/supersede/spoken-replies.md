# Supersede package: spoken-replies by deep-research-agent

test_sr_instructions.py and test_sr_invariants.py fail at collection with `KeyError: 'План'`: the helper
sr_fakes.py names `DEEP_RULES = ("План", "Пошук", "Звіт")` and sr_oracle.py reads `RULES["План"]` and holds the
exact system texts `deep|План|…`, `deep|Пошук|…`, `deep|Звіт|…`.

New contract line: «правила `deep.md` «План», «Пошук», «Звіт» замінені одним «Вступ»; «Згода» без змін.»
Why: those three rules are gone; the deep calls that remain are «Вступ» (the proposal's sentences) and «Згода».
What spoken-replies holds — every model call that talks to the person carries the listening rule and the
language rule after its own rule — should hold for «Вступ» (it is built by the same `_system(rule, ctx)` as
before) and «Згода». The oracle's exact texts for «Пошук»/«Звіт» are gone with the search cycle.
Other files of this slice (test_sr_language.py, test_sr_web.py, test_sr_workspace.py, the catch-up files and
voice_conversation_mode_block) are not affected as far as the builder sees; judge them only if you find a line.
