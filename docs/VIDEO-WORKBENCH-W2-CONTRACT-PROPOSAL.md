# WB-2 Local Editing And Export Contract Decision

Date: 2026-09-19. Revision: 0.1 (approved).
Status: **USER-CONFIRMED: "批准 WB-2 契约方案" on 2026-09-19.**
Parent: core contract 0.2, PRD VW-05/06 and acceptance VA-05/06/07/20.
Sections A-C are the frozen WB-2 extension. Approval authorizes implementation
and synthetic verification, not automatic migration, phase acceptance or cloud
and release side effects. The historical filename is retained for stable links.

## Why This Decision Is Needed

Read-only review of baseline `06cb37a` found:

- Core schema 1 already describes the seven video-clip fields. W2-1 can
  implement these without adding fields; it has its own evidence packet.
- PRD/VA-05 requires volume and mute, but schema 1 has no audio-control fields.
- Preflight, immutable export and publication are agreed operations, but
  exact plan/job payloads and persisted export provenance are not frozen.
- `AssetRecord.origin` permits derived assets, but `AssetService` authorizes
  only upload/library claims today. A derived enum alone is not authorization.
- Existing import/proxy recovery must not accidentally process export records.

The approved extension below settles WB-2 only. No online calls or new
dependencies. Implementation/tests may proceed; acceptance still requires
evidence. Unattended migration of existing user data remains prohibited.

## A. Versioned Auxiliary Timeline

Schema 1 stays readable and writable with its existing video-only semantics.
Schema 2 retains all project top-level fields, fixed output profiles, identity,
revision/timestamp ownership and the two ordered tracks.
`candidate_refs` remains empty; no WB-3 object is introduced.

Each schema-2 clip retains the seven frozen fields and adds exactly:

```json
{"audio": {"muted": false, "gain_milli": 1000}}
```

`audio` is null for an image or silent video, and required as the exact
two-field object for an audio-bearing video or audio clip. `muted` is a strict
boolean. `gain_milli` is a strict integer in [0, 2000], where 1000 is unity,
0 is silence and 2000 is double amplitude. This is local delivery gain, not an
AI generation option. Do not apply unknown defaults on loading a malformed file.
Master output must be bounded against clipping with tested sample alignment;
no automatic ducking, loudness normalization or unadvertised fades.

Video/audio source intervals use verified source durations and exact rate 1.
Still-image intervals are a virtual display span: in=0, out=duration,
duration in [500000, 30000000] microseconds. No still source duration is
invented in asset metadata. Picture sequence starts at zero, is contiguous
and contains at most 20 video/image clips. One independent audio track has
at most 20 audio clips, ordered by start with no same-track overlap; it may
contain gaps. Picture edits never ripple the independent audio track.
Project end is the maximum track end and cannot exceed 120 seconds.
Audio beyond the picture end uses an explicit black canvas for the tail;
export preflight discloses this, rather than truncating audio silently.
At least one picture clip is required for MP4 export.

All edits are non-destructive; duplicate/split create unique bounded clip IDs.
Reorder/delete recompute picture starts; undo/redo is session-local. Missing
assets allow exact unchanged clip preservation, not new bounds, relinking or
rendering. A relink is an explicitly selected ready replacement asset followed
by a revision-safe project save; revalidate every affected interval, stream
and audio setting, without a path-selected relink endpoint.

### Compatibility

- Reads never rewrite schema-1 files. No startup/bulk migration.
- New projects may explicitly select schema 2. The existing create request's
  optional `schema_version` defaults to 1 for old callers and accepts only 1/2.
- Upgrading an existing project is a user-triggered **Save As schema 2**:
  create a new project ID, convert frozen fields and explicitly initialize audio
  from verified stream metadata. Missing assets block conversion, not old reads.
- Keep the original project and media unchanged. No in-place version switch.
  Stale saves continue returning conflict without replacing drafts.
- Older binaries reject schema 2 and leave files untouched; reverting code
  must not require rewriting users' projects back to schema 1.

## B. Local Export Plan And Job

Routes below live under `/api/video-workbench`, use the existing auth/CSRF and
single-workspace owner boundary, reject unknown fields and return no-store data.
No request carries paths, FFmpeg expressions, credentials or arbitrary URLs.

| Route | Exact request | Result |
| --- | --- | --- |
| POST `/export-plans` | `project_id`, `expected_revision` | plan view below |
| POST `/exports` | `plan_id`, `idempotency_key` | export response envelope below |
| GET `/exports/{job_id}` | no body/query | same export response envelope |
| POST `/exports/{job_id}/cancel` | empty JSON object | same export response envelope |
| POST `/exports/{job_id}/publish` | empty JSON object | `job_id`, `asset_id`, `library_item_id` |

Exact plan view:

```text
contract_version=1
plan_id
project_id
project_revision
snapshot_sha256
output_profile
duration_us
has_audio
warnings[]  (allowlisted codes: black_tail, audio_gain_above_unity)
created_at
expires_at
```

Preflight validates a whole project, managed inputs/digests, metadata, timeline,
tools and limits. Snapshot hash is server-derived over canonicalized snapshot
and verified inputs. Plan lifetime is 15 minutes; expiry is checked server-side.
No rendering occurs during preflight. Source changes or a changed project
revision before submission cause conflict and require new preflight. Output
preferences come from the project profile, not duplicated client overrides.

