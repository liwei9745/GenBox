# GenBox Extension And Image Transfer Architecture

## System Context

GenBox is a single-process FastAPI application that serves a static browser UI
and stores configuration and media on the filesystem. Extension deployment tasks
use a versioned, atomic, public-only TaskStore. Browser refresh restores the
active or latest task; after a process restart, queued or running tasks become
`interrupted` and are never replayed automatically. Credentials and one-time
delivery keys are not persisted in task records. The extension initiative
connects GenBox to independently deployed services, beginning with
`yukkcat/chatgpt2api`.

```mermaid
flowchart LR
    C[chatgpt2api production] -->|read-only clone source| D[isolated development clone]
    D -->|authenticated image Push| G[GenBox Push API]
    C -->|optional existing Pull API| G
    G --> M[GenBox media library]
    G --> E[extension deployment state]
    U[GenBox web UI] --> G
    G -->|SSH fixed command plans| V[VPS Docker/Compose]
```

## Repository Boundaries

### GenBox Repository

GenBox owns:

- The extension catalog and guided deployment UI.
- VPS target metadata, SSH host-key confirmation, environment discovery, fixed
  deployment plans, and GenBox-managed instance records.
- A local personal-user trusted SSH-session pairing flow for initial host
  identity confirmation. It is separate from SSH authentication and does not
  replace mandatory host-key verification; isolated-VPS use remains a separate
  evidence gate.
- Network-adapter orchestration and connectivity verification.
- The image Push receiving API and existing remote Pull workflow.
- Image validation, hashing, deduplication, import, tags, and receipts.
- Display and one-click copy of non-sensitive service access information.
- One-time delivery of newly generated service credentials.
- A future message-channel hub for outbound notifications, inbound fixed bot
  actions, channel bindings, and per-channel capability enforcement.

### chatgpt2api Repository

chatgpt2api must own:

- Per-generation "Push to GenBox" selection.
- Destination configuration and secure Push-key storage.
- A shared Push service used by single, batch, and scheduled workflows.
- Gallery selection, date-range batches, progress, retry, and cancellation.
- Durable transfer receipts, cursor, scheduler state, and worker lease.
- Optional source cleanup after a verified GenBox receipt.

GenBox receiver completion does not imply chatgpt2api sender completion.

## Current GenBox Structure

- `main.py`: FastAPI application, routes, authentication, and task orchestration.
- `static/`: bundled SPA. Extension behavior is in `static/js/extensions.js`.
- `extensions/`: catalog, models, storage, discovery, network adapters, local
  Tailscale support, and remote deployment orchestration.
- `sync/`: remote client, manifests, hashing, and incoming image validation.
- `storage/`: runtime files. Secrets and user data in this directory must not be
  committed.
- `tests/`: unit and route-level behavior tests.

## Planned Video Workbench Architecture

The [core contract](VIDEO-WORKBENCH-CONTRACT.md),
[Omni-Video alignment knowledge base](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) and
[provider extension contract](VIDEO-WORKBENCH-PROVIDERS.md) define this
initiative. Proposed asset, project, timeline, local-render and online-edit
modules sit behind existing GenBox auth/provider/library boundaries. The AI
director flow is the primary product surface: canonical edit intents,
target-description review, preset families and capability descriptors isolate
shared UI/project state from vendor wire protocols. Manual timeline operations
remain a bounded supporting layer.

