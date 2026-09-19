# Video Editing Provider Extension Contract

Date: 2026-09-18. Revision: 0.2.
Status: **Frozen WB-0 provider-neutral contract; no live edit adapter enabled.**
Requirement: VW-13. Parent: [core contract](VIDEO-WORKBENCH-CONTRACT.md).

The freeze covers product/interface principles, not complete production Python
DTOs. The cross-phase audit identified that missing exact-type decision.
[W3-1](VIDEO-WORKBENCH-W3-1-CONTRACT-PROPOSAL.md) now proposes a pure-local
subset; it needs user approval and does not freeze remote lifecycle, codec/FPS,
account/region or real-profile rules. No profile is enabled by this document.

## Goal And Non-Goals

USER-CONFIRMED: users should eventually be able to choose additional online
video-editing models, not only Google. Build a provider-neutral workbench with
a narrow, explicit adapter interface. Google Omni is the first validation
candidate, not the universal wire protocol.

The initial scope delivers the interface and one verified live path, not support
for every vendor. Do not name an unresearched model as supported. In particular,
text-to-video, image-to-video and video understanding do not establish
source-video editing capability. A model-list result or OpenAI-compatible
endpoint is not a video-edit API specification.

## Capability Descriptor

Each registered adapter exposes versioned, validated capability data per model
and effective endpoint. Model IDs are provider-scoped, not globally unique.

| Field group | Required meaning |
| --- | --- |
| Identity | `adapter_id`, `contract_version`, provider/model IDs, protocol family |
| Operations | Explicit `video_edit`; future extension/reference operations separately declared |
| Inputs | Source/reference roles, counts, codec/container/MIME, byte/duration/dimension limits, allowed combinations |
| Outputs | Formats, duration behavior, canvas/FPS support, audio behavior |
| Parameters | Allowlisted enum/range/default with semantic meaning; no arbitrary request JSON |
| Transport | Upload method, sync/async submission, status/result transport, documented reconciliation |
| Privacy | Upload retention, session storage, deletion support, required disclosures |
| Task controls | Cancel support, idempotency behavior, safe polling and throttling limits |
| Evidence | Source URLs/date/version, fixtures, live-test scope, known regional/account restrictions |
| Readiness | unavailable, experimental, verified; unavailable reason and last verification |

All capability claims start unavailable until an implemented adapter and source
evidence exist. Experimental adapters require explicit user opt-in. Verified
means a particular tested operation/input profile, not every combination.
Provider discovery may supply metadata, but cannot grant a capability by itself.
Account availability and protocol support are separate: a supported API can
still deny a user's account or region.

An administrator may configure a registered provider's credentials, endpoint,
and model ID. Manual model IDs do not bypass preflight or grant editing support.
Custom hosts need the project's endpoint validation/credential rules; require
revalidation when host/protocol changes. Do not alter existing native Google
hostname routing or gateway generation compatibility.

## Online Parameter Presets (2026-09-19)

**USER-CONFIRMED POLICY:** Presets follow the selected online model's documented
API capabilities, not SAIS local inference flags. This approves product policy,
not new runtime DTOs, provider qualification or paid calls. Exact descriptor
types and cross-field rule representation remain subject to WB-3 freeze.

### Profile Identity And Evidence

Resolve controls and defaults by registered adapter, effective endpoint,
exact model/version, operation, source/reference role combination and
capability revision. Account/region availability is checked separately.
Generation, uploaded-video editing, extension and understanding are distinct
operations; one profile never grants another operation.

Each parameter records its type/unit, allowed values or range, fixed versus
editable behavior, required/optional status, documented default, conditional
constraints, provenance and verification date. A missing or unknown default
is not zero. A documented omission may use the provider's default, but must be
represented as such in the reviewed plan. Unknown support stays unavailable.
Documentation changes trigger review, never unattended capability expansion.

### UI And Validation Rules

| Concern | Required behavior |
| --- | --- |
| Basic settings | Show only supported aspect ratio, native output resolution and duration controls; show fixed values read-only |
| Frames versus duration | Prefer duration; offer exact frame count only when the API supports it. Do not infer an arbitrary valid count from FPS |
| Native versus export | Separate generated FPS/resolution from local delivery settings. Label provider upscaling; local re-encoding is not improved AI motion/detail |
| Advanced settings | Expose seed, steps, guidance, shift or solver only with exact adapter evidence; absence means no control and no wire field |
| Conditional settings | Recompute valid combinations when model, operation, input roles or settings change; expose a field-specific reason for conflicts |
| Defaults and presets | Apply defaults to a new draft only. Never silently overwrite a user value, clip duration or selected references |
| Switch or stale profile | Preserve draft intent, mark unsupported selections, invalidate preflight/consent and require an explicit correction |
| Multi-model comparison | Validate per-model plans independently; do not claim identical settings where models cannot supply them |
| Unsupported submission | Server rejects before upload or billing. Client filtering is not authorization |

