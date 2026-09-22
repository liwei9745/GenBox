# UA-3 Offline Edit Handoff Evidence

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
  generated output bounds, silence, edit quality, retention and remote cleanup
  require a separately authorized live trial.
- W3-5's application cap and `verified` declarations are not a billing hard
  stop. The price card, worst-case estimate and effective account-side control
  remain required; a <=5 USD invoice cannot currently be technically
  guaranteed.
- Source audio, selected-range packaging, transcoding, mixing, resampling and
  any `preserve_source` change remain out of scope.

## Recovery

Resume from the local checkpoint recorded in `docs/STATUS.md`. Verify HEAD and
status, preserve the four `tmp-debug-media*` directories, and read this file
with the UA-3 proposal. Do not repeat the accepted offline implementation or
full regression. The next package must be a separate evidence/authorization
decision for one real understanding or edit attempt; real Key access, upload,
fees, Provider activation, push and release remain blocked until explicitly
approved.
