# WB-3 Readiness And Execution Queue

Date: 2026-09-21. Audit baseline: `eda96ea`.
Status: W3-1 LOCAL PASS; W3-2 L1-L5 visual-local PASS;
A1 offline API accepted. W3-3 PARTIAL; W3-4 G1 offline UI substage accepted:
U1-U3 browser/API evidence and frozen `7cabae1` full regression PASS.
W3-5 offline repair checkpoint accepted, NOT live acceptance.
WB-2 accepted locally at production `fd58b6e`; evidence/test checkpoint `3f3f8d0`.
Current C1/C2 offline increment: source `4587a05`, whole regression PASS
(3930 tests, one existing metadata warning, exit 0); see
`VIDEO-WORKBENCH-W3-3-C12-EVIDENCE.md`. This does not promote W3-3 to accepted.

## Phase Objective

Deliver prompt-directed source-video editing: six presets/free instruction,
optional separately consented understanding, reviewed target description,
provider-specific preflight, one confirmed edit, playable candidates and
explicit source/candidate comparison/acceptance. Existing manual editing is
auxiliary; do not expand it to avoid the AI workflow.

## Ordered Packets

| Packet | Deliverable | Start gate | Completion evidence |
| --- | --- | --- | --- |
| W3-0 | Resolve exact types/consent/recovery decisions in bounded proposals | WB-2 local acceptance | Reviewed decision documents and explicit approval |
| W3-1 | COMPLETE locally: provider-neutral validation, six presets/free edit, two fake protocols | Approved 2026-09-19 | 3033 full-suite tests; 311 focused; independent review; no claim of real AI |
| W3-2 | Durable private intent, separate understanding/edit plans, consent and task/candidate lifecycle | Exact protocol proposal reviewed and approved | Revision/restart/unknown-submit/candidate fault tests |
| W3-2 API gate | Authenticated AI routes, review/error DTOs and candidate streaming | Local W3-2 accepted; separate route proposal approved | Owner/auth/CSRF and synthetic API journeys |
| W3-3 | First operation-qualified real adapter implementation | Current official source review, exact profile fixtures, W3-2 stable | Offline request/response/security tests; remains non-live-qualified |
| W3-4 | AI-first UI target review, parameters, progress and candidate comparison | G1 approved; W3-3 remains PARTIAL for online qualification | Offline UI substage accepted; real local browser/API flows; fake model results labelled |
| W3-5 | Bounded authorized live edit and quality evaluation | Explicit input/model/privacy/possible-cost consent per attempt | Locally playable candidate, requested-change/collateral/motion/audio observations and user acceptance |

Do not skip an earlier unresolved acceptance criterion to work on a later
packet. W3-5 cannot run unattended without the specific authorization.
One successful trial cannot verify all six presets or every provider profile.

## Agent Cooperation

- Coordinator: phase gates, shared contracts/routes/auth/storage, integration,
  tests/evidence, document alignment and local commits.
- Bounded implementer: only after ready interfaces and an explicit owned-file
  packet; one test/adapter role at first. Add a UI role only when disjoint
  routes/types are frozen. Maximum two implementers, no autonomous agent tree.
- Independent reviewer: no implementation edits; checks privacy, no duplicate
  billable submission, capability honesty, regression and exact evidence.
- Human: new contracts/storage versions, actual upload/cost, new dependencies/
  licenses, production operations and every Git push/release.

## Current Decision And Queue

USER-CONFIRMED: `eda96ea` is an accepted W3-5 offline repair checkpoint only.
The production gate still requires W3-3 qualification; approved G1 separates
offline UI implementation. See [entry audit and approved G1](VIDEO-WORKBENCH-W3-4-ENTRY-AUDIT.md);
it classifies necessary code work, external evidence and deferred enhancements.
**G1 USER-APPROVED 2026-09-21:** Offline UI U1-U3 may proceed independently;
the W3-3 production qualification and W3-5 live gates remain unchanged.

| Order | Work | Current state / next exit |
| --- | --- | --- |
| Q0 | Align knowledge base, code/API/browser/live evidence and stage prerequisites | Original documentation gate complete; current C1/C2 increment recorded separately |
| Q1 | Human decision on G1: separate W3-4 offline UI acceptance from W3-3 online-adapter qualification | USER-APPROVED 2026-09-21; U1-U3 authorized |
| Q2 / U1 | Saved source/interval, six presets/free prompt, manual target/changes/preserve using existing instructions API | Implemented `3c84b4a`; browser/API evidence in offline acceptance |
| Q3 / U2 | Profile discovery, target review, preflight and explicit consent/task views | Implemented `2fe655e`; default unavailable; fixture browser flow only |
| Q4 / U3 | Private source/candidate comparison, explicit accept-as-new-project or discard, refresh/unknown-submit recovery | Implemented `ddeaef9`; targeted browser tests passed |
| Q5 | Freeze U1-U3 code, separate review, full-repository regression and browser acceptance record | Offline PASS: frozen `7cabae1`, 3920 passed, 1 metadata warning, exit 0; author self-review, NOT second-reviewer audit; see offline acceptance |
| Separate W3-3 gap | Source bytes/reviewed text to authorized context binding; exact profile/wire/output evidence | C1 offline checks added; subranges fail closed until media packaging is qualified; external protocol/output qualification still blocks eligibility |
| Separate understanding gap | Real video_understand adapter and capability/evidence qualification | UA-1 REST frozen `af70747` passed offline; UA-2a-d now approved for restricted offline admission, combined 552/final focused 50 passed, frozen regression pending; NOT live compatibility or real understanding acceptance; UA-3/live requests NOT approved |
| W3-5 live gate | Verified cost evidence and fresh explicit request authorization, exact live checklist | BLOCKED; no real/paid request, no billing-system scope |

