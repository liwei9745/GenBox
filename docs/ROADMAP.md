# GenBox Extension And chatgpt2api Integration Roadmap

Status values are `Planned`, `In Progress`, `Blocked`, and `Complete`. A phase is
complete only when its acceptance criteria have recorded evidence. Code,
mock-based tests, UI, and live-environment verification are separate evidence.

## GenBox AI 视频导演工作台 Initiative

USER-CONFIRMED new direction on 2026-09-18; use separate WB phase IDs rather
than renumbering extension phases. WB-0, WB-1 and WB-2 local acceptance are
complete; W3-1 local foundations also passed. W3-2 local contract 1.0-rc3
and L1-L5 were approved on 2026-09-20. L1-L3 passed; L4/L5 now have
visual-local acceptance under approved C1/C2/C3, with additional audio
qualification deferred (not passed). Frozen `447a39b` passed 3662 tests.
API/online gates remain separate.
Existing extension and release obligations retain their recorded status.
On 2026-09-19 the product name and AI-first boundary were aligned with
[the Omni-Video knowledge base](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md). This does
not promote any provider to `verified` and does not bypass WB-1 evidence.

| Phase | Status | Gate |
| --- | --- | --- |
| WB-0: Scope, contracts and feasibility | **Complete (2026-09-18)** | W0.2-W0.5 evidence, frozen scope/contracts/limits/acceptance/ownership |
| WB-1: Assets and projects | Complete (2026-09-19, confirmed local scope) | W1-5 timings, independent review and 2273-test full regression; later-platform cases not claimed |
| WB-2: Basic editing and export | Complete (2026-09-19, bounded local scope) | Reviewed `fd58b6e`, 2720-test full regression plus 2 later acceptance tests; see final evidence ledger |
| WB-3: Online editing and provider extensions | In Progress (W3-2 visual-local and A1 offline API evidence accepted; 3701-test frozen regression passed) | Qualified adapter, candidate workflow and authorized live edit |
| WB-4: Integrated acceptance | Planned | Regression, independent review and packaged-runtime evidence |

Topic contracts: [PRD](VIDEO-WORKBENCH-PRD.md),
[core](VIDEO-WORKBENCH-CONTRACT.md),
[providers](VIDEO-WORKBENCH-PROVIDERS.md),
[AI](VIDEO-WORKBENCH-AI.md),
[acceptance](VIDEO-WORKBENCH-ACCEPTANCE.md),
[readiness review](VIDEO-WORKBENCH-READINESS.md).
Execution details and ownership: [plan](VIDEO-WORKBENCH-PLAN.md),
[team](VIDEO-WORKBENCH-TEAM.md), and the
[WB-1 implementation packet](VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md).
WB-0 completion was a documentation and preparation gate. WB-1 now has a
locally verified media-admission, authenticated import/library APIs and local
proxy/cancellation/recovery slices on its isolated branch.
[Diagnostics/catalogue/storage-fault evidence](VIDEO-WORKBENCH-W1-2-USABILITY.md)
and [media boundary/index evidence](VIDEO-WORKBENCH-W1-2-BOUNDARIES.md)
track the subsequent backend subgates. The candidate scope is now approved;
its additive API contract and [backend evidence](VIDEO-WORKBENCH-W1-2-PICKER.md)
track implementation separately from picker UI evidence. The confirmed WB-1
local scope now has W1-5 acceptance, performance measurements and independent
review. The [W1-3 project packet](VIDEO-WORKBENCH-W1-3-PROJECTS.md)
records locally verified project persistence without declaring the broader phase complete.
The [W1-4 UI packet](VIDEO-WORKBENCH-W1-4-UI.md) records actual synthetic-API
browser journeys, four responsive viewports, scoped review and 2254 passing
full-suite tests before the user-requested isolated DEV-no-login delta.
That delta passed 75 browser/lab/security checks before the final W1-5 run.
The [W1-5 packet](VIDEO-WORKBENCH-W1-5-INTEGRATION.md) owns current review,
cleanup-finalization regression and measured local-shell baseline. Timeline,
packaged-runtime and broader stress evidence remain separately identified.
The [W2-0 packet](VIDEO-WORKBENCH-W2-0-SEGMENTS.md) owns internal interval
math. [W2-1](VIDEO-WORKBENCH-W2-1-PROJECT-SEGMENTS.md) adds frozen video-clip
persistence and save-as preservation. W2-2 adds approved schema-2 mixed-media
persistence; [W2-3](VIDEO-WORKBENCH-W2-3-EDITOR-RENDER.md) adds auxiliary
editing and private local rendering. [W2-4](VIDEO-WORKBENCH-W2-4-EXPORT.md)
adds locally tested durable export jobs, derived claims and library publication.
Real user-facing export has [local acceptance](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md);
online editing is not delivered. W3-1 local foundation was approved on 2026-09-19;
W3-2 is approved for local implementation; later API/online contracts remain gated. See the
[cross-phase review](VIDEO-WORKBENCH-CROSS-PHASE-REVIEW.md) and user-approved
[WB-2 contract extension](VIDEO-WORKBENCH-W2-CONTRACT-PROPOSAL.md).

