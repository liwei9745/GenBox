# WB-3 W3-3 Provider Qualification Proposal

Date: 2026-09-21. Revision: 0.1, evidence correction addendum.
Status: USER-APPROVED LOCAL PACKET; PARTIAL IMPLEMENTATION, NOT ACCEPTED.
No live adapter enabled. This addendum corrects evidence claims, not scope,
audio policy, API contracts or the user's approval.
Parent contracts: [provider contract](VIDEO-WORKBENCH-PROVIDERS.md),
[W3-2 API contract](VIDEO-WORKBENCH-W3-2-API-PROPOSAL.md).

## Approved Decision

The user approved revision 0.1 with "批准，并继续下一步". The bounded packet is:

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

## Evidence Correction

**EVIDENCE CORRECTION / 2026-09-21:** The preceding revision claimed an
official-page read, exact edit task fields, ten-second vendor limit and
regional restrictions without retaining inspectable evidence. Initial
implementation-time retrievals failed:

- web tool requests returned no usable content;
- Agent Reach/Jina read of the public Omni page failed without content;
- `curl.exe -L --max-time 45 -sS` of the official page timed out after 45003 ms;
- an in-app browser navigation initially timed out.

Public source to recheck: `https://ai.google.dev/gemini-api/docs/omni`.
The same browser tab subsequently loaded. A fresh page snapshot and its REST
tab now provide inspectable documentation evidence; see
[Omni source evidence](VIDEO-WORKBENCH-W3-3-OMNI-EVIDENCE.md) for section anchors,
observed fields, inconsistencies and limits. No credentials, prompts or media
were sent. Do not rely on the earlier summary or fabricated fixture fields
as a wire schema. Complete Files/Interactions lifecycle, retention and output
qualification remain unfinished. Model-list, generation or understanding
support cannot qualify source-video editing.

The ten-second selected-interval limit is retained as the approved local
envelope and was confirmed in the recovered page's limitations section.
Current code's byte,
dimension and MIME limits are GenBox-local constraints, not provider claims.

## Proposed Profile

| Field | Proposed value | Evidence |
| --- | --- | --- |
| `adapter_id` | `google-omni-interactions` | local proposal |
| `provider_id` | `google` | existing provider identity |
| `model_id` | `gemini-omni-1.1-flash` | candidate identity; wire qualification pending |
| `operation` | `video_edit` | intended operation, not an execution grant |
| `readiness` | `unavailable / missing_evidence` | only tests explicitly inject experimental fixtures |
| source role | exactly one `source_video` | mapped from GenBox canonical intent |
| initial duration bound | `<= 10s` selected interval | local envelope; recovered official limitations agree |
| references | none in first adapter packet | reduce unqualified combinations |
| transport | async synthetic fixture, no network implementation | exact adapter mapping pending |
| output | duration/audio/canvas unknown | do not declare vendor silence or preservation |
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

The intended future adapter flow, still subject to exact source qualification:

```text
Files API upload of the selected source interval
Interactions API request with model and edit task
text instruction containing only reviewed user intent
```

No browser-supplied URL, filesystem path, credential, remote handle or
provider JSON is accepted. Provider handles remain private and never appear in
ordinary task, history or diagnostic projections.

Correction: `preserve_source` is the strict AUDIO policy defined by W3-2
section 8, not merely original-file retention. It requires both tracks absent
or matching canonical decoded PCM, native sample rate/layout/count and exact
timeline alignment. Original-file retention is a separate invariant.
`silent` requires no audio in the candidate. No local stripping, mixing,
retiming or prompt-only promise can satisfy that requirement by substitution.
If an online profile cannot establish the approved output requirements, it
remains unavailable; a different audio policy requires a separate proposal.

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
2. source interval is bounded to the approved ten-second local test profile;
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

The current W3-3 blocker is exact protocol/output qualification for an online
adapter. The W3-4 offline UI substage is separately accepted under G1 and is
not blocked by this remaining online gate. Account and live quality validation
remain W3-5.
If protocol/output qualification requires a contract or DTO change, stop that
change and submit it separately.

## Implemented Subpacket

`video_workbench/ai/omni.py` is explicitly synthetic offline scaffolding:

- unavailable profile by default, no evidence or runtime registration;
- exact test-only profile, trusted-context preflight reused from W3-1;
- source/clip/revision/digest/ownership checks and exact interval binding;
- metadata selection plan, not a media file or upload authorization;
- deterministic literal reviewed intent, not a Google wire request;
- strict synthetic receipt IDs, task correlation, types, fields and byte cap;
- no network, credentials, media opening, conversion or audio processing.

