# WB-3 Readiness And Execution Queue

Date: 2026-09-20. Status: W3-1 LOCAL PASS; W3-2 approved, L1 in progress.
WB-2 accepted locally at production `fd58b6e`; evidence/test checkpoint `3f3f8d0`.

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
| W3-4 | AI-first UI target review, parameters, progress and candidate comparison | W3-2 API gate implemented and reviewed W3-3 boundary | Real local browser/API flows; fake model results labelled |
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

Current action: implement the user-approved, independently reviewed contract
[revision 1.0-rc3](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md) and
[execution packet](VIDEO-WORKBENCH-W3-2-EXECUTION.md)
following
[W3-1 local acceptance](VIDEO-WORKBENCH-W3-1-ACCEPTANCE.md).
Coordinator/test implementer/independent reviewer completed the bounded W3-1
packet. User confirmation on 2026-09-20 approves the exact W3-2 contract
1.0-rc3 and local L1-L5 packet. No online activity is authorized.
Historical revision 0.2 was not approval-ready. The consolidated proposal
resolves D1-D8 and incorporates subsequent independent-review findings.
Final rc3 scoped review found no remaining P1/P2 blockers; runtime tests and
implementation are not claimed by that documentation review.
No new public routes are introduced in the local packet. It explicitly
proposes a separate candidate origin/claim and project-admission boundary,
including an additive accepted-asset origin view, subject to exact approval.
L1-L5 are one bounded local implementation authorization, not repeated gates.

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