## Phase 0: Project Fact And Documentation Baseline

**Status:** Complete

**Topic contracts:** `AGENTS.md`, `docs/STATUS.md`

### Goal

Establish accurate sources of truth so development can continue across short AI
sessions without relying on chat history.

### Deliverables

- GenBox-specific `AGENTS.md`.
- Product, architecture, roadmap, status, decisions, lifecycle, and integration
  documents.
- Verified test baseline and explicit runtime-unknown markers.
- Existing topic contracts linked into the documentation hierarchy.

### Acceptance Criteria

- A new contributor can identify the product goal, current phase, next task,
  repository boundaries, and production safety policy from repository files.
- Documentation does not claim a live VPS or overlay IP without dated evidence.
- Current automated tests pass and the command/result is recorded.

## Phase 1: Production Discovery And Development Clone

**Status:** Complete

**Topic contract:** `docs/extensions-deployment-contract.md`

### Goal

Prove that GenBox can inspect an existing chatgpt2api instance without mutation
and create a fully isolated development clone.

### Deliverables

- Read-only VPS and application discovery.
- Source instance ownership and clone eligibility report.
- Blank, media-only, and safe-working-copy clone plans.
- Isolation of directory, volume, port, container, Compose project, management
  key, Push source ID, and Push key.
- Production non-mutation evidence.

### Acceptance Criteria

- Discovery commands are read-only and host-key verified.
- A development clone starts and passes health checks on a non-production port.
- Source and clone data/configuration targets are demonstrably different.
- Production container identity, configuration checksum, start time, and health
  remain unchanged across clone creation.
- Clone failures leave the production source operational.

### Out Of Scope

- Developing features in the production container.
- Automatic source-image deletion.

## Phase 2: Extension Center Deployment Experience

**Status:** Complete

**Acceptance evidence:** Local code, automated tests, and independent review
passed on 2026-07-17. On 2026-07-19 the isolated managed `chatgpt2api-dev`
instance was user-confirmed ready with usable delivery information during the
successful private-network acceptance flow. Production remains outside the
development mutation scope.

**Topic contract:** `docs/extensions-deployment-contract.md`

### Goal

Provide a clear guided path from target configuration through a usable,
isolated chatgpt2api deployment.

### Deliverables

- Catalog with stable unique IDs and honest availability states.
- Target, credential, fingerprint, discovery, plan, execution, and delivery UI.
- Durable deployment task state, cancellation, retry, and recovery.
- Service status, console URL, API URL, login guidance, and copy actions.
- Managed-key rotation with ownership and rollback checks.

### Acceptance Criteria

- The duplicate `gemini2api` catalog identity is resolved.
- Refreshing the browser does not lose an active deployment task.
- Available actions match backend capabilities; planned services cannot execute.
- Delivery information opens and copies correctly without persisting secrets in
  browser storage.
- Deployment failure produces an actionable, sanitized recovery state.

## Phase 3: Private Network Automation

**Status:** Complete

**Acceptance evidence:** On 2026-07-19 the isolated managed development target
completed local status, VPS enrollment/address detection, peer reachability,
VPS-to-GenBox HTTP probing, and MagicDNS destination persistence. The user
confirmed the final `PRIVATE LINK READY` state. Enrollment and SSH session
secrets were absent from persisted target metadata. Full local verification
passed with `247 passed`.

**Topic contracts:** `docs/extensions-deployment-contract.md`,
`docs/INTEGRATION.md`

### Goal

Establish and verify a secure route from chatgpt2api to GenBox.

### Deliverables

- Complete one primary adapter first, with Tailscale as the recommended path.
- NetBird and Cloudflare adapters retained behind accurate readiness states.
- Local and VPS enrollment, service exposure, and application-level probes.
- Final stable GenBox Push URL stored as non-secret destination metadata.
- Credential-gated, single-flight SSH and network checks with deployment state
  kept separate from private-network completion and restart recovery.