Synthetic handles start with `fixture_`; they are NOT Files API identifiers.
Response metadata validation is not media decoding, candidate authorization,
polling, upload, submit-once or recovery evidence. Existing A1 tests retain
their scope and are not reclassified as Omni transport tests.

`video_workbench/ai/omni_wire.py` additionally implements the documented
completed-inline-MP4 response subset with a local byte budget, duplicate-key
rejection, exact root/step shape, task correlation and strict Base64 decoding.
It discards private input/thought echoes and rejects output URI rather than
fetching it. Returned bytes are explicitly unqualified; no native decode,
ownership/adoption or runtime dispatch is granted.

`video_workbench/ai/omni_fixture.py` now supplies a test-only lifecycle harness
around the existing `AIRunner`. It covers local Files-like processing states,
one submit boundary, bounded polling, inline-result parsing, upload failure,
submission uncertainty and post-submit failure. Opaque `fixture_` handles are
in-memory test values only; no provider identifiers, URLs or credentials are
accepted. Successful bytes still enter the existing private candidate
qualification path and are not automatically adopted.
The dedicated Omni fixture journey also verifies that only an explicit
`accept_candidate` creates a separate populated project; the source project
is not overwritten.

The discarded first draft passed 14 tests (and 325 combined) but incorrectly
suggested wire qualification, declared silent/preserved outputs and omitted
full selection binding. Those counts are not final acceptance evidence.
Its initial 3 failing test assertions were also superseded. The corrected
combined Omni/contracts/API suite passed 403 tests in 4.72s. Independent
review then found mapping-shaped source facts were read before normalization;
fixed by reusing the core normalized snapshot after validation. An intermediate
407-pass/8-failure run caught altered error categories when normalizing inside
the resolver; moving normalization after validation fixed them. The resulting
Omni/contracts/API/isolation suite passed 415 in 5.08s.

After adding the wire subset parser, an intermediate run had 444 passes and
two setup errors from very long parametrized IDs on Windows. Explicit short
IDs fixed those. Final five-file command:

```text
python -m pytest -q tests/test_video_workbench_ai_omni.py tests/test_video_workbench_ai_omni_wire.py tests/test_video_workbench_ai_contracts.py tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_isolation.py -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **445 passed in 5.64s**. These are overlapping scoped results, not
a new full-repository freeze or W3-3 acceptance. Independent static review
closed the normalization finding and found no additional wire-subset blocker.
The reviewer did not rerun the suite or verify official sources independently.

The subsequent lifecycle fixture command added twelve focused cases and
re-ran the surrounding Omni/contracts/API/isolation suites:

```text
python -m pytest -q tests/test_video_workbench_ai_omni.py tests/test_video_workbench_ai_omni_wire.py tests/test_video_workbench_ai_omni_fixture.py tests/test_video_workbench_ai_contracts.py tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_isolation.py -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **457 passed in 15.86s**. This closes only the local fixture evidence
gap; it does not qualify the Google Files/Interactions transport, output
policy, account, region, pricing, retention, cancellation or live quality.

Follow-up safety-only cases for polling exhaustion, oversized/wrong-MIME
inline output and provider-marker redaction passed in the focused Omni
fixture/wire run: **140 passed in 16.11s**. This increment changed tests only.

The Omni fixture's private-candidate-to-explicit-adoption journey passed
**17 tests in 23.92s**. This remains local fixture evidence and does not
qualify online provider output or adoption.

Frozen-source repository regression after checkpoint `87b48d8`:
**3837 passed in 2277.29s (37:57)** with no failures/skips under
`python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning`.
This is local cross-phase regression evidence and does not change the
partial/unavailable status of the Omni profile.

## Next Gate

Reuse the already-approved W3-3 scope; do not request its approval again.
Resume from the recovered official evidence ledger, qualify remaining
Files/Interactions/output requirements, then add only source-backed protocol
fixtures and admission/submit uncertainty/polling
tests and candidate handoff; do not invent Google schemas from fixture DTOs.
The C1 offline binding repair is already recorded in the entry audit; the next
qualification work must test the actual server-owned interval preparation
boundary and source-backed request/response fields without enabling the profile.
Independent review and remaining W3-3 evidence are required before any online
adapter qualification or live use. W3-5 remains separately human-authorized.
