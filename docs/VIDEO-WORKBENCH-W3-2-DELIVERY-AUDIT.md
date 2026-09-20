# W3-2 Remaining Acceptance And Shortest Delivery Path

Date: 2026-09-20.
Audit baseline: local source checkpoint `0351e32`,
`codex/wb1-baseline-20260918`, worktree `GenBox-wb1-20260918`.

## Decision And Scope

USER-CONFIRMED: finish the current repair and checkpoint it; audit L4/L5,
separate necessary repairs from deferrable enhancements, and prioritize the
prompt-driven editing loop. Do not expand scope or waive safety. Propose audio
policy or contract changes before implementation.

This audit changes execution order/reporting, not contract 1.0-rc3, phase
acceptance, API authorization, or permission for online/private/paid operations.
L1-L3 remain locally accepted. L4 is not accepted; L5 is not complete.
The running browser is NOT evidence of a usable online AI editing loop.

## Checkpoint Closed

`0351e32` closes the bounded physical-capacity repair: count retained allocated
candidate/staging bytes, block unknown ownership and decoder scratch, retain
unexpected queued staging, and never delete unknown data to satisfy a quota.

Final affected tests: 41 passed in 70.37s. Candidate/lifecycle/runner regression:
242 passed in 355.95s before the final source-scratch addition. Compilation and
whitespace checks passed. Independent scoped review closed its source-scratch
finding and found no further P1/P2; it did not rerun tests. Detailed commands
and limitations are in `VIDEO-WORKBENCH-W3-2-L4-ACCEPTANCE.md`.

Do not reopen this bounded repair for generic hardening without a reproducible
contract violation. Broader integrated verification remains necessary.

## Capability Audit

VERIFIED below means local source/test evidence, not online model qualification.
Test presence is not a new execution result. Missing evidence is not itself
proof that implementation is broken.

| User-acceptable capability | Current evidence | Remaining required work |
| --- | --- | --- |
| Save an edit instruction and review its target description | L2 accepted; immutable instructions, separate analysis/edit plans and consent | Reuse existing behavior in one integrated L5 journey; no redesign |
| Submit once and understand cancellation/interruption | L3 accepted; callback counters, uncertainty, consent binding, source leases | Include real process restart and no-resubmission assertions in the L5 journey |
| Obtain a private candidate without publishing it to the library | Real synthetic H.264 and silent VP9 qualification; mismatch/invalid-byte tests | Close declared codec gap below; integrate privacy/ordinary-access negative tests |
| Preserve original media and adopt an edit as a new project | Full-clip fork, replay after source/destination saves, tamper checks implemented/tested | Add partial-selection prefix/candidate/suffix, 20-clip overflow, other clips/audio/ref preservation and missing unrelated asset cases |
| Prevent unauthorized candidate use | Owner checks, private claim isolation, digest/manifest/identity checks exist | Direct wrong-owner preview/accept/discard, ordinary-save/export denial before acceptance, accepted reuse/export and prepared-destination write-block tests |
| Recover acceptance without duplicate projects | Missing/exact/conflicting destination, same-process new-service startup, transient timeout and publication-error tests exist | Complete prepared-commit/final-receipt uncertainty and missing/corrupt completed destination coverage; integrated process restart |
| Enforce the declared audio behavior | Short synthetic AAC preserve/generated success, changed-audio refusal and schema-1 refusal; pure sample-window tests | Native delayed/gapped/overlapping and sample-boundary cases; long source with short selection; WebM audio. Audio strategy proposal precedes changes |
| Finish with trustworthy local acceptance | Multiple scoped runs, scoped independent reviews | Exact-source integrated privacy/fault evidence, final L4 review and one frozen-source full-repository run; no new public routes in L5 |

### Confirmed Implementation Gap: Candidate Codec Admission

Contract section 8 permits candidate WebM VP8/VP9 and null/Opus/Vorbis audio.
`ai/candidates.py::_complete_edit` calls existing `media.probe`; candidate
publication/readback also goes through existing manifest validation.
`media/ingest.py::_codec_matches` currently admits only silent VP9 WebM.

A read-only local call at this checkpoint returned:

```text
VP8 silent: False
VP9 Opus: False
VP9 silent: True
```

This is a deterministic admission-gap check, not a native WebM-audio test.
Required repair: a trusted candidate-specific admission path at probe AND
readback, preserving all ownership/decode checks and legacy import restrictions.
Do not add a browser-supplied bypass or globally loosen `_VIDEO_CODECS`.
Because the frozen contract includes these combinations, silently postponing
them while claiming L4 acceptance is not an option.

### Audio Risk Requiring A Bounded Proposal

`_audio_frames` currently probes all source audio frames into a bounded 4 MiB
JSON output; `_audio_facts` selects PCM through native sample indices.
The output and deadline are bounded, but the scan is not limited to the selected
source interval. Long-source behavior is therefore a verified implementation
characteristic and an UNVERIFIED compatibility risk, not a measured universal
failure. The 120-second selection limit must not become a source import limit.

Recommended proposal for the next audio packet:

- Keep `silent`, `use_generated`, and `preserve_source` semantics unchanged.
- Keep explicit generated-audio consent, schema-2 conversion, shared video/audio
  origin, exact native sample boundaries and canonical PCM equality.
