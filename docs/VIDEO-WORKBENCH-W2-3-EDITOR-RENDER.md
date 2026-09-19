# W2-3 Auxiliary Editor And Original-Source Render

Date: 2026-09-19. Status: IMPLEMENTED; local regression passed, WB-2 integration pending.
Baseline: `b416428`, W2-2 locally tested and independently reviewed.
Authority: approved WB-2 extension 0.1 and unchanged core/acceptance limits.
Same dedicated worktree/branch; no new dependencies or cloud side effects.

## Parallel Ownership

- UI implementer: `static/js/workbench.js`, `static/css/workbench.css`,
  new `tests/test_video_workbench_timeline_browser.py`, optionally new
  `tests/test_video_workbench_timeline_ui.mjs` for pure operation tests.
- Coordinator: `video_workbench/render/` and its tests, later approved
  export route/storage wiring, existing shared-entry integration tests,
  authoritative documents and all commits.
- Existing reviewer: stable read-only integration review, no overlapping edits.

Do not edit another owner's files. Existing browser tests may reveal a required
compatibility adjustment; report it to coordinator rather than weakening them.
No arbitrary backend DTOs, client-only fake results, service restart, private
media, provider calls, auto-install, production, push or publication workflow.
Actual export API will be wired only after tested render/job implementation.

## UI Slice

Keep the existing quiet AI director shell, media browser and large preview.
Add a compact auxiliary "片段准备" section, not a traditional-editor redesign.
Reuse scoped CSS tokens and existing controls; no global style changes.
No Figma source file is supplied; do not invent a file key or upload user media
to obtain a reference. Use the existing local component conventions.

- New drafts support schema 2. Existing projects retain their schema.
  An explicit "另存新版" action is required for a schema-1 conversion.
  Re-read all referenced asset metadata before conversion and validate ready
  state/digest/kind; missing/changed media blocks conversion. Preserve the old
  ID/file and current draft until the complete new save succeeds.
- Preserve "加入工程" as reference management. A separate action adds the
  selected asset as a clip, with explicit source range or still duration.
- Integer-microsecond source semantics: parse decimal seconds deterministically,
  up to six decimals; reject rather than clamp invalid input. Show actual
  selected bounds, timeline position, track and media type.
- Picture video/still sequence; independent audio positions. Source video
  audio is separate from the extra audio track. Mute checkbox and gain control
  appear only for audio-bearing clips, with exact approved gain range.
- Trim, split, duplicate, remove and picture move-left/right. Split creates a
  new ID and preserves exact duration; reordering never moves audio.
  Audio split preserves positions; duplicate audio needs a valid free position,
  never overlap or silently move existing audio.
- Session undo/redo restores draft content, not an old persisted revision.
  Preserve server conflict behavior and the user's unsaved draft.
  Guard asynchronous selection/conversion completion against stale state.
- Preview selected clip against its original source interval; video pause/seek
  remains bounded to that range. Label source selection truthfully; do not
  pretend separate source playback is the final mixed export.
- Block removal of a reference used by clips until explicit clip removal;
  missing media is visible and cannot authorize new operations.
- Keyboard controls for every edit; responsive 1440x900, 1114x994, 1024x768,
  390x844; no horizontal page overflow or preview obstruction.
- Keep only opaque IDs in browser storage. No prompts/media/project documents
  in localStorage. Save/reopen must use the real server.

Use synthetic real API browser journeys for video/still/audio addition,
exact trim/split/undo/redo, gain/mute, independent audio, save/reopen, explicit
conversion, missing assets and revision conflicts. Existing shell journeys
must remain supported. UI state alone is not a rendered-output PASS.

## Render Slice

The coordinator first builds a private, deterministic render compiler/executor,
then the approved immutable plan/job service. Inputs are resolved server-side,
leased and digest-verified originals. No browser strings become filters/paths.
Use existing bounded FFmpeg worker and render-slot reservation.

Support schema 1 video and schema 2 video/still/audio using exact source time,
contain/canvas/30 FPS, sample-aligned mix/gain/mute and explicit black tails.
Compile only fixed allowlisted filters. Validate complete output decode,
duration/frame budget, expected streams and A/V sync with real fixtures.
Do not expand input limits to accept portrait output by using the import path.
Temporary/derived/library output publication and error envelopes must follow
the approved export contract, with separate proof of idempotent recovery.

## Exit And Omni Mapping

