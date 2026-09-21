# W3-3 Omni Source Evidence

Read date: 2026-09-21. Evidence: DOCUMENTATION ONLY, not account/live verification.
Official source: https://ai.google.dev/gemini-api/docs/omni?hl=zh-cn
Displayed page update: 2026-09-18 UTC.

## Retrieval And Provenance

Web tool returned no usable content; Jina failed and direct HTTPS timed out.
The in-app browser initially timed out too, but its agent-created tab later
loaded. A fresh accessibility snapshot exposed the official page, and selecting
its REST tab exposed request examples. This successful read supersedes the
temporary retrieval blocker, not the actual protocol qualification gates.

The Chinese page warns that its prose is AI-translated. Code field names below
come from displayed Python and REST examples. This file paraphrases observed
facts and records locations; it does not copy example media, prompts or the
whole page. No keys, account pages, model requests or media uploads were used.

## Observed Facts

| Page anchor | Documented fact | GenBox consequence |
| --- | --- | --- |
| `edit_your_own_videos` | Python uploads through Files, waits while PROCESSING, rejects FAILED, then sends video `uri` and text to Interactions | Source edit needs a qualified owned-upload lifecycle |
| `edit_your_own_videos`, REST tab | POST `/v1beta/interactions`; input contains a `user_input` item whose `content` contains video `mime_type`/Base64 `data` and text | Neither top-level `input_video_file_id` nor synthetic `file_` handles are a documented wire form |
| `tasks-parameter` | Task is nested under `generation_config.video_config.task`; `edit` is one enumerated value, optional | No fabricated top-level task field |
| `rest_response_schema` | Root `id`, `status`, `model`, `object`, `steps`; video is in a `model_output` step's content, with `type`, `mime_type`, `data` | SDK `output_video` is not the raw REST response |
| `retrieving_videos_with_an_uri` | URI output exists; files become ACTIVE before download; GET interaction can instead return inline Base64 | Do not assume a URI persists on readback |
| `limitations` | Uploaded edit/extension input maximum 10 seconds; uploaded editing unavailable in EEA/Switzerland/UK | Local selection limit has documentary support; account eligibility remains unverified |
| `limitations` | Voice editing and uploaded audio references unsupported | No audio-edit capability |
| `prompting-audio` | Model attempts an appropriate soundtrack by default | Does NOT qualify silence or strict preserve_source |
| `prompts-for-editing` | Simple edit instructions recommended | Do not silently rewrite the reviewed canonical text |
| `best-practices` | Synchronous background=false/store=false/stream=false discussed; without storage there is no follow-up previous_interaction_id | Stateless and stateful execution have different privacy/transport requirements |

Only the documented completed-inline-MP4 response subset is implemented in
`video_workbench/ai/omni_wire.py`. It fails closed on unknown envelope fields,
output URI, alternate MIME, multiple videos or non-completed status. Ignored
input/thought content may contain a URI but is never accessed or returned.
This is intentionally narrower than the entire API.

The page's URI shell example accesses `output_video.uri`, while its explicit
REST-schema note directs REST callers to `steps`. Do not use that inconsistent
shell expression as authority for the parser.

## Not Established By This Read

- A deterministic silence switch, exact duration/FPS or source-canvas guarantee.
- Current account, location, quota, retention/cleanup or pricing qualification.
- Complete Files upload/readback schema, error/idempotency/cancel guarantees.
- Authorized selected-interval media preparation and upload receipt binding.
- Candidate decode, output-policy qualification, adoption or online quality.

The parser's 4 MiB decoded limit and 64 KiB JSON overhead allowance are local
test budgets, not vendor limits. Responses must already be bounded bytes;
no transport or streaming claim follows. Synthetic output is deliberately
not valid MP4; MIME is only declared. Native candidate qualification remains
mandatory and unchanged.

## Offline Lifecycle Checkpoint (2026-09-21)

The approved offline packet now contains `video_workbench/ai/omni_fixture.py`.
It is an explicitly injected callback fixture over the existing `AIRunner`;
it is not an HTTP client, provider registration, upload implementation or
Google DTO. It covers only the bounded local states needed to exercise the
documented lifecycle:

- Files-like `PROCESSING -> ACTIVE` and `FAILED` handling;
- one submit boundary with opaque in-memory handles;
- `in_progress -> completed|failed` polling;
- the already-qualified inline `steps -> model_output -> video` parser;
- upload failure before submit, submission uncertainty without retry, and
  post-submit failure without candidate publication.

The fixture preserves existing task uncertainty and private-candidate
handoff semantics. It does not prove the vendor's upload state names,
idempotency, cancellation, retention, account/region availability, output
quality, silent output or strict `preserve_source`. Those remain unqualified.
The fixture's handles, status envelope and byte limits are local test
vocabulary, not provider wire claims.

The Omni-specific handoff test also verifies the local path from a bounded
inline result to a private candidate and then requires an explicit
`accept_candidate` call to create a separate populated project. The source
project bytes remain unchanged and the candidate is marked accepted only after
that explicit operation. This is fixture-verified local behavior, not online
model evidence.

Focused command:

```text
python -m pytest -q tests/test_video_workbench_ai_omni.py tests/test_video_workbench_ai_omni_wire.py tests/test_video_workbench_ai_omni_fixture.py tests/test_video_workbench_ai_contracts.py tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_isolation.py -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **457 passed in 15.86s**. This is scoped offline evidence, not W3-3
acceptance or online capability.

The follow-up safety-only additions cover polling exhaustion, oversized and
wrong-MIME inline results, and provider-marker redaction. The focused
Omni fixture/wire command then passed **140 tests in 16.11s**. No production
code, DTO, provider registry or audio behavior changed in this increment.

The subsequent Omni-specific private-to-adoption journey passed **17 fixture
tests in 23.92s**. Its first assertion failure was a test-field mismatch and
was corrected without production changes.

Frozen-source repository regression after checkpoint `87b48d8`:

```text
python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **3837 passed in 2277.29s (37:57)**, no failures/skips. This is
cross-phase local regression evidence only; W3-3 remains partial and no live
provider capability is claimed.

## Next Work

Continue approved W3-3: pin Files/Interactions reference schemas, map
selected-media authorization to wire receipts, and prove output-policy
compatibility before enabling a profile. Preserve strict preserve_source/
silent rules. No stripping, mixing, retiming or policy changes without a
separately approved proposal.
