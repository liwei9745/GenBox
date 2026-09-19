# W3-1 Local AI Foundation Evidence

Date: 2026-09-19. Status: LOCAL PASS (bounded W3-1 only).
Authorization: explicit user approval of
[W3-1 revision 0.1](VIDEO-WORKBENCH-W3-1-CONTRACT-PROPOSAL.md).
Baseline: `21ccc74`, dedicated `codex/wb1-baseline-20260918` worktree.

## Delivered Scope

- `video_workbench/ai/contracts.py`: immutable detached capability, parameter,
  preset, edit/source/context and review value objects; sanitized internal
  errors mapped to existing public codes.
- `validation.py`: strict bounded profile/parameter validation; empty
  application evidence/predicate tables; trusted evidence level checks;
  new-draft-only defaults, explicit omissions, fixed values and exact
  decimal-step validation. Registered Python predicates receive immutable
  normalized parameters; no rule source or vendor JSON executes.
- `presets.py`: local add/remove/replace, attribute/global/complex change and
  free edit; explicit editable changes/preservation, normalized structural
  conflict rejection and literal JSON review compilation. User wording is
  retained as data; no semantic inference or consent grant.
- `intents.py`: injected immutable context, exact current-profile comparison,
  saved project revision/clip/source ownership/digest/readiness checks,
  selected-interval and reference constraints. Long original videos remain
  eligible for short selected intervals. No AssetService construction or I/O.
- `tests/test_video_workbench_ai_contracts.py`: scoped fixture registries and
  deliberately different sync-bytes/async-job adapters. Failed preflight
  leaves both upload and submit counters at zero.
- `tests/test_video_workbench_ai_isolation.py`: fresh-interpreter audit of
  package import, defensive copies and malformed-value checks.

`intents.py` is a pure helper split from the coordinator-owned validation
boundary for readability; it adds no contract fields or integration surface.
Evidence/predicate tables are backend-owned, empty by default and populated
only by scoped tests. No application model registration is added.

## Verification

- Initial independent test implementation: 296 cases, 294 passed and two
  failures exposing HTML disclosure acceptance. Fixed before full regression.
- Initial focused combined run: **306 passed in 2.19s**.
- Independent source review found the context wrapper wrongly reduced the
  approved 64 KiB descriptor budget. Fixed by validating the descriptor and
  context facts separately. Regressions accept 65,500/65,536-byte profiles
  inside larger contexts and reject a 65,537-byte descriptor.
- First full attempt: **3031 passed, 1 failed in 1017.62s**. Test collection
  overlapped the final fixture edits, so this run is not a stable-source
  acceptance result. The mismatched resolver fixture prompted an incorrect
  temporary special-case exception rethrow; independent review rejected it.
  Blanket resolver exception sanitization is restored, with validation of
  returned context outside the resolver exception boundary.
- Second full attempt: **3032 passed in 1017.74s**, but it imported the
  temporary rethrow revision. This is also not final-source acceptance.
- Final focused run: **311 passed in 2.70s**; independent rerun:
  **311 passed in 5.32s**. The added resolver-raised `AIContractError` case
  proves arbitrary exception field text stays out of formatted tracebacks.
- Final independent source review: no remaining blockers.
- Final frozen-source full regression:
  `python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning`
  -> **3033 passed in 1013.22s**, no skips. Source and tests stayed unchanged
  throughout this run. This supersedes both earlier full attempts; do not sum
  overlapping runs.
- `python -m compileall -q video_workbench/ai` and `git diff --check` passed.
  Scoped source/test inspection found no credentials or private media; test
  URL/text markers are synthetic. Four existing debug directories were untouched.

## Research Alignment And Limits

The existing [pinned Omni mapping](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) supplies
the six edit families and reviewed target/modify/preserve structure. W3-1
implements deterministic intent construction, not the paper's learned
reasoner, diffusion pipeline, hosted model or reported quality.

No new external research or live-provider qualification was performed in this
packet. No copied research code/prompts/media, model weights, generic sampling
controls or dependencies were introduced.

The package has no AI HTTP routes, persistent store, uploads, credential
handling, actual model adapter, billable submission, browser UI or candidate
acceptance. Existing project schemas and generation routes are unchanged.
Fake protocol results are synthetic bytes, not decoded generated video.
No service restart, production operation, GitHub push or release occurred.

## Resume And Next Gate

W3-1 local implementation, final tests and independent review are complete.
Preserve the owned source/tests/docs in a local commit and retain the four
pre-existing untracked debug-media directories.

After W3-1 local acceptance, prepare the separate W3-2 durable intent,
analysis/edit consent, unknown-submit/recovery and candidate lifecycle
proposal. Review and obtain explicit approval before implementing those
contracts. Full WB-3 remains incomplete until its adapter, UI and separately
authorized live-quality gates pass.
