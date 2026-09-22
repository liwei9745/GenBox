# UA-3 Offline Edit Handoff Evidence

## Bounded Billing-Risk Permit Path — 2026-09-22

The user-confirmed bounded billing-risk decision is wired for the editing
channel only as an offline admission path. `W35CostEvidence` still accepts the
original verified account-hard-stop route. Without that evidence it requires a
channel-specific `BoundedBillingRiskApproval(channel="editing")` tied exactly
to the independent `$5.00` editing estimate cap, while retaining verified price
card and worst-case evidence. No account-side cap is fabricated, and the
understanding approval cannot be reused for editing.

The path was exercised only with synthetic values. It did not read a Key,
construct a live Provider, upload media, send an Interactions request or create
a fee. The `$5` value remains an application estimate cap and the accepted
risk is not a strict invoice ceiling. Real editing remains blocked until a
real accepted understanding result, fresh exact authorization and external
protocol/output/retention/cleanup evidence exist.

## Live-preflight canvas and delivery tightening

The official Omni guide documents named output resolutions (`360p`, `720p`,
`1080p`, `4k`), `16:9`/`9:16` aspect ratios, a 720p default, and URI delivery
for larger output. It also states that video output generates audio by default.
Those facts do not prove exact output dimensions or silence for this product.

The offline W3-5 preflight now accepts only source canvases that map to one
standard named resolution and ratio: landscape or portrait 360p, 720p, 1080p
or 4k. It explicitly requests the matching resolution/ratio and `delivery=uri`
with `background=false`, `store=false` and `stream=false`. Any non-mappable
canvas is rejected before credential access or transport construction.

This is a request-boundary correctness improvement, not live compatibility
evidence. The downloaded bytes still must fully decode and exactly satisfy the
existing duration, canvas, codec and `audio_policy=silent` checks. An audio
track, changed canvas or other policy mismatch remains private and cannot be
adopted; no stripping, mixing, resampling or prompt-based exception exists.

Focused preflight/handoff verification:

```text
py -m pytest -q tests/test_video_workbench_ai_google_w35.py \
  tests/test_video_workbench_ai_ua3_handoff.py
84 passed in 31.87s
```

Frozen-source full regression for this tightening:

```text
py -m pytest -q --junitxml=artifacts/ua3-preflight/full-regression.xml
4202 passed, 1 warning in 1842.04s (0:30:42)
exit 0
JUnit: tests=4202, failures=0, errors=0, skipped=0
```

The local log, XML, exit code, run metadata and source hashes are retained in
`artifacts/ua3-preflight/`. The warning remains the existing pytest JUnit
xunit2 `record_property` compatibility warning in the full render envelope.

Official evidence reviewed 2026-09-22: Google AI for Developers Omni guide,
Gemini Omni Flash model page, Files API and Gemini API pricing. Price-card
rates and maximum video duration still do not establish an enforceable total
invoice ceiling or account hard stop. The live cost gate therefore remains
closed.

UA-3a-c were user-approved for isolated offline implementation only. This
checkpoint does not authorize or perform a real Google request, credential
read, private upload, Provider registration, charge, push or release.

## Delivered offline capability

- One narrow non-fixture edit profile shape is recognized only for
  `google-omni-interactions` / `gemini-omni-1.1-flash`, with documented or
  live-scoped evidence, Files-backed upload, MP4 output, preserved canvas and
  silent output policy. Other non-fixture edit profiles remain rejected.
- An accepted `live_scoped` understanding result can be revalidated into a
  separate edit plan. Exact analysis revision/digest, source/project/clip,
  references and current profile must still match. Fixture or manual results
  cannot be relabeled as real analysis.
- The first edit input remains a complete server-owned silent H.264 MP4 of at
  most ten seconds. Subranges, audio-bearing inputs, references and mismatched
  bytes are rejected before an upload callback.
- Analysis acceptance is not edit authorization. The edit plan receives a
  separate consent and task. Reusing the same consent returns the existing
  task and never creates another submit.
- `EditAuthority` and `ControlledOmniEdit` are explicit isolated injection
  points. No transport factory is called until the runner has durably written
  `state=uploading` and `upload_boundary=possible`. The one-use in-memory grant
  is consumed before construction of the server-owned W3-5 transport.
- The W3-5 transport still owns its independent persistent journal, cost
  permit, Files ACTIVE check, one upload, one Interactions submit, bounded
  result receive and owned input cleanup. Unknown upload/submit state is
  terminal and is never automatically replayed.
- Valid output enters the existing authenticated private candidate pipeline.
  Preview does not adopt it. Explicit acceptance creates a new project and
  leaves the source project and source bytes unchanged. Existing strict media,
  canvas, duration and silent-audio qualification remains authoritative.

The ordinary application does not register this adapter or profile. Default
profiles remain empty, so the normal UI continues to report AI understanding
and editing as unavailable. The offline end-to-end test uses synthetic keys,
`httpx.MockTransport` and a public repository fixture; it is not evidence of
Google compatibility, edit quality, output silence, retention, cleanup or
billing behavior.

## Verification

Focused UA-3 package:

```text
py -m pytest -q tests/test_video_workbench_ai_ua3_handoff.py
10 passed in 24.16s
```

The tests cover narrow profile/provenance admission, missing isolated root,
manual/fixture laundering rejection, stale consent invalidation, restart
reconciliation, durable-boundary-before-factory ordering, one upload/submit,
ACTIVE readiness through the existing W3-5 mock, private candidate creation,
explicit accept, cleanup, submission-unknown no-retry behavior and factory
failure before source access.

Affected AI/W3-5/browser/candidate regression:

```text
678 passed in 665.41s (0:11:05)
```

Frozen-source full regression:

```text
py -m pytest -q --junitxml=artifacts/ua3-offline/full-regression.xml
4193 passed, 1 warning in 1968.01s (0:32:48)
exit 0
JUnit: tests=4193, failures=0, errors=0, skipped=0
```

Evidence files are local under `artifacts/ua3-offline/`: log, XML, exit code
and run metadata. The single warning is the existing pytest JUnit xunit2
`record_property` compatibility warning in the two-minute render envelope.
Review method is author static review plus focused/affected/full regression,
not an independent reviewer audit.

## Remaining blockers

- No real understanding result has been accepted; UA-2 transport/model quality
  and provenance remain externally unverified.
- No real edit credential, upload or model request is enabled. There is no
  normal UI or default dispatcher registration for the controlled adapter.
- Exact account/region eligibility, current Files/Interactions compatibility,
  named-resolution output behavior, silence, edit quality, retention and
  remote cleanup require a separately authorized live trial.
- W3-5's application cap and `verified` declarations are not a billing hard
  stop. The price card, worst-case estimate and effective account-side control
  remain required; a <=5 USD invoice cannot currently be technically
  guaranteed.
- Source audio, selected-range packaging, transcoding, mixing, resampling and
  any `preserve_source` change remain out of scope.

## Recovery

Resume from the latest local checkpoint recorded in `docs/STATUS.md`. Verify HEAD and
status, preserve the four `tmp-debug-media*` directories, and read this file
with the UA-3 proposal. Do not repeat the accepted offline implementation or
full regression. The next package must be a separate evidence/authorization
decision for one real understanding or edit attempt; real Key access, upload,
fees, Provider activation, push and release remain blocked until explicitly
approved.
