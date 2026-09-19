# W2-2 Versioned Timeline Persistence

Date: 2026-09-19. Status: data-layer slice PASS; editing UI/export pending.
Baseline: `55c7189`; dedicated worktree `GenBox-wb1-20260918`.
Authority: user-approved WB-2 contract 0.1 sections A-C, core contract 0.2.
Requirements VW-01/04/05/11; partial VA-05/06/12/13.

## First Wave

Implement section A backend: explicit create schema 1/2 (default 1), exact
version-2 audio field, mixed picture sequence and independently positioned
nonoverlapping audio track. Preserve count/time/profile/error boundaries.
Validate clip kind, source duration and audio-stream presence server-side.
Missing references preserve only unchanged clips in the same track.
In-place version switching is rejected; conversion uses a new project ID.
No runtime user data is migrated. Existing audio-less schema-1 fixtures must
remain valid without fabricated metadata. Unknown versions/keys fail closed.

The optional create `schema_version` and existing save/read routes are the only
public changes in this wave. Candidate refs remain empty. Export and online
editing are not enabled by this backend packet.

## Ownership

- Coordinator: `video_workbench/projects/schema.py`, `projects/store.py`,
  `video_workbench/api.py`, existing project/API tests, authoritative documents,
  and narrow shell save-as version preservation in `workbench.js`/browser tests.
- Bounded test implementer: only `tests/test_video_workbench_project_v2.py`.
  Consume the approved contract and existing service fixture; do not edit
  production code or existing tests. Synthetic temporary stores only.
- Existing reviewer: read-only stable code/contract checks after integration.

Agents share this checkout, not isolated per-agent branches. Do not revert
others' work, broaden staging, commit concurrently or dispatch more agents.
No credentials, paid requests, private uploads, dependencies, release, service
restart or deletion of preexisting debug directories.

## Verification And Exit

Cover strict versions/types, all eight clip keys, positive virtual still spans,
kind/stream consistency, 20+20 clip bounds, audio gaps versus overlap, maximum
of track ends <=120 seconds, missing-source preservation, relink revalidation,
revision conflict, old-byte readability, atomic failure and actual mixed-media
API save/reopen. Confirm auth/CSRF applies before schema processing.

After tests and independent review, hand stable schema/routes to a separate
auxiliary-UI packet. Do not claim UI/export/whole-phase completion from this
wave. Continue through the approved WB-2 waves, not a new approval request for
each already frozen field.

## Omni Alignment

This deterministic auxiliary state represents the user's selected source and
delivery audio; it does not simulate intelligent editing or borrow SAIS local
sampling defaults. Fixed research provenance remains in the Omni alignment
knowledge base. Online intent/candidate schemas remain a separate WB-3 gate.

## Evidence

```powershell
python -m pytest tests/test_video_workbench_project_v2.py tests/test_video_workbench_projects.py tests/test_video_workbench_project_segments.py tests/test_video_workbench_project_api.py tests/test_video_workbench_intervals.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
python -m pytest tests/test_video_workbench_browser.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
node --check static/js/workbench.js
```

Results: **431 passed in 19.42s**, **36 passed in 129.57s**, syntax PASS.
Independent review found no actionable issue and ran version-2 unit tests plus
the new schema-2 save-as browser case: **128 passed in 8.45s**.
The test implementer separately ran its synthetic unit suite: 127 passed.
These scopes overlap; no new whole-repository run is claimed.

Real H.264/AAC, silent H.264, still and PCM imports were saved into schema 2
and reopened after service reconstruction. Old schema-1 bytes and all originals
stayed unchanged. User-facing conversion controls and timeline editing are not
implemented by this backend result. No cloud, dependency or release side effect.

Resume with current Git state and the next approved UI/render packet; preserve
all four existing debug directories. Do not repeat the resolved approval gate.