Submit atomically binds one idempotency key to one plan and intent hash.
Identical repeats return the same job; a different plan/intent is conflict.
Check an existing idempotent receipt before plan expiry so a delayed repeat
can retrieve its original result without rendering again. Hold input leases
through render, validation and atomic asset publication.
After submission, later project edits do not alter the job's captured snapshot.
Source changes before/during use fail closed; leases alone are not hash proof.

Use existing job-view keys: `job_id`, `operation`, `state`, `stage`, `progress`,
`asset_ids`, `project_id`, `request_id`, `created_at`, `updated_at`.
Local states: queued, preparing, running, finalizing, succeeded, failed,
cancel_requested, cancelled, interrupted.
Existing public error codes remain unchanged; no raw worker output is returned.
Progress is measured or null, never elapsed-time synthetic percentages.

The exact successful HTTP submit/read/cancel envelope is:

```json
{
  "job": {"operation": "export", "...": "all job-view fields listed above"},
  "error": null
}
```

The ellipsis documents the existing exact job-view fields, not an accepted
wire key. `error` is always present: null for ordinary queued/running/succeeded
and cleanly cancelled states; otherwise the existing public error object with
exact `code`, `stage`, `message`, `retryable` and `field` keys (`field` nullable).
Failed tasks require a non-null safe cause such as `disk_space`/`invalid_result`.
Interrupted tasks expose `internal`, stage `recovery`, retryable=false and
a localized interruption message. Cleanup-pending observation exposes
`cleanup_pending` while keeping the truthful nonterminal job state.
Cancellation requested without a cleanup error has null error.
No re-render is triggered by reading a failure or its retryable hint.

Before a job exists, admission/auth/conflict errors use the existing non-2xx
`{"error": <public error object>}` response and never invent a job ID.
Tests must assert envelopes for successful/failed/interrupted/cleanup-pending
polling and verify that unknown worker exceptions cannot leak private paths.

Private version-1 plan/job envelopes include owner, immutable project/input
snapshot, plan binding, publication receipt and owned staging/lease descriptors.
Approved confined subdirectories:

```text
storage/video_workbench/jobs/export_plans/{plan_id}.json
storage/video_workbench/jobs/exports/{job_id}.json
```

These approved additions must not be read by the old import
`job_*.json` recovery loop. Each envelope is capped at the existing 4-MiB
project snapshot plus 256 KiB bounded metadata. Publication never copies
credentials or instructions into a public job view. The existing one-render
slot and 1-GiB temporary reservation apply jointly to proxies and exports.
Plan/job retention is explicit; do not add automatic deletion of user history.

Restart marks unfinished render work interrupted; never automatically re-render.
Restart may reconcile an already atomically published asset/library receipt
after identity/digest validation, without running FFmpeg again. If publication
cannot be proven, retain the last safe state and report the ambiguity.
Cancellation acknowledgement/owned-process termination/cleanup follow existing
limits; cleanup failure cannot be presented as completed cancellation.

## C. Export Asset And Library Publication

Render only managed originals into owned staging, never browser proxy bytes.
Use fixed argument arrays and allowlisted filters compiled from validated data.
Keep the two 1080p/30/contain profiles and MP4 H.264 yuv420p/AAC output.
Validate complete decoding, duration within one output frame, expected streams,
synthetic A/V alignment within 50 ms and unchanged input hashes.

Export validation is separate from import admission: the frozen portrait
output 1080x1920 is valid, but does not expand the 1920x1080 input boundary.
Only verified results become managed `origin=derived` assets under the existing
asset storage layout. Keep AssetView unchanged. A finalized, owner-bound export
claim authorizes authenticated asset access; never impersonate upload/library.
Private job provenance records source project/revision, input digests, output
digest and output profile. Validate claim ownership/digest on reads.

Explicit publication copies the already validated result into the existing
video library with a server-generated noncolliding identity. It does not render
again, overwrite an existing video, or delete the managed result. Persist and
reconcile an idempotent receipt; repeated publish returns the same identity.
If the published file later disappears/changes, report conflict rather than
silently recreating it. No user prompts or private project metadata go into
public library logs or release artifacts.

## Implementation Waves And Gates

1. Version-2 validators/explicit conversion plus strict compatibility tests.
2. Auxiliary UI state, undo/redo and source selection against frozen routes.
3. Immutable render planner/executor and derived-asset access/publication.
4. Real mixed-media API/browser journey, interruption/cancellation/source
   integrity, 20-clip performance and independent review.
5. Only after WB-2 acceptance, start reviewed WB-3 local contracts/adapters.

Coordinator owns schemas, routes, shared auth/storage wiring and documents.
At most two implementers with disjoint packets: timeline/UI and render/test.
An independent reviewer checks integrated code and evidence before acceptance.
No worker can modify the other worker's files or relax a frozen test.

Rollback during development is code-only in the isolated worktree; do not
delete/migrate existing user projects. Synthetic fixtures and tests stay in
owned temporary stores. No paid usage, remote uploads, new packages or release
side effects are authorized by approval of this document.

## Decision Recorded

The user explicitly approved A-C as the WB-2 local schema/export extension,
keeping explicit Save As conversion, no automatic migration and all
cloud/release gates. WB-3's separate contract decision remains pending.
