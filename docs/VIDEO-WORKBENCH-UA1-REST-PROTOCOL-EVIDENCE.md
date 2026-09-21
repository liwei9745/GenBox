# UA-1 REST Response Qualification

Scope: continuation from documentation `61367a9`, source `f3ad4f6`.
Access/review date: 2026-09-22, local Asia/Shanghai clock.
Only `GenBox-wb1-20260918`; no UA-2/UA-3, client, registration or real calls.
Status: documented narrow parser implemented; final regression PENDING.

## Bounded Official Evidence

Only public Google documentation was consulted. No model endpoint, account,
credential, billing page or third-party protocol source was accessed.

| ID | Source / applicable protocol | Observed evidence |
| --- | --- | --- |
| R1 | [Interactions REST reference](https://ai.google.dev/api/interactions-api), v1beta | Interaction resource, create response, raw model_output/content/text and link to official OpenAPI specification |
| R2 | [Official OpenAPI JSON](https://ai.google.dev/static/api/interactions.openapi.json), info.version `v1beta`, x-google-revision `0` | `ModelOption` includes the already selected `gemini-3.8-flash`; global server `generativelanguage.googleapis.com`; POST `/{api_version}/interactions`, HTTP 200 application/json -> `Interaction` |
| R2 schemas | `Interaction`, `ModelOutputStep`, `TextContent`, `Content`, `Step`, `Error`, `Usage`, `ModalityTokens`, `ResponseModality` | Exact status enum, text location, diagnostics, alternate content/steps and inert metadata types |

The official downloaded file is preserved locally at
`artifacts/ua1-protocol/interactions.openapi.json`, SHA-256:
`69d5c7172b8d7906d81744accc884c74ce793d4e03f3701feee773c098a5c8fa`.
It is a public schema snapshot, not an account response, and is not used as
runtime configuration or a network-accessing test dependency.

This resolves the earlier document-fetch failure for the branches below.
Research stopped after the reference and its linked specification; no broad
model research, SDK inference or repeated fallback investigation was required.

## Semantics And Local Admission

| Topic | What R2 establishes | Implemented local decision |
| --- | --- | --- |
| Model / endpoint | The selected model is in the Interactions model enum; v1beta create returns Interaction | Require exact `gemini-3.8-flash` and HTTP status integer 200; never infer/replace a model |
| Complete | Interaction status includes `completed` | Only this state can reach suggestion validation |
| Truncated / budget | `incomplete` denotes incomplete results, including max-token exhaustion; `budget_exceeded` is deprecated in the Interaction schema in favor of incomplete | Reject both, even if text happens to be valid suggestion JSON |
| Failed / not final | `failed`, `cancelled`, `queued`, `in_progress`, `requires_action` | Reject all; no tool execution, polling, retry or continuation |
| Final text | `steps` -> step with `type=model_output` -> `content` -> `type=text`, `text` | Exactly one step and exactly one text block, then `parse_suggestion` with explicit preset ID |
| Multiple outputs | Arrays permit multiple steps/content; no unique authoritative final answer is specified for this application | Reject multiple blocks/steps; never choose last, concatenate or repair |
| Thought / tools / other modalities | Step union includes thought/user/tool steps; Content includes non-text types | These known but unsupported variants are rejected, including thought plus final text |
| Diagnostics | `Interaction.errors[]` uses Error with code/message; HTTP 4XX/5XX bodies have `error` | Nonempty diagnostics, error envelopes and non-200 responses reject; no raw message/URI exposure |
| Refusal | No dedicated refusal content discriminator or universal refusal-code enum was defined in the inspected schemas | Unknown refusal field/type rejects; plain refusal text fails suggestion JSON validation; failed/error states reject. No fabricated refusal classifier |
| Unknowns | General schema permits more interaction features than this packet | Unknown fields/states, SDK aliases or wrong REST formats reject |

HTTP status here is an explicit input supplied by the offline caller, not proof
that any HTTP request occurred. A future authorized client must supply the real
status and enforce streaming limits; this function confers no execution grant.

Required locally: nonempty bounded `id`, exact `model`, `status`, `steps`.
This is stricter than OpenAPI's required-key array (only status), while its id
description calls id required. Missing or ambiguous identity is not accepted.
The optional `object=interaction` marker is admitted because R2 official examples
contain it, even though it is absent from Interaction.properties. Other object
values are rejected; this example/schema discrepancy is explicitly scoped.

Optional created/updated timestamps, empty errors, bounded usage and empty text
annotations are accepted, validated and discarded. Unknown metadata keys, nonempty
annotations, grounding/tool activity and extra step/content fields reject.
No id, timestamps, token accounting, signatures, raw response or error body is
returned or logged. Only the five validated private suggestion fields return.
The usage validator is not a billing subsystem and proves no charge or quota.

## Bounded Parsing And Version Binding

- Max raw envelope 256 KiB, before JSON parse; duplicate keys, nonfinite values,
  invalid UTF-8/depth/shape reject. Exact suggestion bytes remain <=64 KiB.
- Reuse the existing target/change/preserve/unresolved/ambiguity and preset
  validators. Invalid schema, conflicting edits, audio properties and controls
  fail rather than being rewritten. Human review is still required.
- All rejection paths normalize to a fixed `AIContractError` field
  `understanding_response_protocol`; raw diagnostics, private IDs and URLs do
  not appear in formatted exceptions or logs.
- No network client or streaming parser was added. Limits apply to byte input
  supplied to the pure parser; they are not a guarantee on future HTTP reads.
- Adapter endpoint/capability revision is now **2**. The protocol digest adds the
  explicit HTTP/completion/model/single-text policy. New fixture profiles bind
  that revision/digest; revision-1 profiles cannot construct the new request.
  No existing production DTO, storage schema, evidence admission or registry
  was changed. Existing persisted records are not migrated or relabelled.
- The parser is not inserted into a live dispatcher. An isolated test parses a
  synthetic envelope and passes only its result to the existing fixture
  analysis/review/accept flow, with no edit consent or candidate creation.

## Official Examples Versus Synthetic Tests

R2's `Interaction.example` and create response examples are **official generic
examples**, chiefly using `gemini-3.6-flash` and plain conversational text.
They demonstrate REST layout, not a successful selected-model video-to-suggestion
response. They were not changed to `gemini-3.8-flash` and called official output.
Their original source remains in the hashed public artifact.

Every success and adversarial body in
`tests/test_video_workbench_ai_understanding_rest.py` is **hand-authored synthetic
data**. Its module and factory names state that provenance. These are schema/
validator tests, not captured responses, model invocation or quality evidence.
No successful selected-model video/structured-output response was observed.

Refusal-shaped JSON that is nevertheless schema-valid cannot be reliably
identified by a generic natural-language rule. The parser does not claim that
valid structure proves compliance, instruction grounding or semantic quality.
The accepted output remains a suggestion, never auto-accepted; human review and
future authorized quality evaluation remain necessary. Broader refusal-code
classification requires an explicit official specification, not guessed codes.

## Verification And Review

- Focused: 139 passed in 36.33s, exit 0; includes new REST cases and existing
  UA-1 unit cases. Log/XML/exit retained under `artifacts/ua1-protocol/`.
- Combined: 155 passed in 65.26s, exit 0; includes REST/unit, fresh-process
  recovery, desktop/narrow simulated browser flow and isolation tests.
- Covered: successful extraction; wrong model/HTTP/status; incomplete/budget;
  errors/refusal text; multi-output/thought/tool/non-text; outer/inner bounds;
  duplicate/nonfinite/deep/invalid JSON; unknown/sensitive fields; private error
  redaction; preset/conflict checks; reviewed provenance; revision-1 rejection.
- Full-repository regression: PENDING until frozen source and final log/XML/exit
  are recorded. The prior `f3ad4f6` 3993-test pass is historical, not this run.
- Review method: author source/test/static evidence review, not independent
  audit. No true model result, HTTP integration or semantic quality accepted.
  Checked field allowlists against the saved schema, strict rejection of
  diagnostic/unknown/truncated/multiple outputs, preset validation, error
  redaction, no returned metadata and revision binding. No blocking code
  finding within this narrow offline scope; unrelated/source preparation and
  default registration behavior were not changed.

## UA-2 Readiness And Recovery

The exact single-output parser now has a documented basis for discussing a
**restricted UA-2 proposal**; it is not a general Interactions implementation.
Unsupported thought/tool/multi-output/echo/annotation variants remain rejected,
not silently treated as equivalent. Actual selected-model response shape and
video+structured-output compatibility remain live-unverified.

Separate approval is still needed for UA-2a-d: analysis evidence admission,
honest controlled-live execution labels, controlled runner admission and accepted
analysis provenance. A real call also needs account/privacy/price/worst-case
evidence and fresh input/budget/request approval. UA-3 and production enablement
remain unapproved. Documented parsing is neither a new permission nor a bill cap.

Resume only in the named worktree; preserve four debug directories. Finish this
packet's relevant tests, freeze source, then run full regression with final XML
under `artifacts/ua1-protocol/` and retain source/start/end/exit metadata. If
interrupted, inspect the process and final evidence before considering a rerun.
After evidence/document checkpoint stop. No real request, fee, key read,
private upload, Provider activation, retry/switch, audio/`preserve_source`
change, push or release.