WB-0 froze the core contract at revision 0.2. The first WB-1 implementation now
has an isolated media manager, bounded native worker, asset/import journal
service and authenticated router. Local proxy rendering, cancellation and
recovery are verified in [the lifecycle checkpoint](VIDEO-WORKBENCH-W1-2-LIFECYCLE.md).
Tool-launch diagnostics, short-lived browse-only validation caching and
storage-fault behavior are tracked in
[the usability checkpoint](VIDEO-WORKBENCH-W1-2-USABILITY.md).
Request-local library source indexing and bounded MP4 reference checks before
native validation are tracked in
[the boundary checkpoint](VIDEO-WORKBENCH-W1-2-BOUNDARIES.md).
Unregistered-library candidate discovery and lazy previews are locally verified
under the separate [picker contract](VIDEO-WORKBENCH-LIBRARY-PICKER-PROPOSAL.md);
the legacy rich gallery response is not the workbench asset DTO.
The [durable project shell](VIDEO-WORKBENCH-W1-3-PROJECTS.md) now has locally
verified create/read/save, optimistic revisions, atomic replacement and
restart recovery under the existing single-owner store boundary.
The independent `#/workbench` UI now connects local import/library selection,
bounded authenticated previews, project references and revision-safe saves.
W1-5 local acceptance passed with timing evidence and final regression.
`video_workbench/timeline/intervals.py` now provides verified internal integer
interval math. W2-1 connects frozen schema-1 video clips to project persistence
and preserves tracks during shell save-as.
Audio/schema-2/export additions were explicitly approved on 2026-09-19 in
the WB-2 contract extension; implementation/acceptance remain separate.
W2-2 implements schema-2 mixed picture/audio persistence. The
[W2-3 packet](VIDEO-WORKBENCH-W2-3-EDITOR-RENDER.md) adds auxiliary editing,
explicit Save As conversion and reference replacement plus a private
original-source render compiler/executor. Cumulative integer frame/sample
boundaries prevent per-clip rounding drift; original common A/V origins are
preserved. The renderer uses existing bounded workers/reservations and verifies
complete decode, output shape/timing and input integrity. It does not yet grant
derived-asset access on its own. The separate
[W2-4 export service](VIDEO-WORKBENCH-W2-4-EXPORT.md) now implements bounded
immutable journals, original/output leases, independent derived claims and
explicit no-clobber library publication. Real UI plan/submit/poll/cancel/
preview/publish, uncertain-request reconciliation and normal backend restart
now have [WB-2 local acceptance](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md).
Public task reads stay nonterminal while
an owned worker finalizes cleanup; durable outcomes still support crash recovery.
The approved W3-1 `video_workbench/ai/` package now contains pure local immutable
values, capability/parameter validators, trusted-context intent preflight and
literal preset/review compilation. Registration tables are empty in the
application; tests alone inject evidence/predicates and fake protocol adapters.
This is not a public API or online execution grant. Approved W3-2 now adds
private durable instructions/consents, explicitly injected offline tasks,
candidate qualification and journaled populated-project adoption. L4/L5 have
visual-local acceptance under C1/C2/C3; additional audio qualification remains
deferred and strict audio semantics unchanged. See the L5 acceptance ledger.
The separately approved A1 API contract now has authenticated local review,
consent, history, owned fixture dispatch and same-handle private candidate
streaming/adoption routes. Application execution registries remain empty.
The final A1 frozen-source regression is tracked in the freeze ledger;
online transports, AI-first browser UI and public exposure remain separate
gates. Existing generation routes and transports remain unchanged.

## Future Message Channel Architecture

Future message-channel support extends GenBox with a bounded messaging layer. It
does not replace the browser UI, Push API, or deployment adapters.

- `Channel registry`: versioned metadata describing each supported channel's
  capabilities, auth model, callback transport, media limits, and risk labels.
- `Auth broker`: channel-specific binding flows for user identity, bot or app
  credentials, and workspace-scoped permission grants. It does not force
  Telegram, Feishu, QQ, or later channels into a fake universal OAuth model.
- `Outbound event outbox`: durable, non-secret GenBox events such as
  `image_imported`, `generation_completed`, `deployment_ready`, or
  `pull_failed`, fanned out asynchronously to allowed channels.
- `Inbound gateway`: authenticated webhook or bot-callback entry points that
  validate signatures, replay windows, rate limits, and channel bindings before
  mapping a message to a fixed GenBox intent.
- `Capability-scoped command handlers`: bounded actions such as starting a saved
  generation preset, checking task status, or requesting a verified import flow.
  They call existing backend workflows and never accept arbitrary shell.

Initial planning assumes a consumer-friendly Telegram path, a more
administrator-mediated Feishu path, and a later QQ path whose bot and login
ecosystems remain distinct. Platform-specific implementation facts must be
re-verified against official documentation at coding time because they can
change independently of GenBox.

## Extension Deployment Architecture

The browser sends structured target, credential, and deployment choices to
GenBox. It never sends arbitrary shell. GenBox builds a fixed command plan,
performs read-only discovery, checks conflicts and capacity, binds execution to
a short-lived plan, and runs approved commands over SSH.

The current first-time host-identity flow supports manual confirmation of a
canonical host-key algorithm and `SHA256:` fingerprint pair, plus a local
personal-user trusted SSH-session pairing path. Pairing starts only after the
target host, port, and username are saved. It issues a short-lived, single-use
in-memory challenge bound to that target identity version and candidate host-key
pair. A user runs a backend-owned fixed/versioned helper in an SSH terminal they
already trust, then pastes its one-line response into GenBox. The exchange
re-probes and rejects a host-key mismatch, expiry, replay, target edit,
malformed response, unsupported algorithm, or conflict with an existing saved
trust record before persisting the same canonical pair.

This local exchange accepts no SSH credential, executes no GenBox remote
command, and accepts no browser-provided shell. Challenges, helper commands,
responses, credentials, and raw pairing observations are transient only. Their
transport uses dedicated authenticated, CSRF-protected pairing endpoints.
Pairing material must not enter public task, status, instance, or diagnostic
projections; durable target, TaskStore, or runtime records; ordinary logs;
browser storage; screenshots; URLs; or Git. The canonical trust pair is the
only permitted saved result. Cancellation saves nothing. Users
without a readable OpenSSH-compatible trusted session, including custom
host-key paths, use provider-console, known-host, or manual advanced
verification instead.

Managed instances require:

- A unique instance ID.
- A unique host directory and Compose project.
- A unique host port.
- Ownership labels and a non-sensitive local registration record.
- A generated management key delivered once after deployment.
- Health verification before successful delivery.