The safe declarative UI vocabulary is bounded enums, numbers, booleans and
known parameter groups. Cross-field rules are backend-owned allowlisted
predicates, not downloaded JavaScript, arbitrary expressions or provider HTML.
Private credentials, remote handles and signed URLs never enter descriptors.

Show the actual final adapter instruction before consent. The reasoning layer
may retain a detailed reviewed plan while the adapter compiles a concise edit
instruction; it must not lose requested changes, add hidden requirements or
pass an understanding model's output straight through as executable authority.
No generic quality, creativity or edit-strength slider is invented from an
unrelated model's CFG parameter.

### Qualification Tests To Add In WB-3

All are planned, not current passing tests:

- Two fake profiles with different dimensions/durations and advanced fields
  render different controls and serialize only their own allowlisted values.
- Boundary, unknown-field, wrong-type, conflicting-reference and
  resolution/duration cases fail with existing safe error vocabulary before
  upload; invalid input causes zero billable calls.
- Provider/model/operation/endpoint/capability-revision changes invalidate
  preflight and consent without discarding the user's draft.
- Fixed frame rate, omitted defaults, unavailable capabilities and stale
  profiles never become guessed values or silently dropped options.
- Six semantic edit presets share user intent, not universal numeric defaults.
  Understanding-only and generation-only profiles cannot enter the edit list.
- Timeout after submission never causes a paid replay, automatic downgrade
  or provider substitution.

### Official Documentation Check

VERIFIED / DOCUMENTATION ONLY on 2026-09-19: direct HTTPS reads returned 200 for
`https://ai.google.dev/gemini-api/docs/omni` and
`https://ai.google.dev/gemini-api/docs/veo`; text was parsed with Python's
standard-library HTML parser. No API credential or user media was sent.

Omni documents `response_format` aspect/resolution controls and labels its
1080p/4K outputs as upscaled. Its editing guidance recommends simple
instructions. Veo documents resolution/duration/reference combinations,
including eight-second requirements for certain higher-resolution profiles.
These are evidence for operation-specific presets, not a frozen universal
default table or proof of GenBox edit support. Re-read exact model/API schemas
at adapter implementation time. Current `providers/google_video.py` handles
generation; it is not the workbench edit registry.

## Canonical Edit Intent

### AI Understanding Extension (2026-09-19, Proposed)

The [Omni-Video research mapping](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) proposes a
separate `UnderstandingAdapter` for authorized scene analysis and target
resolution. Understanding support never grants `video_edit` capability.
Its model, input profile, privacy, pricing and evidence must be qualified
independently, including when the same vendor provides both operations.

Before WB-3 implementation, review versioned types for original instruction,
resolved target description, unresolved references and analysis/edit consent.
The current canonical intent and schema-1 project DTOs are not silently
extended by this proposal. Adapters must receive only the visible,
user-confirmed intent; uncertain analysis blocks automatic resolution rather
than silently choosing a subject. Users may write their own target description
without authorizing analysis. No automatic provider switch or paid replay.

### Frozen Editing Boundary

The workbench submits a validated intent:

```text
project_id, expected_revision, clip_id
source_asset_id, source_interval_us, source_digest
references[]: {asset_id, digest, role}
instruction, preset_id, preservation_intent
provider_id, model_id, capability_revision
output_preferences, validated_adapter_options
audio_policy, disclosure_revision, consent_id, idempotency_key
```

The server derives trusted digests and revisions. The browser does not supply
remote file handles, API keys, filesystem paths, callback URLs or request bodies.
Stored instructions are private project data, never ordinary logs.

Never silently discard an unsupported reference, output setting or preservation
option. Reject with a field-specific safe error or obtain explicit user approval
for a changed plan. No fake universal strength/identity/seed slider.

## Adapter Lifecycle

Proposed target interface. Exact types/exceptions were not delivered by WB-0;
W3-1 and subsequent reviewed W3-2/3 contracts close that gap before use.

| Operation | Responsibility |
| --- | --- |
| `describe_capabilities(context, model)` | Return trusted descriptor, not a credential-bearing object |
| `validate_intent(intent, capabilities)` | Reject unsupported combinations without network side effects |
| `prepare_media(intent, asset_reader)` | Produce bounded local input plan; no remote upload before consent |
| `upload_inputs(plan, private_context)` | Upload authorized inputs; return private scoped handles |
| `submit(prepared, private_context)` | One paid POST; return immediate result or private job reference |
| `poll(job_reference, private_context)` | Optional bounded status reads; normalize state, never resubmit |
| `fetch_result(result_reference, sink)` | Stream to controlled temporary output with size/host checks |
| `cancel(job_reference, private_context)` | Optional; distinguish unsupported, requested and confirmed |
| `cleanup(handles, private_context)` | Delete only owned temporary uploads if supported |
| `reconcile(private_receipt, private_context)` | Optional verified read-only recovery; otherwise unknown |

