# Supersede package: skel-guards-deploy by deep-research-agent

tests/contract/walking_skeleton_block/test_wsblock_connections.py::test_s3_web_binds_respond_into_a_facilitate
fails: `assert set(deps.facilitate.keywords) == {"knowledge", "llm"}` — the facilitate now carries
`researcher` too.

New contract line: «`Deps.collect: Collect | None = None`; `app.build_deps`: `researcher = make_researcher(settings)`;
`facilitate` з `researcher=researcher`; `collect = partial(deep.collect, researcher)` або `None`.»
Why: the binding of `respond` into a partial stays (func is respond, knowledge and llm bound); the set of its
keywords grows by `researcher`. Nothing else of this slice is affected.
