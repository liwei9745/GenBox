# WB-3 W3-3 Provider Qualification Proposal

Date: 2026-09-21. Revision: 0.1. Status: PROPOSAL; no live adapter enabled.
Parent contracts: [provider contract](VIDEO-WORKBENCH-PROVIDERS.md),
[W3-2 API contract](VIDEO-WORKBENCH-W3-2-API-PROPOSAL.md).

## Decision Requested

Approve the bounded W3-3 qualification packet below:

1. qualify one documented online visual-edit profile for `gemini-omni-1.1-flash`
   without enabling it in the application registry;
2. implement only offline request/response fixtures, capability preflight,
   secret-redaction and failure/reconciliation tests;
3. keep `preserve_source` strict and `audio_policy: "silent"` for the first
   adapter packet;
4. do not make a real request, upload private media, install a dependency,
   expose a public route, or change the existing API/schema contract.

Approval does not authorize a paid/live trial. A later W3-5 authorization is
required for any real model call and separately names the model, media,
region/account, privacy disclosure and cost limit.

## Official Evidence Snapshot

Evidence level is **documented**, not fixture-verified or live-verified.
The official Omni page was read on 2026-09-21:

- `https://ai.google.dev/gemini-api/docs/omni`
- model: `gemini-omni-1.1-flash`
- REST surface: `POST /v1beta/interactions`
- documented task values include `text_to_video`, `image_to_video`,
  `reference_to_video`, `edit`, and `extend`;
- stateful editing uses `previous_interaction_id` for iterative edits;
- uploaded-video editing is documented through the Files API, with an input
  video and text instruction;
- the page documents simple edit prompts and a “keep everything else the same”
  instruction pattern;
- the page documents uploaded-video editing restrictions, including a maximum
  upload duration of 10 seconds, regional unavailability in EEA/Switzerland/
  UK for uploaded-video edit/extension, and no voice editing;
- generated audio is part of the documented model behavior. This proposal
  does not adopt generated audio and keeps GenBox's existing silent first
  adapter output policy.

These statements establish a candidate wire profile only. They do not prove
GenBox's account, region, endpoint, quota, result bytes, privacy retention or
visual quality.

The current Veo documentation is retained as a generation/reference
comparison, not as evidence for source-video editing. A model-list entry,
image-to-video support or video-understanding support cannot promote a profile
to `video_edit`.

## Proposed Profile

| Field | Proposed value | Evidence |
| --- | --- | --- |
| `adapter_id` | `google-omni-interactions` | local proposal |
| `provider_id` | `google` | existing provider identity |
| `model_id` | `gemini-omni-1.1-flash` | official documentation |
| `operation` | `video_edit` | documented `edit` task and uploaded-video workflow |
| `readiness` | `experimental` | no fixture/live qualification yet |
| source role | exactly one `source_video` | mapped from GenBox canonical intent |
| initial duration bound | `<= 10s` uploaded selected interval | documented restriction |
| references | none in first adapter packet | reduce unqualified combinations |
| transport | async-capable interaction with Files API input | documented surface; exact adapter mapping pending |
| output | private candidate, silent policy at GenBox boundary | local contract, not provider claim |
| cancellation/reconciliation | unavailable until fixture contract is proven | fail closed |

The ten-second bound applies to the selected interval sent to the provider,
not to the original source asset. Long-source admission and local interval
selection remain intact.

## Canonical Mapping

The adapter must receive only the reviewed canonical intent:

```text
source_video + selected interval
instruction + target_description
preserve/changes
provider/model/capability revision
validated adapter options
consent and idempotency context
```

The adapter compiles this into a provider-owned request:

```text
Files API upload of the selected source interval
Interactions API request with model and edit task
text instruction containing only reviewed user intent
```

No browser-supplied URL, filesystem path, credential, remote handle or
provider JSON is accepted. Provider handles remain private and never appear in
ordinary task, history or diagnostic projections.

`preserve_source` remains local retention semantics. “Keep everything else the
same” is a prompt hint, not a guarantee and not a replacement for the local
preservation contract.

## Offline Qualification Packet

### Fixture and DTO work

- pin sanitized request/response fixtures for upload, interaction creation,
  polling/readback, inline video result, provider error and timeout-after-submit;
- map provider states to existing safe task states and reason codes;
- verify that only allowlisted fields are serialized;
- keep the application provider registry empty;
- use no new runtime dependency until a separate dependency review.

### Required tests

1. canonical prompt and reviewed target compile to one deterministic request;
2. source interval is bounded to the documented ten-second candidate profile;
3. invalid MIME, size, duration, role and stale capability fail before upload;
4. no credentials, private URLs, prompts or source paths enter ordinary logs;
5. upload failure does not submit; submit uncertainty does not retry;
6. polling never creates a second submission;
7. malformed, oversized, wrong-MIME or wrong-owner output is rejected;
8. provider output is retained as a private candidate until explicit adoption;
9. strict `preserve_source` and silent GenBox output policy remain unchanged;
10. region/account/documentation mismatch returns unavailable or experimental,
    never a selectable verified profile.

### Evidence labels

Every result must be labeled separately:

| Label | Meaning |
| --- | --- |
| `documented` | stated by the official source |
| `fixture_verified` | proven by offline adapter tests |
| `live_scoped` | one explicitly authorized real operation |
| `verified` | only the tested operation/input profile, never the whole model |

## Non-goals and blockers

- no real Google request or private upload;
- no generated-audio adoption, source-audio mixing or audio contract change;
- no browser UI or public API exposure;
- no automatic fallback to Veo, Runway or another provider;
- no claim that Omni supports every Omni-Video research task;
- no claim that an offline fixture is online model success.

The main blocker after this proposal is exact transport qualification: the
provider's current interaction/file lifecycle, retention, quota, regional
availability and output delivery must be confirmed for the user's account
before W3-5. If any of those require a contract or DTO change, stop and submit
that change separately.

## Next Gate

After approval of this proposal, implement only the offline adapter boundary
and fixtures, then run focused security/contract tests. W3-4 UI work starts
only after those tests and independent review pass. W3-5 live use remains a
separate human approval gate.
