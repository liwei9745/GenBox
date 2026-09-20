# W3-2 Execution And Agent Strategy

Date: 2026-09-20. Status: L1-L3 locally accepted; L4/L5 visual-local PASS
under approved C1/C2/C3 (additional audio qualification deferred).
Normative packet: [contract 1.0-rc3](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md).
This is a bounded development plan, not a scheduled/background automation.

## Primary Objective

Deliver the locally restart-safe instruction -> separate analysis/edit
consent -> simulated task -> private candidate -> comparison data ->
accept-as-new-project/discard chain. Preserve source projects/media and make
unknown outcomes explicit. Then qualify a real adapter and expose an AI-first
interface through separately approved gates. Do not add manual timeline
features as a substitute for prompt-directed AI editing.

Current accepted checkpoint: W3-1 source `128fec6`; acceptance records
3033 whole-repository tests and 311 focused tests. These are historical
verified runs, not results from this documentation turn.

## Ordered Work

| Wave | Owned deliverable | Entry / completion |
| --- | --- | --- |
| C0 | Resolve D1-D8, independent review, one exact approval packet | Current work; no runtime changes until reviewed contract approved |
| L1 | Strict records, digests, output policy types, companion snapshot | Approved contract; byte-limit/canonical/corruption/owner/CAS tests |
| L2 | Instruction, analysis review, plans, atomic consent/submit | L1 stable; every binding-change and replay test |
| L3 | Fake sync/async runner, cancellation, crash recovery | L2 stable; every upload/POST boundary and terminal restart test |
| L4 | Candidate decode/admission/claim and populated-fork acceptance | L3 stable; real synthetic media, no fixture metadata shortcuts |
| L5 | Integrated local restart/fault/privacy/full regression review | L1-L4 stable; independent review and exact-source evidence |
| A0 | Authenticated API/response/streaming proposal and approval | L5 accepted; routes must not be invented by UI workers |
| A1 | Approved API implementation plus auth/cross-owner/CSRF tests | A0 approved; synthetic local API journeys pass |
| W3-3 | Official-source-qualified provider-specific adapter, offline tests | Local core/API stable; current docs, supported operation and limits checked |
| W3-4 | AI-first review, parameters, progress, comparison and acceptance UI | Approved API plus adapter boundary; browser acceptance without paid calls |
| W3-5 | Bounded live editing and visual/temporal/audio evaluation | Per-attempt model/input/privacy/possible-cost authorization |

L1-L5 are one approved local implementation packet, not five routine human
approval gates. A0, real provider contract changes, private uploads/cost,
dependencies, production and release remain separate gates.
No capability is live-qualified from fixtures or a successful generation call.

## Ownership And Handoff

Use the existing coordinator, one bounded test implementer, and an independent
read-only reviewer. No permanent specialist swarm or autonomous agent trees.
Two roles may run concurrently only on disjoint owned files after shared
interfaces are ready. The coordinator alone changes shared production wiring.

| Role | Ownership |
| --- | --- |
| Coordinator | Proposed `video_workbench/ai/{records,store,lifecycle,candidates}.py`; existing AI shared validators; `assets.py`, `projects/store.py`, media manifest admission/runtime recovery wiring; authoritative docs and integration |
| Test implementer | Proposed `tests/test_video_workbench_ai_{records,lifecycle,candidates}.py` and assigned test-only fixture helpers; no production edits |
| Independent reviewer | Read-only stable code/contract/evidence; no implementation fixes or self-approval |

Proposed paths are allocations, not existing files. Before implementation
dispatch, publish exact interfaces/fixtures and a short task card containing
objective, owned paths, inputs, acceptance commands, exclusions and expected
handoff. Workers are not alone in the tree; never revert others' changes.
New shared-contract discoveries go back to the coordinator.

Task flow: assigned -> in progress -> review -> fixed/reviewed -> verified.
A worker saying "done" is not acceptance. Handoff includes changed paths,
commands/results, unrun cases, unresolved risks and exact next action.
Test-only progress may overlap production work only after interfaces freeze;
integrated fixtures must exercise real storage/decoder/project behavior.