These auxiliary features prepare the precise input and delivery of future
prompt-based editing. They do not implement AI understanding or six edit
families. Record paper/source mapping without copying research defaults.
WB-2 acceptance still needs combined UI/render, cancellation/recovery,
source integrity, 20-clip performance and independent review.

## Implemented Slice

- Schema-2 new drafts; explicit schema-1 Save As conversion; fresh referenced
  metadata validation; no automatic migration or in-place schema switch.
- Real API-backed picture/audio clip addition, source intervals, still duration,
  split/duplicate/reorder/remove, mute/gain, bounded source preview and
  revision-safe draft undo/redo. Source preview is not a mixed timeline player.
- Explicit replacement of an engineering reference with selected ready media,
  preserving clip IDs, intervals, timeline positions and audio fields. Missing
  originals can be replaced, but incompatible types, audio topology or short
  replacements are rejected instead of silently rewriting the selection.
- Private original-source compiler/executor: cumulative 30-fps boundaries and
  48-kHz audio placement, common source time origin, fixed contain profiles,
  sequential bounded picture encoding, gain/mute/mix with a non-normalizing
  limiter, disclosed black tails, complete decode and stream verification.
- Rendering shares proxy capacity and the one-GiB staging reservation, uses
  owned leases, verifies original bytes before/after, and cleans owned
  intermediates. Public output publication is deliberately not wired yet.

## Local Evidence And Review

Synthetic stores only; no private images/prompts, provider calls, dependency
installation, existing-service restart, production change or push/release.

- Original browser suite plus first 25 timeline cases: **61 passed in 263.17s**.
  Relink cases were added after collection and are not included in this count.
- Render suite before adding real cancellation: **34 passed in 98.14s**.
  Separate real paced native cancellation case: **1 passed in 1.63s**.
  Includes portrait/still/VFR/schema-1 sources, sub-frame selections, audio
  offsets, missing audio packets, independent audio, mute/gain/mix, changed
  source rejection and a two-minute, 20-clip 1080p synthetic export.
- Independent reviewer reproduced a 66.60-ms A/V error at a split one
  microsecond after a frame boundary. Fixed both frame/sample quantization
  compensation signs; eight parameterized split/offset regressions now cover
  this case. Independent re-review plus initial browser cases:
  **33 passed in 153.10s**, no remaining actionable finding at that checkpoint.
- Four populated viewport screenshots and decoded-preview pixels were checked
  by the UI implementer: 1440x900, 1114x994, 1024x768, 390x844.
  Independent reviewer inspected the mobile screenshot and completed a real
  missing-source replacement/save journey.
- These scoped counts overlap. They are not a whole-repository regression
  result or a claim of complete WB-2 export delivery.
- Later W2-4 backend integration checkpoint: **2694 passed in 826.76s**
  whole-repository tests, including the corrected single five-second native
  cancellation observation budget. This supersedes the old W2-3 pre-fix
  2623-pass/one-failure attempt. Final W2-4 publication review fixes have a
  separate 71-case focused run; export UI/integrated-source acceptance remains.

The attempted official filter-page retrieval returned no usable page body.
Runtime filter options were checked with the installed FFmpeg help and real
synthetic signal tests; no successful online documentation verification is
claimed for this slice.

## Next Packet: W2-4 Export Service

Use approved contract 0.1 sections B/C without another schema invention:

1. Immutable 15-minute export plans with strict source/project revalidation.
2. Persisted owner-bound jobs, idempotent admission, safe error envelopes,
   cancellation and interruption recovery without automatic rendering.
3. Explicit render-output validation/publication outside import dimension
   admission, including valid 1080x1920 portrait outputs. Do not loosen the
   1920x1080 import bound or forge an upload claim.
4. Keep source/result leases through atomic managed publication. Persist
   exact owned staging descriptors before native work; the current private
   executor alone is not a crash-recovery journal.
5. Genuine derived-asset claims and explicit idempotent video-library
   publication with collision/digest checks and no overwrites/deletions.
6. Connect UI export actions only to real tested routes. Verify immutable
   revision, public errors, restart/cancel, library receipts and complete
   mixed-media browser export before accepting WB-2.

## Resume

Use `GenBox-wb1-20260918` / `codex/wb1-baseline-20260918`, not the release
checkout. Read STATUS and approved contract first. Preserve all four preexisting
untracked debug directories. No real provider, production or release authority
has been added. WB-3 remains gated by WB-2 acceptance and separate contracts.