- An owned local Lab lifecycle with runtime/source identity plus browser
  heartbeat, so cached pages and stale Python processes cannot masquerade as the
  current Phase 3 build.

### Acceptance Criteria

- GenBox verifies local status, VPS reachability, and VPS-to-GenBox HTTP access.
- The final Push URL does not use `127.0.0.1` or an unintended public endpoint.
- Enrollment tokens are absent from persisted target records and logs.
- Failure identifies the exact failed network stage and recovery action.
- A completed service deployment cannot mark the private network complete,
  populate the GenBox private URL with a service console URL, or force the final
  step after restart.
- Missing or ambiguous SSH credentials fail closed before SSH or network-task
  side effects, and stale or duplicate browser requests cannot unlock later
  steps.
- A stopped, old, or mismatched local backend is shown as offline; remote
  controls remain locked until the browser verifies the current development
  runtime. Local stop/restart cannot terminate an unowned port listener.

## Phase 4: Single-Image Push End To End

**Status:** Complete

**Current boundary:** 4A through 4D are accepted for the isolated single-image
workflow. Batch, scheduling, source cleanup, and clean-deployment release
evidence remain separate later phases and release gates.

**Topic contracts:** `docs/INTEGRATION.md`,
`docs/chatgpt2api-push-integration.md`

### Goal

Push one newly generated image from an isolated chatgpt2api development clone to
GenBox and import it with metadata.

### 4A: Code contract

The Deployment Safety Contract v3 is locally implemented and independently
reviewed at commit `656e4c7`; manual host-identity confirmation binds a
canonical algorithm plus `SHA256:` fingerprint. Local tests and review are
necessary but not real E2E evidence.

The personal-user trusted SSH-session pairing gate is implemented and reviewed
locally in commits `997e78c`, `5394c42`, and `72edab0`, with the local source
browser evidence recorded at `f965063`. It preserves mandatory host-key
verification, re-probes the canonical identity pair before trust is saved,
accepts no SSH credential, runs no GenBox remote command, and exposes neither
pairing material nor raw host identities through persisted or public surfaces.
Manual provider-console/known-host verification remains the advanced fallback.
The next 4A step is still isolated VPS reproduction of the verified local
Docker shape; local evidence does not count as VPS or cross-project E2E.

### 4B: User workflow

Provide the sender's per-generation Push action and truthful destination/status
behavior for the isolated development workflow. It must not expose secrets or
invent remote success.

### 4C: Isolated single-image E2E

Only after the personal-user pairing gate is implemented and independently
reviewed, and with separate authorization, verify one newly generated image
through the isolated clone and browser workflow, including authenticated receipt,
matching SHA-256, available metadata, idempotent retry, source retention, and
production non-mutation.

### 4D: Evidence lock

Freeze the accepted commit and sanitized evidence, perform independent review,
and update status only when 4A-4C evidence supports the Phase 4 criteria.

### Deliverables

- Stable GenBox Push v1 contract and destination configuration.
- Shared chatgpt2api Push service.
- Per-generation "Push to GenBox" option.
- Receipt verification and durable per-image transfer state.
- Media-library source and metadata tags.

### Acceptance Criteria

- One generated image appears once in the GenBox image library.
- Prompt, model, source, remote path, and creation time are retained when
  available.
- Retrying the request is idempotent.
- Authentication failure, network failure, invalid image, and hash mismatch keep
  the source image.
- GenBox receiver and chatgpt2api sender tests pass.


### chatgpt2api Image Management Destination UI

- Add a "Push to GenBox" destination control to chatgpt2api image management.
- Default to the private GenBox URL produced by Phase 3 network verification.
- Provide an advanced host/port editor for users who changed their GenBox or
  private-entry port.
- Test the destination before saving; reject loopback, unintended public targets,
  invalid ports, and unreachable endpoints with a plain-language recovery action.
- Keep Push authentication separate from the destination URL and never place the
  Push key in browser storage or URLs.

## Phase 5: Batch And Scheduled Incremental Push

**Status:** Complete

**Topic contracts:** `docs/INTEGRATION.md`,
`docs/chatgpt2api-push-integration.md`

### Goal

Transfer existing and future images reliably without manual per-image work.

### Deliverables

- Gallery selection and manual batch Push.
- Date-range selection and preview.
- Default weekly schedule and user-defined schedule/date bounds.
- Persistent cursor, per-image state, worker lease, progress, cancellation, and
  bounded retry.

