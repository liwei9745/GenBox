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

## Next Work

Continue approved W3-3: pin Files/Interactions reference schemas, map
selected-media authorization to wire receipts, and prove output-policy
compatibility before enabling a profile. Preserve strict preserve_source/
silent rules. No stripping, mixing, retiming or policy changes without a
separately approved proposal.
