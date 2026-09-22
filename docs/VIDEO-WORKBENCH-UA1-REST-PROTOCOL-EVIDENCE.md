# UA-1 REST Response Qualification

Scope: continuation from documentation `61367a9`, source `f3ad4f6`.
Access/review date: 2026-09-22, local Asia/Shanghai clock.
Only `GenBox-wb1-20260918`; no UA-2/UA-3, client, registration or real calls.
Status: documented narrow parser VERIFIED OFFLINE; frozen regression PASS.
Frozen source/tests: `af70747bc57ed309220533b09defc2cb311df546`.
No live compatibility, understanding quality or UA-2/UA-3 acceptance is claimed.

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
- Full-repository regression: **4075 passed, 1 warning in 1909.44s**, exit **0**.
  Frozen source `af70747`; 2026-09-22 07:50:56.5871992 to
  08:22:48.4416097 +08:00. Final XML: 4075 tests, zero failures/errors/skips.
  The warning is the existing JUnit `record_property` / `xunit2` compatibility
  warning, not a thread failure. Command:
  `python -u -m pytest -q --tb=short -r f --junitxml=artifacts/ua1-protocol/full-regression.xml -W error::pytest.PytestUnhandledThreadExceptionWarning`.
  Final log/XML/exit and source/start/end metadata are retained locally.
  The prior `f3ad4f6` 3993-test pass is historical, not this run.
- Review method: author source/test/static evidence review, not independent
  audit. No true model result, HTTP integration or semantic quality accepted.
  Checked field allowlists against the saved schema, strict rejection of
  diagnostic/unknown/truncated/multiple outputs, preset validation, error
  redaction, no returned metadata and revision binding. No blocking code
  finding within this narrow offline scope; unrelated/source preparation and
  default registration behavior were not changed.
- Final reconciliation: recorded source hash matches HEAD at test completion;
  tracked diff was empty and source/test diff against `af70747` was empty.
  Focused/combined XML and exits were also checked: 139/155 tests respectively,
  zero failures/errors/skips, both exit 0. Closure changes documentation only.
  Four untracked debug directories were preserved. No independent reviewer
  audit or additional browser run is claimed; browser evidence is the isolated
  simulated journey in the combined and frozen repository runs.

### Frozen Artifact Hashes

SHA-256, local directory `artifacts/ua1-protocol/`:

| Artifact | SHA-256 |
| --- | --- |
| `full-regression.log` | `f7671d06c3339ade09a0d601e0714fdfafeddf1e872d8b786a3a5552caadc23e` |
| `full-regression.xml` | `2caa621f8b69cba94e0f00daf7bcb5cb183827b7291843fed18c187b42ec4146` |
| `full-regression.exit.txt` | `a9f58776a09b5dac438049683f24bf85764e0ff8e7455952456165c68c158627` |
| `full-run-meta.txt` | `8c2002d6b18fd7b88385c229e00c01041028efad7ab44879deb797f4ffc2c592` |

The metadata preserves the initial `state=running` entry as history; its appended
`ended` and `exit_code=0`, final XML and separate exit file establish completion.
Do not mistake the initial entry for a still-running test or rerun this suite.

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

This offline packet is complete. Resume only in the named worktree from the
documentation closure checkpoint with source `af70747`; preserve four debug
directories. Inspect these final artifacts and hashes, not rerun completed
tests or repeat protocol research. The next minimal task is review of the
restricted UA-2a-d proposal and explicit approval boundaries, not implementation
or sending. Broader response branches need specific official evidence before
admission; none are guessed or silently enabled.
Stop after this evidence/document checkpoint. No real request, fee, key read,
private upload, Provider activation, retry/switch, audio/`preserve_source`
change, push or release.
