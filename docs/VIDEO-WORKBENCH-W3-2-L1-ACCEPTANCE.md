# W3-2 L1 Local Acceptance

Date: 2026-09-20. Status: **LOCAL PASS**.
Contract: [W3-2 revision 1.0-rc3](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md).

## Delivered

- Strict canonical UTF-8 AI record/value validation with duplicate-key,
  non-finite, Unicode, depth, identity, null/missing and byte-budget checks.
- Whole private per-project snapshot closure across profiles, policies,
  instructions, plans, tasks, materializations, candidates and acceptances.
- Owner-bound `AIStore` using the existing runtime/process writer lease,
  atomic flush/fsync/replace, post-commit uncertainty handling and quotas.
- Immutable history and conservative task/materialization/acceptance transition
  rules, including settlement metadata reservations and candidate/source
  revision binding.
- `AssetService.ai` private companion-store entry point. No public AI route,
  provider, upload or model registry was added.

## Evidence

Focused L1 suites:

```text
python -m pytest -q tests/test_video_workbench_ai_records.py tests/test_video_workbench_ai_store.py
295 passed in 6.42s
```

Earlier AI/project/media/export regression selection:

```text
python -m pytest -q tests/test_video_workbench_ai_records.py \
  tests/test_video_workbench_ai_store.py \
  tests/test_video_workbench_ai_contracts.py \
  tests/test_video_workbench_projects.py \
  tests/test_video_workbench_project_v2.py \
  tests/test_video_workbench_export_contract.py \
  -W error::pytest.PytestUnhandledThreadExceptionWarning
882 passed in 69.01s
```

The 882-test command preceded the final L1 settlement/revision fixes and
added tests. It is a scoped regression selection, not frozen-final-source
or whole-repository evidence. The 295-case focused run covers final L1 code.
No network, provider, private upload, dependency installation, production
operation, route change or release was performed. The four pre-existing
`tmp-debug-media*` directories remain untracked and untouched.

Independent read-only review on 2026-09-20 found no remaining L1 P1/P2
blockers. L2 must preserve these boundaries and add tests for instruction
revision CAS, analysis/edit plan compilation, consent replay and stale-binding
rejection.

## Resume

Next packet: W3-2 L2 instruction/analysis/edit plan services and atomic
operation-bound consent/submit creation. Keep public routes and real transports
deferred to the separately approved API/adapter gates.
