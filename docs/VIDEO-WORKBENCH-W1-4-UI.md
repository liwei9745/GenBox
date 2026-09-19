# W1-4 Local Workbench UI Packet

Date: 2026-09-19
Status: W1-4 local UI slice verified, including DEV-no-login regression.
Full WB-1 / W1-5 acceptance is not claimed.

## Objective And Boundaries

Connect the frozen WB-1 media and project APIs to an independent `#/workbench`
entry in the existing static application. Preserve existing generation routes.
Deliver external import, paginated library selection, authenticated preview,
explicit project asset references, save and reopen. Timeline clips, relinking,
export, provider calls and paid operations remain out of scope.

References: `VIDEO-WORKBENCH-UX.md`, `VIDEO-WORKBENCH-W0.4-UX.md`,
`VIDEO-WORKBENCH-WB1-FIXTURES.md`, `VIDEO-WORKBENCH-W1-3-PROJECTS.md`,
`VIDEO-WORKBENCH-LIBRARY-PICKER-PROPOSAL.md` appendix 0.1 and
`VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md`.

## Ownership And Handoff

- UI implementer: `static/js/workbench.js` and `static/css/workbench.css` only.
  Mount into `#pageWorkbench`; expose `window.genboxWorkbench.enter()` and
  `leave()`. No backend, shared navigation, global style or schema changes.
- Coordinator: shared navigation and HTML wiring, isolated synthetic server,
  browser integration tests, evidence and authoritative documents.
- Reviewer: read-only review after integration. No acceptance by summary alone.

Workers share the checkout and must preserve other edits. No dependency
installation, private media, real credentials, production actions, releases,
workflow dispatch or extra subagent trees. Return changed paths, checks,
limitations and resume instructions. Two unsuccessful repair cycles require
reassessment.

## UI Contract

- Preview-first layout: project toolbar, asset browser, preview, inspector,
  bounded project-reference list and job area. Mobile panels remain reachable.
- Use existing visual tokens and native accessible controls. No new framework.
- Memory-only administrator credential. No credentials in URLs or storage.
  Multipart requests must let the browser assign their content type.
- Candidate list is metadata-only; explicitly selected candidates get a bounded
  authenticated preview. Register only after explicit confirmation, including
  the preview's `X-Content-SHA256`. Close/Escape/backdrop restores focus.
- Media uses authenticated bounded fetches and disposable object URLs. Abort
  stale selection requests and release media on navigation/replacement.
- Refresh reattaches known jobs by ID; never repeats an import POST.
  Persist only non-secret project/job IDs, not keys, media or filenames.
- Project opening accepts an exact project ID. Remembering the latest ID does
  not imply that a server-side project-list endpoint exists.
- Preserve the loaded document identity/revision/timestamps. Save conflict or
  uncertain failure retains the local draft. Explicit reload confirms discard;
  save-as uses create plus save without replacing the draft until successful.
- Existing missing references remain visible and are not silently removed.
- Remote import disclosure distinguishes transfer to the current GenBox host
  from AI upload. Show actual stages and per-file errors, not fake percentages.

## Verification

Use isolated synthetic stores and actual `build_router` endpoints, not mocked
success responses for primary acceptance. Exercise image/video/audio import,
candidate preview/register, project save/refresh/reopen, save conflict, missing
asset, authentication, jobs and media cleanup. Target viewports: 1440x900,
1114x994, 1024x768, 390x844. Capture screenshots and check overflow/preview
dimensions, dialog keyboard/focus behavior and existing navigation.

Run focused browser/API checks, all workbench tests and applicable generation
regressions. Record exact commands/results and remaining W1-5 gates before
claiming completion. Development server uses an unused loopback port and only
temporary synthetic data; do not restart the user's existing service.

## Implemented Local Flow

- `static/js/workbench.js` and scoped `static/css/workbench.css` implement the
  independent route; shared navigation and login notification are wired in
  `index.html`, `app-all.js` and the legacy `app.js` entry.
- External image/video/audio import supports file selection and file drop.
  The jobs area displays actual backend stages/results, explicit cancellation
  and known-job recovery without replaying upload requests.
- The paginated library picker requests previews only on selection, binds
  registration to the source digest and inspects terminal file/job outcomes
  even when the HTTP response is 200. Registration locks candidate changes.
- Authenticated object-URL previews support images, audio, H.264 playback and
  optional local proxy preparation. Stale requests are invalidated and object
  URLs revoked on selection/navigation changes.
