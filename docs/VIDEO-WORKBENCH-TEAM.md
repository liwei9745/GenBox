# Video Workbench Agent Collaboration Protocol

Date: 2026-09-20. Revision: 1.0.
Status: **WB-2/W3-1 local scope accepted; W3-2 approved, L1 in progress.**

The prior media/candidate checkpoints were coordinator-only. Following user
approval to continue the recommended next stage, W1-3 uses a project-storage
Agent plus coordinator, with independent scoped review after integration.
Shared wiring stays coordinator-owned. Full W1-5 review is not implied.

## Current Collaboration Decision

Current: [WB-2 local acceptance](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md) is complete.
Coordinator owns shared contracts, schemas/routes, authoritative documents,
evidence and local commits. W3-1 was explicitly approved on 2026-09-19.
Coordinator owns `video_workbench/ai/` and docs; one bounded implementer owns
`tests/test_video_workbench_ai_contracts.py` and test-only adapter fixtures.
The independent reviewer closed the W3-1 findings; 311 focused tests and final
3033-test full regression passed. The bounded test assignment is complete.
W3-2 1.0-rc3 and L1-L5 were approved on 2026-09-20. Later API/online
contracts remain gated. W3-1 implementation packets
are closed. Current preparation uses coordinator-owned contract/docs, the
existing read-only storage mapper, and the existing independent reviewer.
The [W3-2 execution packet](VIDEO-WORKBENCH-W3-2-EXECUTION.md) assigns
coordinator-owned production/shared wiring and one bounded test implementer
after exact approval; that approval is now recorded and L1 test work dispatched.
The [consolidated proposal](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md) contains the
interfaces, ownership, safety boundaries and local L1-L5 exit criteria.
The reviewer rechecked backend/UI fixes and the final acceptance-test gaps;
coordinator ran 2720 full-suite tests plus two later supplement cases.
The [cross-phase review](VIDEO-WORKBENCH-CROSS-PHASE-REVIEW.md) and
[approved WB-2 extension](VIDEO-WORKBENCH-W2-CONTRACT-PROPOSAL.md) separate
WB-2 authorization from still-pending WB-3 contract decisions.
At most two implementers may work in disjoint timeline/UI
and render/test packets; coordinator serializes schemas/routes and integration.
WB-3 workers remain dependent on their own contract review and user approval.
Current ownership and gates are explicit in
[WB-3 readiness](VIDEO-WORKBENCH-WB3-READINESS.md) and
[W3-1 proposal](VIDEO-WORKBENCH-W3-1-CONTRACT-PROPOSAL.md).

Historical W1-5 arrangement:

W1-5: reuse the independent reviewer for read-only integrated checks; coordinator
owns fixes, performance measurements, regressions and evidence. No new agent
tree, parallel implementers, online adapters or release work. Review finding:
terminal-before-cleanup task projection; fix and recheck tracked in
`VIDEO-WORKBENCH-W1-5-INTEGRATION.md`.

The user approved continuing the next development stage. W1-3 is preserved at
`f057e47`. W1-4 has disjoint ownership in `VIDEO-WORKBENCH-W1-4-UI.md`:
one UI implementer owns isolated `workbench.js`/`workbench.css`; coordinator
owns shared navigation, real synthetic-backend browser tests, lab server and
documents. A separate scoped reviewer reads the stable result. No AI work.

W1-4 recovery checkpoint: coordinator closed the scoped review findings,
verified four populated browser viewports, and obtained `2254 passed` in the
whole-repository run. User then requested no key login in the isolated local
lab; that opt-in delta has a clean scoped review and separate regression.
This does not authorize production auth changes, WB-2, online models or release.

After the media handoff is ready, the recommended bounded arrangement is:

1. Coordinator: shared interfaces, authoritative documents, integration and
   scoped Git preservation.
2. Project-storage implementer: W1-3 `video_workbench/projects/` and its tests,
   consuming stable asset IDs without changing media admission.
3. UI implementer: W1-4 isolated JS/CSS and browser tests, only after project
   routes are frozen/available. Never invent working backend behavior.
4. Independent reviewer: read-only review of a stable integrated commit;
   verify actual code/tests, not just worker reports.

Project and UI implementation are dependency-ordered; project APIs are now
available for UI integration. Disjoint test/UX work can overlap only with explicit task
packets and delegation authorization. Maximum simultaneous implementers remains
two, with shared-entry changes serialized. AI adapters stay deferred to WB-3.
The project implementer and a separate read-only reviewer were dispatched for
W1-3. The implementer stayed within storage/unit-test ownership; coordinator
owned shared wiring and API/process tests. The reviewer found no actionable
issues in the final scope and independently ran 154 project/contract tests.
Evidence and limits are in `VIDEO-WORKBENCH-W1-3-PROJECTS.md`. This does not
replace full W1-5 integrated acceptance.