Phase 4 deployment planning and execution are constrained by the versioned
[Deployment Safety Contract](deployment-invariants.md). Its field
classification, evidence, ownership, and side-effect rules are normative.

Only the standard Docker Compose path is currently eligible for automated
execution. WARP and Python modes remain discovery or planning concerns until
their isolation, ownership, rollback, and verification contracts are complete.

## Environment Isolation

An existing VPS chatgpt2api instance is treated as production. Feature work
uses a development clone with separate directories, volumes, ports, names,
Compose project, credentials, and Push identity. Production source data is
read-only. Clone creation must remove inherited Push destinations, receipts,
schedules, leases, and management keys that could target production systems.

See `docs/DEVELOPMENT-LIFECYCLE.md` for mandatory environment gates.

## Network Architecture

The business protocol uses a final GenBox URL and is not tied to a network
vendor. Adapters may establish one primary connection using:

- Tailscale for a private Tailnet path.
- NetBird for a private managed or self-hosted network.
- Cloudflare Tunnel for an outbound HTTPS tunnel.

The target acceptance contract requires endpoint reachability and an
application-level GenBox Push probe. Current code verifies a GenBox root URL for
the Tailscale path and does not yet apply an equivalent Push probe to every
adapter. Process presence or the current partial checks are not sufficient
evidence for completing the network phase.

Runtime IP addresses are external state. They belong in `docs/STATUS.md` only
when accompanied by a verification date and method.

## Image Push Flow

```mermaid
sequenceDiagram
    participant U as User/Scheduler
    participant C as chatgpt2api
    participant G as GenBox
    participant M as Media Library
    U->>C: request generation or select existing images
    C->>C: persist source and calculate SHA-256
    C->>G: POST /api/sync/push with source identity
    G->>G: authenticate, validate, hash, deduplicate
    G->>M: store image and metadata
    G-->>C: receipt with SHA-256 and cleanup permission
    C->>C: verify receipt and persist transfer state
    C->>C: optionally delete source after explicit policy check
```

The protocol and current GenBox endpoint are detailed in
`docs/chatgpt2api-push-integration.md` and `docs/INTEGRATION.md`.

## Pull Compatibility

GenBox retains its existing server-side Pull workflow for environments where
the remote service cannot reach GenBox. Push and Pull share content-based
deduplication but have different credentials and initiators. Neither direction
is a two-way synchronization system with conflict resolution.

## Identity, Authentication, And Secrets

- GenBox administrator authentication is separate from Push source identity.
- Each sender uses a stable source ID and independently revocable Push key.
- Push keys are show-once by default. A user may explicitly confirm permanent
  local saving to the existing encrypted vault; vault lock blocks reads,
  rotation requires fresh save consent, and vault-only deletion never changes
  the remote source.
- SSH credentials and network enrollment tokens are session secrets, not
  ordinary target metadata.
- Message-channel bot tokens, app secrets, signing secrets, and refresh tokens
  are separate from GenBox administrator credentials, Push keys, and SSH
  credentials.
- A bound message identity authorizes only its granted channel capabilities. It
  does not implicitly become a GenBox administrator or deployment owner.
- New service management credentials are written to the remote instance and
  delivered once by default. With explicit per-instance opt-in, managed-service
  credentials may also be stored in the local encrypted vault under `storage/`;
  its password and derived key remain process-memory-only.
- Secret values must not appear in task logs, status payloads, browser storage,
  URLs, screenshots, examples, or Git.

## Idempotency And Metadata

Push idempotency uses source identity, stable remote path, and content SHA-256.
GenBox also uses content hashes to avoid duplicate local files. Imported media
should preserve available creation time, prompt, model, source service, source
instance, and transfer method. Missing metadata must not block valid image
content from importing.

## Scheduling And Retry

Scheduling belongs to chatgpt2api. A durable scheduler stores per-image state
and a scan cursor, not only a single last-run timestamp. Retries use bounded
exponential backoff and preserve source files. A worker lease prevents duplicate
schedulers from processing the same plan concurrently.

## Failure And Recovery

- Discovery and planning do not mutate a remote service.
- A failed development deployment must not modify the production source.
- Failed Push keeps the source image and records a retryable error.
- A missing or mismatched receipt never authorizes deletion.
- Deployment must retain enough ownership and backup evidence for targeted
  rollback.
- Browser refresh must eventually be able to recover durable task state rather
  than relying only on process memory.

## Zero-Code Deployment Control Flow

`Browser UI -> versioned deployment adapter -> SSH orchestrator -> VPS`

The UI sends validated intent, not shell source. The adapter owns fixed commands,
parameter validation, secret redaction, timeouts, success checks, and recovery
messages. The SSH orchestrator verifies the host key and executes the plan.

## Message-Channel Control Flow

`External channel -> authenticated inbound gateway -> capability-scoped GenBox intent -> existing workflow`

The channel adapter validates the external signature and binding, normalizes the
message into a fixed GenBox intent, and hands it to an existing workflow such as
generation, import, or status lookup. No message channel may invent new remote
execution paths, bypass current GenBox authorization checks, or submit arbitrary
shell or unreviewed repair actions.