- New/open/save/save-as use the frozen project API and optimistic revision.
  Unsaved drafts survive conflicts, existing missing references remain intact,
  and missing or changed source content cannot be added as a new reference.
- The workbench-specific login validates the memory-only key against the real
  asset API, including when the surrounding dev-mode shell has no login gate.
  Browser persistence is restricted to validated project/job IDs.

## Review And Recovery Findings

Scoped read-only review identified and closed stale selected assets after
new/open, false library-success reporting for failed jobs and adding a source
whose content changed after metadata retrieval. Real-API browser regressions
cover those cases. Coordinator checks additionally cover candidate switching
during registration, explicit import cancellation and source-change recovery.

The initial whole-repository run reported `2250 passed, 2 failed`. Both failures
were traced to the injected cleanup-failure browser test retaining its owned
process-wide admission reservation after the test. The test now restores the
real cleanup method and releases only its own synthetic staged media in
`finally`; production admission limits are unchanged. The ordered regression
of both injected cases followed by the two affected tests passed:

```powershell
python -m pytest tests/test_video_workbench_browser.py::test_library_failed_job_does_not_announce_success tests/test_video_workbench_jobs.py::test_async_cancel_duplicate_and_csrf tests/test_video_workbench_media_boundaries.py::test_only_two_import_jobs_admitted -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: `4 passed in 10.34s`. Whole-repository rerun then passed:

```powershell
python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: `2254 passed in 457.44s`. This run predates the subsequent explicitly
requested DEV-no-login delta below; that delta has separate verification.
JavaScript syntax checks, Python compilation and `git diff --check` passed.
Limited added-file secret/private-path heuristics found no matches; this is not
a comprehensive security audit. Scoped read-only review closed its actionable
findings; it does not replace W1-5 integrated acceptance.

Populated H.264 preview screenshots were inspected at 1440x900, 1114x994,
1024x768 and 390x844. Tests check decoded dimensions, playback advancement,
responsive panel reachability, keyboard file selection and project save.
Screenshots contain synthetic media only and remain temporary test output.

## Remaining Boundaries

- If an import is accepted but its response is lost before the client learns
  the job ID, refresh cannot discover that job. The client does not replay the
  POST or infer private backend job-ID derivation. A public recovery contract
  would be needed to close this gap.
- There is no project-list or relink endpoint. Open uses an exact known project
  ID; only the latest project ID is remembered. Missing references are retained,
  not silently repaired or deleted.
- Browser tests use actual workbench APIs with synthetic temporary stores.
  The isolated lab stubs surrounding setup/provider discovery only; this does
  not establish production, packaged, cross-platform or full-runtime acceptance.
- W1-5 still owns the integrated independent review, individual acceptance
  ledger and reproducible VA-20 measurements. WB-2 timeline/export, WB-3 online
  editing and release work have not started.

## Resume

Use the dedicated `GenBox-wb1-20260918` checkout and branch
`codex/wb1-baseline-20260918`, not the ambient release worktree. Read
`docs/STATUS.md`, run `git status --short`, then verify the scoped test evidence
before advancing. Preserve all four pre-existing `tmp-debug-media*` folders.
The lab launcher is `python scripts/workbench_lab.py --port <unused-port>`;
it uses loopback, temporary synthetic stores and a local credential file.
Never copy that credential into documentation, command arguments or Git.

## User-Requested Local DEV Access

USER-CONFIRMED on 2026-09-19: local development must not require typing an
administrator key. The isolated lab now offers `--dev-no-login`. It accepts only
loopback peers and loopback Host values, rejects foreign Origin and cross-site
requests, and supplies its synthetic identity on the server. No credential is
returned to the browser or written to a key file in this mode. Router auth and
mutation-origin checks remain intact; normal runtime and default lab auth are
unchanged. The frontend lets the API decide authentication instead of rejecting
an absent in-memory key before issuing a request.

Targeted local-lab checks and a real browser import/save without a key:
`4 passed, 30 deselected in 5.57s`. Final command:

```powershell
python -m pytest tests/test_video_workbench_browser.py tests/test_video_workbench_lab.py tests/test_setup_security.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: `75 passed in 112.17s`. A preceding run exposed a test login-completion
race; the login helper now awaits `genbox-authenticated` before changing
identity. Scoped read-only review found no additional issue in the DEV delta.
The loopback lab was restarted with this option
on port 8906, verified at 2026-09-19 13:15 +08:00: setup reports `dev`,
`auth_required=false`, and unauthenticated asset listing succeeds. Port 8895 and
real media/configuration were not changed. This is not a production auth bypass.