- First construct finite native cases for covered/uncovered delayed audio,
  gap/overlap, half-sample boundaries and a >120-second source with a short
  nonzero selection. Use synthetic inputs only.
- Propose bounded selected-window probing/decoding if those cases demonstrate
  that the current whole-source scan cannot satisfy the approved behavior.
  The proposal must show how exact timestamps/continuity remain proven.
- Add candidate-only Opus/Vorbis qualification with legacy-import regressions.
  A codec's timing/priming must be measured, never normalized implicitly.

No automatic mute, source-audio replacement/merge, time stretching, resampling,
gap filling, perceptual-equality fallback, or relaxed acceptance tolerance.
Those are policy/contract changes and need a separate explicit decision.
This audit implements none of these audio changes.

## Finite Delivery Packets

### R1: Complete Local Candidate Adoption

First next action: add the missing non-audio acceptance tests to
`tests/test_video_workbench_ai_candidates.py` using existing fixtures/services.
Cover the partial fork, populated-project retention, clip limit, all-assets
validation, private-access/owner checks and exact acceptance fault points above.
Fix production code only when a test or review identifies a contract violation.
Do not rebuild the timeline, introduce an abstraction, or change the schema.

Exit: each listed scenario has a reproducible pass or a concrete tracked
blocker. Then execute the bounded audio/codec packet after presenting its
implementation proposal. No reduced-audio contract is assumed approved.
All section-8/9 obligations must be resolved before L4 acceptance.

### R2: Prove The Local Prompt-To-Project Loop

Use one synthetic integration harness:
instruction -> reviewed plan -> operation-specific consent -> offline callback
-> qualified private candidate -> comparison metadata -> explicit accept into
one new project -> existing export path. Include the separate analysis/review
branch without making analysis mandatory for a manual instruction.

The callback returns synthetic output; this proves orchestration and safety,
NOT that a model followed the prompt. Candidate streaming/UI awaits A0/A1.

Use the same harness for a bounded set of real process-restart/fault cases:
uncertain submit cannot resubmit; prepared destination absent/exact/conflicting
has the contracted outcome; completed replay cannot create another project.
Verify original/project bytes, leases/claims and reservations, no network or
automatic publication/deletion, and no synthetic sensitive markers in ordinary
logs/status/errors. Preserve private records only where the contract allows.

Freeze production and test source, run affected L1-L4 suites and independent
review, then run the complete repository suite once for L5. If a real failure
requires a fix, rerun affected tests and obtain final-source full evidence;
never relabel an earlier-source run as final.

Exit: requirement-to-evidence checklist complete, no unresolved blocker,
L4/L5 acceptance documents updated. The API/online work is still not delivered.

### R3: Expose One Safe Prompt-Editing Workflow

After L5, present A0's authenticated API, consent/disclosure, error and candidate
streaming contract for approval. Preserve auth/ownership/CSRF/stream access.
No implementation before that gate.

Then follow existing A1 -> W3-3 -> W3-4 order:
approved API; one online provider whose official evidence explicitly supports
video input plus prompt-directed editing; offline adapter tests; one AI-first
UI flow. Provider qualification is still UNVERIFIED. Text-to-video success is
not video-editing evidence. Keep the provider-neutral core already implemented.

The first browser acceptance should let a user choose media, enter one edit,
review target/retained content and model parameters, consent, observe a task,
compare original/candidate, accept as a new version and export. Manual editing
is supporting functionality; it does not substitute for this flow.

### R4: One Authorized Online Editing Acceptance

W3-5 still needs explicit per-attempt model/input/privacy/possible-cost
authorization. Use one supported edit intent and bounded synthetic input.
Check actual requested change, subject/scene continuity, audio policy, usable
output, failure visibility and no duplicate paid submit.
An offline fixture or UI mock cannot close this gate.

## Defer Without Weakening Current Acceptance

- Additional providers and broad model/preset catalogs after the first qualified
  provider/edit loop; do not remove existing provider-neutral contracts.
- More timeline tools, transitions, effects, visual polish and alternate layouts.
- Automatic quarantine cleanup, recovery dashboards and quota visualizations.
- Advanced audio repair/mixing, retiming, normalization and perceptual scoring.
- New dependencies, multi-platform performance campaigns, release/client/image
  packaging and deployment; these are separate existing gates, not this repair.

Do NOT defer ownership/auth checks, explicit consent, uncertainty/no-resubmit,
private candidate isolation, source retention, safe file handling, or approved
codec/audio obligations under the label "enhancement."

## Reporting And Resume

Each update reports: capability -> acceptance scenario -> verified result ->
remaining blocker -> next smallest action. Test totals are supporting evidence.
Do not announce progress percentages without a fixed accepted denominator.

Keep one primary packet. Use coordinator plus bounded read-only review;
delegate test-only work only with disjoint ownership after the interface is
fixed. Do not add agents, documents, refactors or test matrices by default.
Already-closed checks are not reopened without evidence.

Resume from `0351e32` plus this audit documentation. Next implementation packet
is R1's non-audio candidate-adoption evidence; audio-policy/contract changes
remain proposal-first. No live provider, private upload, new public route,
dependency installation, production action, push or release is authorized.
Preserve the four untracked `tmp-debug-media*` directories.