### Acceptance Criteria

- A batch resumes after interruption without duplicate imports or silent skips.
- Late-arriving files inside the scan range are discovered.
- Concurrent workers cannot process the same schedule simultaneously.
- Users can identify failed images and retry only failures.

## Phase 6: Verified Source Cleanup

**Status:** Complete (2026-08-20) as receiver-grant-verification scope.
Sender-side destructive cleanup is deferred to a future explicit milestone
(see "Line A" record in `docs/DECISIONS.md`). Details below.

**CLOSE-OUT NOTE (2026-08-20):** Phase 6 is closed under Line A. Its
acceptance criterion "only a matching authenticated receipt with
`safe_to_delete_source=true` authorizes deletion" is satisfied *structurally*:
the scoped release pins the field to `false` (`main.py:3621`), so the receiver
never grants deletion permission. All local non-destructive evidence, the
receiver loopback harness, and the sender's isolated-clone records documented
below remain valid as attestation of the receiving-side grant behavior.
Destructive execution, adversarial approval, isolated-VPS acceptance, host
authority, and human authorization are expressly **not** claimed and are
carried forward as an explicit future milestone before any sender release can
enable deletion.

**Final-gate note (2026-08-09):** A fresh clean worktree at baseline
`1c2f870bb6ee616c333a717239349bceb2182a20` is being used for the final
non-destructive evidence pass. This does not change the Phase 6 status or
authorize cleanup.

**Exact-SHA CI note (2026-08-09):** Local Docker, build, smoke, focused, and
full evidence converged. Hosted GenBox CI reached pushed commit `79038f2` but
failed honestly because Playwright was absent during collection; the local
infrastructure fix `05c7f3b` could not be pushed after two TLS/HTTP2 EOF
failures. Sender exact workflow dispatch was unavailable from the default
branch. CI/macOS therefore remain `UNVERIFIED`, and Phase 6 remains In Progress.

**Evidence note (2026-08-09):** Phase 6 remains **In Progress** and destructive
execution remains **blocked**. The sender's 2026-08-08 local record reports
synthetic coverage for A1, A2, A3, A5, A6, A10, and A11 (`116 passed, 18
skipped` focused; `185 passed, 18 skipped` full), with platform skips excluded
from pass counts. Its recorded hosted run `31256853882` passed Windows and
Ubuntu service/cleanup/storage suites, an eight-case macOS core matrix, and the
immutable-anchor image contract. macOS A6/A10, opt-in Docker integration,
isolated-VPS acceptance, host authority, and human authorization are still
external evidence, not passes.

The GenBox receiver is separately verified in a disposable actual-HTTP
loopback harness: it binds only `127.0.0.1` on an OS-assigned port and transfers
a synthetic PNG using temporary directories and generated synthetic Push
identity material. The receiver returns `safe_to_delete_source=false`, so this
is retention/receiver-contract evidence only. The 2026-08-09 focused receiver
suite passed `28` tests. This convergence run did not operate `33010` or
`33018`, use real credentials or media, call cleanup, or authorize deployment,
Phase 6 completion, Phase 7, or release work. Independent security review and
explicit external authorization gates remain required before any destructive
exercise.

**Topic contracts:** `docs/INTEGRATION.md`,
`docs/chatgpt2api-push-integration.md`

### Goal

Allow users to reclaim VPS space without risking unconfirmed media loss.

### Deliverables

- Separate opt-in cleanup policy.
- Receipt and SHA-256 verification before deletion.
- Cleanup audit records and reclaimed-space summary.
- Dry-run and failure reporting.

### Acceptance Criteria

- Cleanup is off by default and disabled in development.
- Only a matching authenticated receipt with
  `safe_to_delete_source=true` authorizes deletion.
- Failed, pending, changed, or unverified files remain on the source.
- Audit output can explain every deletion decision.

## Phase 7: Sanitized GitHub Redeployment

**Status:** Complete 2026-08-20 (see `docs/PHASE7-SCAN-REPORT-20260820.md` and
the Phase 7 section in `docs/STATUS.md`)

**Phase-7 note (2026-08-20):** Secret/personal-data scan of files and Git
history clean; clean deployment from the published v2.6.0 Release asset +
GHCR image verified; repeated single-plus-batch Push acceptance passed over the
clean deployment; evidence pushed on `codex/phase7-campaign-20260820`.

**Topic contract:** `docs/DEVELOPMENT-LIFECYCLE.md`

### Goal

