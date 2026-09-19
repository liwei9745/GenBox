# WB-2 Local Acceptance

Date: 2026-09-19. Status: PASS, bounded local phase only.
Production source checkpoint: `fd58b6e` on `codex/wb1-baseline-20260918`.
Two subsequently added acceptance-test files do not change production code.
Authority: approved WB-2 extension 0.1 and confirmed W1-5 gate allocation.

## Exact Evidence

1. `python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning`
   -> **2720 passed in 962.57s**, no skips, against `fd58b6e`.
   Replaces the earlier pre-review 2694-test checkpoint for final production
   source coverage. Two later test files were not collected in this run.
2. `python -m pytest -q -s tests/test_video_workbench_render_acceptance.py
   tests/test_video_workbench_restart_browser.py
   -W error::pytest.PytestUnhandledThreadExceptionWarning`
   -> **2 passed in 48.90s**. Same production source, new test-only evidence.
   Initial attempt failed twice because test probe timeouts exceeded the
   frozen ten-second worker limit. Corrected test calls, not production limits.
3. Independent reviewer inspected integrated code, reproduced two P2 defects
   and verified both fixes. A requirement-by-requirement audit identified the
   full-envelope signal/memory and integrated restart gaps; the two added tests
   above close them. Reviewer performed source review, not an independent full
   test run. Earlier backend review and signal-alignment fixes remain recorded
   in W2-3/W2-4 packets.
4. `node --check static/js/workbench.js` and `git diff --check` passed.
   Actual desktop/mobile export screenshots were inspected; four editor
   viewport journeys and keyboard assertions are included in the full suite.

Counts overlap with focused runs and must not be summed into a new suite count.
Synthetic media only, isolated temporary stores and loopback ports. No existing
service was restarted, no user data migrated and no cloud call/upload occurred.

## Requirement Ledger

| Gate | Observed evidence | Result |
| --- | --- | --- |
| VA-01/05: versioned editing | project_v2/project_api/timeline_browser: explicit Save As, schema-1 preservation, video/still/audio editing, range checks, undo/redo, gain/mute, independent audio | PASS locally |
| VA-06: missing sources and conflicts | timeline_browser: missing media retained, compatible explicit relink, invalid replacements rejected, safe saves/conflicts | PASS locally |
| VA-07: deterministic export | render/export_contract/export_browser: fixed profiles, real decoding, immutable plans/revisions, unchanged source hashes, independent derived claims | PASS locally |
| VA-07: full export envelope | render_acceptance: 120 seconds, 20 picture clips, 1080p source, independent audio, 3600 frames, measured tail signals and duration | PASS locally |
| Integrated restart journey | restart_browser: UI external video/audio + library PNG -> arrange/save -> normal backend process exit -> second process/reopen -> real export/preview/full decode; document and all originals retained | PASS locally |
| VA-12: cancellation and recovery | render/export_contract/export_browser: native stop budget, cancel before finalization, cleanup pending, leases, declared staging identity, concurrent poll/close, interrupted journals without rerender | PASS tested local states |
| VA-13: authorization and storage | exact API/auth/CSRF, journal fields/owner/digests, no clobber, corrupted-source isolation, no raw worker errors or private browser persistence | PASS frozen local cases |
| VA-15: UI | four editor viewports and keyboard alternatives; two real export viewports; explicit plan, errors, uncertain submission/auth recovery and publication retry | PASS tested local flows |
| VA-20: warm controls | timeline_performance: ten opens and 100 move/undo/redo actions on full timeline; W2-4 packet records runtime and hashes | PASS scoped sample |
| Independent review | backend and final UI/lifecycle findings fixed and rechecked, missing acceptance scenarios added | PASS scoped review |

## Full-Envelope Measurement

Runtime: Windows 10 build 19045, Python 3.14.3, FFmpeg 7.0.2 full Gyan build.
Same local machine/browser/hardware baseline as W2-4 timing packet.
Fixture: one six-second 1920x1080/30 synthetic source repeated 20 times, plus a
half-second independent audio marker placed at 119.5 seconds. This is not
arbitrary real-world footage or a cold-cache benchmark.

- Actual container duration: **120.000 s**; expected 3600 frames.
- Last video marker: **119.500000 s**; audio marker: **119.5000625 s**.
- Absolute A/V difference: **0.0625 ms**, target <=50 ms.
- Render wall time: **32.16446 s**; no universal speed guarantee.
- Sampled peak RSS: parent **109797376 bytes**, descendants **225263616 bytes**,
  combined **334925824 bytes**, 1002 samples.
- Memory method: requested 20-ms intervals only during renderer invocation;
  live pytest parent plus descendants (native workers/launchers). Shared pages
  may count twice; sampled RSS is not unique memory or a guaranteed true peak.
- Video source SHA-256:
  `e97764bcd28d855b281ec1f05a52e65a926b352fc19ec9efc6d52867874159d5`.
- Audio source SHA-256:
  `157feadda83ef2f827c6154a440608cca334099895ad9c4b495567723e07a54c`.

Both original hashes remain unchanged. Raw `render-acceptance.json` is generated
under pytest's per-test temporary directory. Re-run the test to reproduce;
temporary artifacts are not a durable user-media store.

## Limits And Next Gate

Normal real process restart is verified. Interrupted-export recovery tests
inject persistent states; they are not proof of arbitrary power loss or every
crash window. Packaged platforms, maximum-input decode, broader hostile corpus
and deployment access-log checks remain WB-4 gates.

WB-2 supplies auxiliary preparation/delivery for AI editing. It does not
implement any Omni-inspired semantic editing family, online understanding,
live edit adapter or candidate acceptance. Fixed research mapping remains in
`VIDEO-WORKBENCH-OMNI-ALIGNMENT.md`; no paper code, weights or media were copied.

Next: prepare and independently review WB-3 contracts and bounded packets.
New DTO/storage/consent decisions need user approval before implementation.
Real uploads, paid calls, provider qualifications, production, dependencies
and push/release remain separately gated. Overall AI workbench goal is active.