## Required Evidence Matrix

| Area | Mandatory negative and positive cases |
| --- | --- |
| Records | Unknown/duplicate keys; booleans vs integers; number spellings; null vs missing; Unicode; 64 KiB boundary descriptors/intents; nested references vs derived disclosure hashes; aggregate limits |
| Ownership | Wrong owner; second OS writer; forged ready manifest/claim; legacy export/import claims unchanged; confinement/link swapping |
| Analysis | Separate consent; input R to output R+1; replay; stale input/profile/source; medium/high ambiguity; manual override removes provenance |
| Consent | Independently mutate every plan binding including full profile and endpoint; expiry; concurrent double click; failed/uncertain commit invokes zero callbacks |
| Task | Fake sync and async; callback counters prove no resubmit; none/inline/separate transport; every upload/POST crash point; expiry or stale binding between upload and POST; cancel races; lost handle; terminal immutability |
| Output | Actual synthetic MP4/WebM decode; codec/FPS/canvas/audio mismatch; oversize; short/long duration; canonical PCM/sample alignment; source audio offset/gap negative fixture; unknown/fixed/parameterized output rules |
| Candidate | Independent preview vs reference admission; ordinary save/export cannot bypass acceptance; accepted reuse; original retention; populated fork; subclip/count limits; all-assets validation; unrelated source edits conflict |
| Allocation | Metadata bytes/slots exhausted by unrelated writes while callback outstanding still allow result/cancel/unknown settlement; issued-identity/publication/quota crash points; no invalid Candidate on decode failure; corrupt accounting fails closed; quarantines remain counted |
| Acceptance | Crash before/after intent/project/receipt writes; same destination on replay; missing/different destination; precommit/postcommit fsync; recovery before ordinary project writes |
| Privacy | No text/digests/provider replies/URLs/handles in logs or public projections; no network; no implicit publication/deletion |
| Regression | Existing W3-1, imports, project v1/v2, exports, auth and complete repository suite at frozen source |

Verification commands are existing repository Python/pytest commands, starting
with the owned focused suites. Final baseline:
`python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning`.
Record working directory, commit/content identity, exact command, counts,
duration and exclusions. If source changes during a run, rerun affected tests
and state the limitation; do not call it frozen-source evidence.

## Unattended Rules And Resume

After exact approval, continue L1-L5 local implementation/test/fix/review and
scoped commits without routine confirmation. Stop the dependent action for
a new contract/schema, real/private data transfer, uncertain paid submission,
dependency/license install, production action or push/release.
Do not bypass a failed wave by starting a later one.

At each wave exit update STATUS with actual evidence, remaining blockers and
next owned packet. Preserve four existing untracked `tmp-debug-media*`
directories; never stage them. Use `GenBox-wb1-20260918` on
`codex/wb1-baseline-20260918`, not the ambient release checkout.
No service restart is needed for this preparation. No scheduler is created.

Current resume action (2026-09-20): visual-local L4/L5 accepted under approved
C1/C2/C3. Final frozen `447a39b` passed **3662 tests in 1542.44s**, no skips.
Read `VIDEO-WORKBENCH-W3-2-L5-ACCEPTANCE.md` before further work. Do not repeat
accepted VP8, long-source, trimmed/export or process/privacy work without a
demonstrated regression. Next is A0 proposal preparation and user approval,
not route implementation. Additional audio qualification remains deferred,
not passed; no composition or strict preserve_source/timing change.
The online adapter, AI-first UI and real editing are not delivered.

The A0 route gate is now drafted in
`VIDEO-WORKBENCH-W3-2-API-PROPOSAL.md` revision 0.1. It is explicitly
PROPOSED, not approved: do not implement routes or an executor until the user
approves clauses A1 (wire/auth/review), A2 (offline owned executor/recovery),
and A3 (candidate projection/streaming/adoption). The proposal does not alter
audio scope or strict `preserve_source`; it restricts the first API to
`audio_policy: "silent"` without adding audio composition. Independent review
must complete before asking for exact approval.