Prove the feature is reproducible from the owner's GitHub repository and does
not depend on uncommitted container changes or sensitive data.

### Deliverables

- Secret and personal-data scan of files and Git history.
- Sanitized commits pushed to the owner's repository.
- Clean environment deployed only from that repository.
- Repeated integration acceptance test.

### Acceptance Criteria

- No real secret, VPS identity, user media, prompt, account, or log is present in
  the repository or distributable artifacts.
- A fresh clone builds and deploys using documented example configuration.
- Single and batch transfer acceptance tests pass in the clean deployment.
- Production source remains unchanged.

## Phase 8: Upstream Delivery

**Status:** In Progress (proposal PRs OPEN 2026-08-20; awaiting maintainer
response)

**Topic contracts:** `docs/DEVELOPMENT-LIFECYCLE.md`,
`docs/UPSTREAM-VIBE-CODING-GUIDE.md`

### Goal

Offer the chatgpt2api changes to the original author in a reviewable form.

### Deliverables

- Small PRs for Push foundation, UI/batch flow, and scheduling/cleanup, or a
  complete extension proposal when code contribution is not appropriate.
- An AI-oriented Vibe Coding guide with contracts, task boundaries, prompts, and
  acceptance tests.
- Compatibility and migration notes.

### Acceptance Criteria

- Phase 7 evidence is complete before upstream contact.
- Each PR has a narrow purpose and independent tests.
- Proposal examples contain no environment-specific or sensitive values.

## Phase 9: Sender Push Source Cleanup (User-Selected)

**Status:** In Progress (receiver v2.6.1 shipped; receiver clean deployment
verified; PR #26 is OPEN/MERGEABLE/UNSTABLE with no maintainer review; Vercel
authorization failure is external state and cannot be handled automatically)

**Topic contracts:** `docs/INTEGRATION.md`, `docs/DEVELOPMENT-LIFECYCLE.md`,
`docs/chatgpt2api-push-integration.md`

### Goal

Let the chatgpt2api sender remove a source image only when a GenBox push
receipt confirms the transfer, and let the **user decide per action** (manual
one-shot and scheduled forwarding) whether to delete the source image. Deletion
is not a hard-coded or forced choice: it is an explicit per-run user selection.

### Background

ADR-025 closed Phase 6 under Line A with the receiver returning
`safe_to_delete_source=false` never granting deletion. That structural proof
remains the boundary for v2.6.0. This phase is the explicitly deferred
sender-cleanup milestone: it requires (a) a receiver-side grant path that is
capable of returning `safe_to_delete_source=true` under controlled conditions,
and (b) sender-side code in the chatgpt2api fork implementing per-action user
selection.

### Deliverables

- Receiver grant path with matching-authenticated-receipt precondition,
  SHA-256 identity check of source bytes, and deletion only after
  `safe_to_delete_source=true`.
- Sender-side implementation in the chatgpt2api fork:
  - Manual one-shot forwarding with a per-action "delete source after push"
    user checkbox (opt-in, default off).
  - Scheduled incremental forwarding with the same per-run user selection;
    no forced deletion policy.
  - Durable per-item transfer state and confirmed-receipt-only deletion.
- Tests: manual-selection variant, scheduled-selection variant, receipt
  mismatch keeps source, `safe_to_delete_source=false` never deletes, deletion
  disabled in development.
- Sanitized sender code delivered as a narrow PR per Phase 8 practice; recovery
  policy preserves the independent fork if the maintainer rejects the first PR.

### Acceptance Criteria

- Deletion occurs only when the user explicitly selected it for that manual
  or scheduled run AND a matching authenticated receipt with
  `safe_to_delete_source=true` was received AND the source bytes match the
  receipt SHA-256.
- Without a user selection, or with `safe_to_delete_source=false`, or on any
  receipt/hash mismatch, the source image is always retained.
- Source-image deletion is disabled in development and requires explicit,
  per-run, per-source-user selection in production.
- The receiver default and `main.py:3621` boundary are updated under the
  scoped release process with regression tests; historical evidence documents
  keep their `false` records as audit trail.
- No real media, credentials, or VPS identities appear in tests, fixtures, or
  PR descriptions.

## Phase 10: GenBox Store Foundation

**Status:** In Progress (local acceptance-2 closure PASS for Store projection,
identity-bound facts, explicit unknown-facts public contract, and ownership
gates on 2026-08-23; live/clean-deployment, restart, multi-target, and adapter
lifecycle verification remain unverified)