`private_context` resolves existing credentials server-side with least privilege.
Adapters cannot bypass the common consent, job-store or publication boundary.
The adapter handles upstream field mapping; the shared engine handles local IDs,
leases, progress, candidate lineage, validation and atomic library publication.

Normalize errors to safe codes such as unsupported_input, account_unavailable,
upload_failed, rate_limited, submission_unknown, remote_failed,
invalid_result and cleanup_pending. Include stage and known field names, not
raw responses or signed URLs. HTTP success is not enough to publish a result.

Support sync inline output and async job polling without assuming Google
Interactions. Result links must pass adapter-owned origin/redirect allowlists;
never forward credentials to unrelated hosts. If a service requires a public
input URL, keep that adapter unavailable until a separate secure signed-upload
design is approved. Do not expose local media publicly to make it work.
Webhooks and dynamic third-party plugin loading are outside the MVP.

## Extension Registration And UI

Register reviewed adapters in a fixed server-side registry. This is a Python
extension boundary, not permission to load code from a browser or model response.
Dependencies and migrations are reviewed, versioned and regression-tested.

The UI requests edit capabilities for the selected operation and assets.
Display provider groups with search and capability filters; show unavailable
reasons in settings, not selectable nonworking options in an ordinary task.
Do not reuse generation-only filtering as proof of edit eligibility.

Keep common controls shared; render advanced fields only from a safe declarative
schema of known controls. Never render provider-supplied HTML or executable code.
Changing provider invalidates prior preflight and rechecks every selected asset.
Do not replace the current project selection or lose its draft instruction.

## Adapter Qualification

For every additional adapter:

1. Research official editing documentation; record exact endpoint/model/input
   combinations, account limits, privacy behavior and pricing uncertainty.
2. Add pinned request/response fixtures and adapter contract tests.
3. Test secret redaction, arbitrary URL/path rejection, upload failure, 429,
   timeout after submit, polling, cancellation, malformed/oversized results,
   cleanup and no automatic resubmission.
4. Prove the same canonical intent does not require vendor fields in the UI.
5. Obtain explicit authorization for one real edit using permitted footage.
6. Record the tested capability profile and independent acceptance evidence.
7. Enable only that profile; keep untested combinations experimental/unavailable.

WB-3 must exercise the shared interface with two fake adapters having different
upload/status/output shapes, plus the first implemented real adapter. Fake
coverage proves architectural separation, not support for a second live model.
Adding another provider must not require changing project schema or existing
generation requests unless an explicit versioned contract change is approved.

## WB-0 Provider Freeze

The following rules are frozen for the first-release workbench:

1. `video_edit` is a capability, not a model-name category. A discovered model
   or OpenAI-compatible endpoint cannot grant it.
2. The browser submits the canonical intent and validated adapter options only.
   The server resolves credentials, endpoint details and vendor request bodies.
3. The first workbench release exposes no live online-edit provider by default.
   Google Omni is a research candidate from W0.3; its source-video edit profile
   remains `research_only/unavailable` until a dedicated adapter, privacy/
   recovery contract and authorized evidence pass WB-3.
4. Veo and the existing native Google generation adapter remain generation
   capabilities. They do not inherit source-video editing from model names.
5. Unsupported roles, settings and preservation requests return
   `unsupported_capability`; they are never silently removed from the intent.
6. The shared lifecycle, consent, idempotency and `submission_unknown` state
   from the core contract applies equally to Google, future official APIs and
   custom gateways.

### Frozen capability states

| Provider profile | Operation | WB-0 state | What would promote it |
| --- | --- | --- | --- |
| Google Gemini Omni Flash | uploaded source-video edit | `research_only/unavailable` | Implemented adapter, official request fixtures, privacy/recovery review and VA-17 |
| Google Veo | text/image/video generation and extension profiles already in GenBox | outside workbench edit registry | Existing generation regression plus separate edit qualification |
| Other online models | source-video edit | `unavailable` | Provider-specific official contract and adapter qualification |
| Fake adapter A/B | interface tests only | `test_only` | WB-3 contract coverage; never user-visible support |

This freeze intentionally lets WB-1 build local assets and projects without
pretending that an online model is already supported. Provider-specific UI is
deferred to WB-3 after capability data exists.