## Operating Model

### Phase Alignment Packet (2026-09-19)

At phase entry and exit the coordinator attaches an
[Omni-Video alignment record](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) containing:
source SHA/PDF hash, relevant VW/VA IDs, paper evidence, proposed behavior,
implemented paths, test commands/results, live qualification and remaining
gaps. The reviewer checks these against code, not a role's self-report.

WB-2 stays an auxiliary media preparation/delivery layer. WB-3 packets must
separate understanding/intent from editing/transport, define shared versioned
contracts first, and cover consent and quality evidence for both. No agent
may infer a capability from the word Omni or turn a paper benchmark into an
acceptance result. This packet rule does not authorize new agent dispatch,
advance a phase, alter frozen DTOs or waive paid-call confirmation.

### Coordination Boundary

One coordinator owns the primary objective. GSD supplies the phase/plan/verify
structure; selectively adapted Agency role descriptions supply expertise.
Borrow specification traceability and independent review practices without
installing competing autonomous controllers.

This governs agents developing GenBox, not a multi-agent runtime in the product.
Follow runtime and user rules for delegation. A role roster is not permission
to spawn agents. Planning this strategy does not execute it.

The bounded unattended rules are normative in
[VIDEO-WORKBENCH-AUTONOMOUS-EXECUTION.md](VIDEO-WORKBENCH-AUTONOMOUS-EXECUTION.md).
They allow low-risk local work to continue, but never grant permission for
production/VPS changes, paid Provider calls, destructive media operations,
contract changes or release publication.

## Sources And Tool Policy

VERIFIED by repository reads on 2026-09-18:

- Agency Agents `msitarzewski/agency-agents`, observed HEAD `ad9264e309bd5e5422c04784372d7841b1e5d604`:
  README, `engineering/engineering-multi-agent-systems-architect.md` and
  `testing/testing-reality-checker.md`.
- GSD old `gsd-build/get-shit-done` README points to `open-gsd/gsd-core`;
  observed new HEAD `c9a5cc3e1288b432305aa8eea881fa2eab883083`.
  Read README and existing-codebase onboarding tutorial.
- `github/spec-kit` README: specification/plan/task traceability.
- `bmad-code-org/BMAD-METHOD` README: product/architecture/UX/development roles.
- `obra/superpowers` README and subagent-development skill: scoped implementation,
  task review and final integrated review.

These are observed documentation, not tested effectiveness or automatic
endorsement of every rule. Do not copy stack-specific commands, arbitrary QA
scores, permissive cleanup or mandatory retry behavior into this project.
Source prompts never override GenBox security, authorization or truth rules.

Before using GSD, record installed version and applicable local modifications.
Pin the chosen version; do not auto-upgrade or overwrite global/local skills.
GSD-generated task artifacts must cite authoritative docs and their revisions.
Do not treat historical `.planning/` notes as current acceptance evidence.

## Roles And Ownership

Proposed module paths below are allocations, not claims that files exist.
Freeze actual paths in W0.5 after code mapping.

| Role | Responsibility | Allowed ownership | Must not do |
| --- | --- | --- | --- |
| Coordinator/integrator | Scope, contracts, task ledger, shared wiring, integration | Master docs, topic contracts, shared `main.py`/HTML/router/build entry points | Invent acceptance or enlarge scope silently |
| Product/UX specialist | Journeys, state matrix, accessibility and layout review | UX draft and approved mockup artifacts | Promise unverified model features |
| Media engineer | Import/probe/proxy, timeline validation, local render | Proposed `video_workbench/assets*`, `projects*`, `render*` and matching tests | Change provider transport or delete source media |
| Frontend implementer | Workbench UI and browser behavior | Proposed isolated workbench JS/CSS and UI tests | Independently change shared API/schema or global styles |
| AI adapter specialist | Capability registry, canonical intents and qualified adapters | Proposed `video_workbench/adapters/`, edit jobs and matching tests | Rewrite existing generation protocols or trigger paid calls |
| Independent reviewer | Contract/security review, regression, actual workflow proof | Read-only code; assigned review report | Approve solely from implementer's summary |

Default execution: coordinator plus at most two implementers; reviewer runs at a
stable integration checkpoint. UX/research roles are activated when useful, not
kept as permanent parallel workers. Small coupled fixes run in one agent.
The current runtime limit always takes precedence over this suggested budget.

## Task Packet

Every dispatch must provide:

```text
task_id / phase / VW requirements / VA acceptance cases
objective and explicitly excluded scope
baseline commit + assigned absolute workspace path
authoritative document revisions and necessary source files
dependencies and input/output schemas
owned files and shared files that must not be edited
allowed tools/side effects; paid/network/media disclosure restrictions
commands to run; fixtures; expected evidence
time/token/tool budget if explicitly established
handoff destination and stop/escalation conditions
```

Send minimal sufficient context, not the entire conversation or private media.
Tell implementers they are not alone and must not revert others' changes.
Shared files require coordinator handoff, not competing edits.

## Workspace And Integration Rules

- A spawned agent shares the checkout unless isolation is explicitly established.
  Never claim that starting an agent automatically creates a worktree.
- For isolated implementation, coordinator verifies actual worktree/branch,
  baseline and ownership before dispatch. Branch names use `codex/`.
- In a shared checkout, disjoint file ownership is mandatory; serialize shared
  changes. No agent runs broad Git staging, resets or cleanup.
- Use explicit file lists when committing. A worker must not commit another
  worker's incomplete changes. In shared workspaces the coordinator owns commits.
- For separate branches, integrate approved commits serially; never merge runtime
  files, credentials, screenshots of private data or unrelated changes.
- Re-run interface and workflow tests after integration, even if both branches
  passed independently. Worktree isolation does not resolve schema conflicts.
- Coordinator alone updates authoritative progress and performs approved release
  actions. Workers report findings rather than independently publishing.

## Lifecycle And Handoff

Task states: planned -> ready -> running -> review -> integrated -> accepted.
blocked and needs_revision are explicit alternatives, not hidden success.
Only dispatch ready tasks with satisfied dependencies.

Worker handoff includes task ID, baseline/current commit or diff, changed files,
commands/results, contract deviations, unverified behavior, blockers and next
action. Reviewer checks actual source/tests, not just the report.

The phase ledger in PLAN is the current summary. Detailed execution evidence can
live in one assigned phase report; do not create rival status documents.
After interruption, compare ledger with Git and evidence before redispatching.
Missing evidence means unverified, not automatically failed or accepted.

## Review And Escalation

Review specification compliance first, then correctness, security, UX and
integration. Reviewer should not be the implementation author; if independent
review is unavailable, mark self-review explicitly and retain that release gate.

After two unsuccessful revision cycles on the same issue, coordinator revisits
the contract/task decomposition. Do not waive data-loss, auth, duplicate-billing
or broken-output defects to meet a retry cap. Escalate material scope, privacy,
paid usage, destructive actions and external publication to the user.

No automatic agent-to-agent spawning tree, unlimited debate loop, unsolicited
background automation or repeat paid generation. A blocked agent returns bounded
evidence and a precise dependency rather than waiting silently.

## Frozen WB-1 Ownership Packets

The following ownership is frozen for the next phase. These are task packets,
not evidence that implementation has started:

| Packet | Primary owner | Owned paths (once created) | Review boundary |
| --- | --- | --- | --- |
| WB1-MEDIA | Media engineer | `video_workbench/media/`, probe/proxy/render tests | Coordinator reviews limits and worker invocation |
| WB1-PROJECT | Coordinator + project-storage implementer | `video_workbench/projects/`, schema/revision tests | Independent reviewer checks conflict/restart behavior |
| WB1-UI | Frontend implementer | isolated workbench JS/CSS and browser tests | UX specialist checks four viewports and keyboard path |
| WB1-REVIEW | Independent reviewer | read-only review report and evidence ledger | No implementation edits or release actions |

The AI adapter specialist is **not** assigned to WB-1 implementation. That role
activates in WB-3 for the frozen provider contract, fake adapter A/B tests and
the separately authorized live edit gate. The coordinator serializes shared
`main.py`, `static/index.html`, global styles, authoritative docs and any
release files. No packet may broaden the frozen scope or add a provider-specific
shortcut.

No multi-agent installation is needed merely to execute this plan. Each future
dispatch must use the task-packet fields above and the accepted contract
revision from WB-0.

The detailed wave order, dependencies, exit evidence and stop conditions are
defined in [VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md](VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md).
W1-0/W1-1 evidence has been recorded in
[VIDEO-WORKBENCH-WB1-FIXTURES.md](VIDEO-WORKBENCH-WB1-FIXTURES.md). The
`WB1-MEDIA` and `WB1-PROJECT` packets may now change from `planned` to `ready`;
`WB1-UI` remains dependent on stable route DTOs and fixture-server behavior.

## Unattended Execution State

The coordinator may continue `ready -> running -> review` for bounded local
tasks without asking for a turn-by-turn confirmation. The coordinator must
pause at the gates listed in the autonomous execution protocol and record the
exact recovery command. “Unattended” means bounded continuation within the
current authorized workspace; it is not a background process or permission to
publish, deploy or spend money.