**Topic contract:** `docs/GENBOX-STORE-REPAIR-COPILOT.md`

### Goal

Turn the catalog into a trustworthy Store without making planned apps executable.

### Deliverables

- Installed, Recommended, and All views.
- Separate versioned app manifests and executable adapters.
- Environment compatibility recommendations with explanations and confidence.
- Managed/external ownership boundaries plus license, provenance, security, and
  operational-risk labels.

### Acceptance Criteria

- Every visible action is derived from backend adapter capability, not manifest
  metadata or recommendation output.
- Unknown environment facts and unavailable apps remain explicit and fail closed.
- External instances remain advisory/read-only without a verified adoption flow.
- Store metadata identifies source, license, permissions, exposure, and risk.

## Phase 11: Advisory Repair Copilot

**Status:** Planned

**Topic contract:** `docs/GENBOX-STORE-REPAIR-COPILOT.md`

### Goal

Explain failures safely before any AI-assisted mutation is permitted.

### Deliverables

- Deterministic diagnostic fallback and minimum-evidence collection.
- Redaction boundary and dedicated user-selected diagnostic model configuration.
- Structured diagnoses with facts, confidence, risk, rollback, and verification.
- Explicit authorization UI with advisory-only output.

### Acceptance Criteria

- Raw logs, secrets, personal data, host identities, and credentials never enter
  model prompts or experience records.
- Unknown or unavailable models fall back to deterministic guidance.
- AI cannot submit shell, obtain root, or directly mutate a target.
- Advice clearly distinguishes observed facts from inference.

## Phase 12: Additional Service Adapters

**Status:** Planned

**Topic contracts:** `docs/extensions-deployment-contract.md`,
`docs/GENBOX-STORE-REPAIR-COPILOT.md`

### Goal

Extend the guided deployment model one independently verified adapter at a time.

### Acceptance Criteria

Each service must independently define source repository identity, license,
configuration, secrets, ports, persistence, health check, delivery information,
upgrade, backup, rollback, uninstall, and tests before becoming deployable.

## Phase 13: Verified Repair Experience Flywheel And Allowlisted Assisted Repair

**Status:** Planned

**Topic contract:** `docs/GENBOX-STORE-REPAIR-COPILOT.md`

### Goal

Reuse reviewed operational knowledge and execute bounded repairs without turning
AI advice into general remote administration.

### Deliverables

- Sanitized experience records with `draft`, `reviewed`, `verified`, and
  `deprecated` lifecycle states.
- Human review and reproducibility gates for experience promotion.
- Adapter-owned repair allowlists, exact-target authorization, rollback, and
  deterministic post-repair health verification.

### Acceptance Criteria

- Raw logs are never used for self-training or automatic experience promotion.
- Only `verified` experience may influence reusable repair recommendations.
- Every mutation is user-authorized, ownership-scoped, allowlisted, auditable,
  rollback-aware, and followed by a deterministic health check.
- Failed verification stops the workflow and presents a safe recovery state.

## Phase 14: Multi-Channel Notifications And Bot Interaction

**Status:** Planned

**Topic contract:** `docs/message-channel-contract.md`

### Goal

Add optional message-channel entry points for observation and bounded task
control without weakening GenBox's existing authorization, deployment, Push, or
repair safety rules.

### Deliverables

- A versioned channel registry with capability, auth, media, and risk metadata.
- An outbound event outbox for non-secret notifications such as generation
  completion, import success, deployment readiness, and retryable failures.
- An inbound gateway for authenticated webhook or bot callbacks with signature,
  replay-window, and rate-limit checks.
- A channel auth broker and explicit channel-binding model that keeps external
  message identities separate from GenBox administrator identity.
- Capability-scoped command handlers for selected existing workflows such as
  saved image generation, video generation kickoff, task status lookup, and
  bounded remote import requests.
- One independently verified consumer-friendly channel first, likely Telegram,
  before more administrator-mediated or region-specific channels such as Feishu
  or QQ.

### Acceptance Criteria

- A message-channel identity cannot bypass GenBox administrator auth, Push auth,
  deployment ownership, or repair approval boundaries.
- No message path accepts arbitrary shell, unrestricted VPS commands, or other
  unbounded remote mutation.
- All inbound actions map to explicit backend-owned intents with the same safety
  checks used by the browser UI.
- Unsupported or partially integrated channels remain explicit planned states,
  not implied capabilities.
- Message-channel credentials, callback payloads, raw media, and user prompts
  follow the same secret and privacy boundaries as existing GenBox APIs.
