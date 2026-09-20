# W3-2 L3 Local Acceptance

Date: 2026-09-20. Status: LOCAL PASS.
Contract: [W3-2 revision 1.0-rc3](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md).

## Delivered

- Explicitly injected in-process fixture callbacks; application defaults have
  no dispatcher or registered online profile.
- Durable pre-upload/pre-POST permits for none, inline and separate delivery,
  with source leases and authorization revalidation before each new boundary.
- Sync/async structured analysis, at most 60 polls/10 minutes, memory-only
  handles, sanitized failures, no automatic upload or POST retry.
- Cancellation requests, service-wide in-flight deduplication, shutdown lease
  protection and startup recovery into conservative terminal states.
- Task settlement spends its own measured metadata reservation. Terminal
  outcomes release metadata capacity; unresolved media remains quarantined.
- One consumed task per analysis plan, even with multiple consents. Exact
  same-consent replay returns the original task; new analysis needs a new plan.

## Evidence

Working directory: `E:/AI/GenBox-worktrees/p4planux/GenBox-wb1-20260918`.

Final test-implementer runner verification:

```text
python -m pytest -q tests/test_video_workbench_ai_runner.py --tb=short
104 passed in 111.30s
```

Covers transport modes, callback counters, cancellation races, leases, stale
bindings, malformed receipts, poll limits, startup/terminal recovery,
pre/post-replace faults at dispatch/confirmation/result commits, duplicate
analysis consent and protected settlement capacity.

Coordinator regression on final production code:

```text
python -m pytest -q tests/test_video_workbench_ai_records.py tests/test_video_workbench_ai_store.py tests/test_video_workbench_ai_lifecycle.py tests/test_video_workbench_ai_contracts.py tests/test_video_workbench_storage_faults.py tests/test_video_workbench_jobs.py --tb=short
723 passed in 89.43s
```

Independent read-only review closed the duplicate-analysis finding and found
no remaining L3 blockers. Its successive scoped runs were 335 record/runner
cases, 6 duplicate-consent cases, and 8 closure/confirmation/result/reservation
cases. They overlap and are not summed or represented as a full final suite.
Scoped whitespace checks passed.

## Limits And Resume

These are offline fixtures, not an online provider or paid-call qualification.
Successful edit candidate decoding/publication is deliberately not claimed:
the L3 edit output path fails closed until L4 supplies actual media admission.
Physical edit allocations remain conservatively reserved/quarantined.

Next: L4 actual bounded decoding, private candidate authorization, allocation
accounting and journaled populated-project acceptance. Preserve original media,
source projects, ordinary import/export claims and empty candidate_refs.
L5 integrated fault/privacy/restart/full regression remains required.
No network, dependency installation, public routes, production, push or release.
