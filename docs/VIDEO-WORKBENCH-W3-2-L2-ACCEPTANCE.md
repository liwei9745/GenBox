# W3-2 L2 Local Acceptance

Date: 2026-09-20. Status: LOCAL PASS.
Source checkpoint: `fc5ed5b`.
Contract: [W3-2 revision 1.0-rc3](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md).

## Delivered

- Internal owner-bound instruction revision CAS, manual provenance reset,
  analysis/edit plan construction and exact visible compilation.
- Separate consent bound to the complete plan, profile, source selection,
  parameters, output and transport policies.
- Atomic consent consumption and queued-task creation, with replay returning
  the original task and reserved settlement capacity.
- Analysis acceptance creates exactly input R -> reviewed R+1; downstream
  edit planning, consent and submit check the accepted analysis context and
  current analysis profile without conflating it with the edit profile.
- Source/reference ownership, actual hashes, leases and stale project checks.

## Evidence

Working directory: `E:/AI/GenBox-worktrees/p4planux/GenBox-wb1-20260918`.

Final test-implementer lifecycle verification:

```text
python -m pytest -q tests/test_video_workbench_ai_lifecycle.py --tb=short
103 passed in 109.70s
```

Independent read-only review closed the reviewed-analysis context finding:
95 original cases passed in 83.88s, then 8 added provenance regressions
passed in 14.86s. No remaining L2 blockers were identified.

Coordinator scoped regression on the final production source:

```text
python -m pytest -q tests/test_video_workbench_ai_records.py tests/test_video_workbench_ai_store.py tests/test_video_workbench_ai_contracts.py tests/test_video_workbench_projects.py tests/test_video_workbench_project_v2.py tests/test_video_workbench_export_contract.py -W error::pytest.PytestUnhandledThreadExceptionWarning
914 passed in 96.95s
```

Scoped whitespace checks passed. Counts from separate selections are not
summed; this is not whole-repository or end-to-end AI delivery evidence.

## Boundaries And Resume

Analysis completion in these tests uses valid synthetic stored transitions,
not an implemented runner. No upload, provider call, public route, dependency
installation, production action, push or release occurred.

Next: L3 fixture runner, durable upload/POST permits, cancellation, unknown
outcome settlement and startup recovery. L4 must qualify actual decoded
candidate media and implement private admission/populated-project acceptance.
L5 still requires integrated fault/restart/privacy/full regression and review.
The four pre-existing untracked debug directories remain untouched.
