# Cross-Phase Contract Review

Date: 2026-09-19. Baseline: `06cb37a`.
Status: local evidence audit complete; WB-2 additions approved on 2026-09-19.
W3-1 was subsequently approved; later WB-3 additions remain proposals.
The decision ledger below describes the
reviewed baseline, not a claim that all approved work is implemented.
Sources: PRODUCT, ARCHITECTURE, STATUS, ROADMAP, core/provider/AI contracts,
WB1-FIXTURES, actual projects/media/job implementations and independent review.
No new official-provider verification, API call or cloud qualification.

## Current Superseding State

WB-2 is locally accepted at the
[final ledger](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md). The baseline decision table
below is historical, not a claim that audio/export are still unimplemented.
[W3-1 proposal](VIDEO-WORKBENCH-W3-1-CONTRACT-PROPOSAL.md) and
[WB-3 readiness](VIDEO-WORKBENCH-WB3-READINESS.md) now own the next bounded
pure-local packet and remaining protocol gates. W3-1 received explicit user
approval on 2026-09-19; this does not approve W3-2 or qualify a real adapter.

## Decision Ledger

| Area | Actual state | Next action / authorization |
| --- | --- | --- |
| Video intervals | Immutable internal math verified | W2-1 implements frozen seven-field persistence without migration |
| Project schema 1 | Empty shell previously; W2-1 adds frozen video clips | No new fields; preserve old bytes/readability and missing refs |
| Audio/gain/mute | Product requires them, no persisted fields exist | WB-2 schema-2 proposal requires confirmation |
| Still/audio track semantics | Requirements exist, exact encoding incomplete | Settle in WB-2 proposal before implementation |
| Export plan/job | Logical operations frozen, exact envelopes missing | WB-2 explicit local plan/job/publication proposal |
| Derived output | Asset enum exists, owner claim/provenance not wired | Review derived access and idempotent library publication |
| Capabilities/adapter types | Field groups and examples, no exact frozen Python edit DTO | Versioned WB-3 contract review; no guess from model list |
| Understanding | Proposed separate analysis/target description flow | Define typed result and separate consent before implementing |
| Candidate references | Runtime accepts only empty array | Versioned element/lineage/storage/acceptance decision required |
| Remote recovery | Import jobs recover to interrupted, not paid-POST unknown | Separate AI job protocol; never reuse import recovery blindly |
| Error taxonomy | Provider examples include non-core names | Map internal categories to frozen public codes; no new public enum by implication |

The statement that WB-0 would freeze exact Python adapter types was a planning
promise, not completed evidence. WB1-FIXTURES contains JSON examples, not those
classes. Likewise `library/candidates` discovers unregistered local files;
it is not the AI result-candidate store. These are readiness gaps, not evidence
that existing WB-1 import/project features failed.

## Ready And Gated Work

W2-1 is authorized within existing frozen fields; its independent plan review
passed. Code review initially found save-as dropping tracks; the bounded UI
preservation fix and real browser test belong to that packet, not a new editor.

[WB-2 extension](VIDEO-WORKBENCH-W2-CONTRACT-PROPOSAL.md) received explicit
user approval ("批准 WB-2 契约方案") on 2026-09-19. Subsequent reviewed
implementation waves need not ask about every already approved field.
Independent proposal review required an explicit asynchronous failure envelope.
The draft now specifies `{job, error}` for submit/read/cancel, safe error/null
states and pre-job rejection. Read-only re-review closed that issue; this is
document review only, not approval or export implementation evidence.

WB-3 cannot be silently bundled into this approval. Its minimum upcoming
decision packet must freeze:

1. Provider/model/endpoint/operation/roles/revision-scoped capability descriptor,
   bounded typed parameters, default omission and backend-owned conditional rules.
2. Versioned original instruction, reviewed target and preservation intent;
   manual target entry remains possible without claiming AI analysis.
3. Separate understanding/edit preflight and consent, bound to source digests,
   interval, references, instruction revision, model and capability revision.
4. Candidate identity/lineage and accept/discard revision semantics, private
   provenance, and original-audio preservation without silent duration changes.
5. Private receipt/remote-handle lifecycle. Conservative starting proposal:
   no durable remote handles; restart after possible POST means
   submission_unknown, no automatic replay or invented reconciliation.
   This needs explicit privacy/recovery review, not blanket approval here.
6. Internal adapter errors mapped to existing public codes and stage fields.

Two fake adapters prove interface separation only. Before coding a real
adapter, re-read exact official source-video-edit documentation and pin request
fixtures. Before any real analysis/upload/edit, get separate input/model/cost
authorization. Six semantic preset families do not imply every provider is
qualified to execute every family.

## Phase And Team Discipline

At this audit's baseline WB-2 was the sole active implementation phase; it now
has local acceptance. WB-3 is now implementing the separately approved W3-1
pure-local foundation; durable/remote protocols remain in preparation.
The completed WB-2 work serves explicit
AI source selection and final delivery, not expansion into a traditional NLE.
Keep the fixed SAIS commit/PDF mapping from the Omni knowledge base at each
phase entrance/exit; no research code, model weights or demo media are copied.

Coordinator maintains interfaces, shared files, authoritative status and local
commits. Reuse the independent reviewer; dispatch up to two implementation
roles only after disjoint ready packets exist. Do not start an adapter worker
to bypass pending WB-2 acceptance. No automatic agent tree or scheduled wakeup.

The active goal may continue across accepted local phases. Human gates remain
for frozen contract additions, user-data migration, dependencies/licenses,
private/billable cloud work, production and all pushes/releases.
No goal completion is claimed from this review.