G1 was approved and Q2-Q5 are complete for offline UI only.
Approval/acceptance of G1 never changes W3-3 to accepted.

Proposal-review checkpoint `46de5c4` (parent `be3d766`, source `4587a05`):
[understanding proposal revision 0.2](VIDEO-WORKBENCH-W3-3-UNDERSTANDING-ADAPTER-PROPOSAL.md).
Official documentation identifies `gemini-3.8-flash` with Interactions inline
video and structured-text examples, not an edit-interface substitute.
Existing analysis/consent/history/accept storage is reusable, but fixture-only
admission and execution labels require the separately proposed UA-2 before live
use. The initial narrow scope rejects subranges, audio and references; it does
not secretly upload an entire long source. No implementation or tests in this
proposal packet. UA-1 is now USER-APPROVED; follow its
[offline implementation evidence](VIDEO-WORKBENCH-UA1-OFFLINE-EVIDENCE.md).
Do not repeat approval. Live wire/quality/account/cost evidence and source-range
preparation remain separate blockers; UA-2/UA-3 are not approved.

W3-2 visual-local acceptance and the authenticated
[A1 API](VIDEO-WORKBENCH-W3-2-API-PROPOSAL.md) remain reusable foundations.
No repeat rebuild/requalification of those accepted engines is scheduled.
Historical complete regression evidence stays in the
[freeze ledger](VIDEO-WORKBENCH-A1-FREEZE-REVIEW.md), not a UI delivery claim.

## Evidence By User Capability

| User capability | Code / offline validation | Browser acceptance | Real model |
| --- | --- | --- | --- |
| Import/library, select source range, save/export | WB-1/WB-2 accepted | Prior local browser acceptance | Not AI evidence |
| Six presets/free intent, manual target and change/preserve validation | Implemented and locally tested | Real loopback browser save/restore | NOT RUN |
| Analysis/edit review and private lifecycle | API + isolated fixture journey | Isolated fixture browser flow passed; default unavailable | Real understanding adapter missing |
| Private candidate preview/accept/discard | Implemented, HTTP tested; original retained | Browser comparison/adoption/discard passed using synthetic output | No generated candidate qualified |
| Controlled Omni upload/result/cleanup | `eda96ea` offline-tested only | No default transport UI | BLOCKED |

Current default browser users still cannot execute the AI-edit closed loop.
The offline browser flow is now tested separately; neither API nor browser
fixtures prove online model ability. See `VIDEO-WORKBENCH-W3-4-OFFLINE-ACCEPTANCE.md`.
Default registries and dispatch remain empty/unavailable. Manual provenance
cannot be shown as AI understanding; a simulated result is never default data.

The user approved the
[W3-3 provider qualification proposal](VIDEO-WORKBENCH-W3-3-PROVIDER-QUALIFICATION.md)
for one source-video visual-edit adapter. Do not repeat that approval request.
C1's offline transport boundary now consumes only a server-owned source
resolver and the runner's reviewed context; it rejects caller-supplied bytes,
stale intervals, mismatched compiled instructions and missing idempotency
context before upload. Without a selected-range packager, the transport rejects
subranges instead of uploading content outside consent; only the whole short
fixture is covered by the positive transport test. This is not live wire qualification.
Propose any necessary contract
changes before implementing them. No online activity, extra audio processing
or public exposure is authorized. W3-4 offline full-regression acceptance is
complete; W3-5 live verification remains undelivered. C2 now records the
official model identity and documented Files/Interactions shape, while
undocumented lifecycle, account/region, output, pricing and retention behavior
remains blocked. UA-1's approved
[REST protocol follow-up](VIDEO-WORKBENCH-UA1-REST-PROTOCOL-EVIDENCE.md) now has
official evidence and a narrow parser; its frozen `af70747` regression passed.
That offline packet is closed. UA-2a-d was separately approved for restricted
offline implementation on 2026-09-22; its current evidence/recovery is in
`VIDEO-WORKBENCH-UA2-OFFLINE-EVIDENCE.md`. This grants no real execution.
Do not rerun the completed UA-1 regression as a separate task.
This does not repeat the offline UI or earlier source's regression. External W3-3
qualification remains separately blocked and is not bypassed by that approval.

No new dependencies, DTOs or lifecycle variants are assumed by Q2-Q5. New
contracts/dependencies require their own proposal. Cost attestations are not
billing guarantees. Private uploads, real/paid requests, default Provider
activation, automatic retry/model switch, audio expansion and push/release
remain forbidden.

## Required Alignment At Each Exit

Record separately: researched, proposed, implemented, fixture-tested,
browser-tested and live-qualified. Preserve the pinned
[Omni mapping](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md).
All six families need visible intent and per-profile qualification; research
quality scores do not become product success rates. Do not copy local diffusion
parameters, weights, code or media. Google generation success is not source-video
editing evidence, and understanding support is not editing support.

## Unattended Boundary

After approval, local code/tests/review/commits in the owned packet can continue
without routine confirmations. Stop the dependent action at any new contract,
private data, cost, production, dependency/license or release boundary. Preserve
failed evidence and report exact state, not repeated unverified status.
No cron/heartbeat or promise of background execution is created by this plan.

WB-3 completion remains unproven until the full objective and live gate pass.
W3-1 completion alone is not a new definition of whole-phase success.
