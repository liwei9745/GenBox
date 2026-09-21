# WB-3 W3-5 Google Omni Controlled Preparation

Date: 2026-09-21. Baseline: `a958cea`.
Worktree: `GenBox-wb1-20260918` only.

W3-3 C1/C2 follow-up from `0a055c8`: model identity and authorized-input
callback binding were updated without repeating W3-5 acceptance. The current
follow-up evidence is `VIDEO-WORKBENCH-W3-3-C12-EVIDENCE.md`.

最终状态：**离线修复完成情况待验收，真实调用仍被费用证据与重新授权阻塞**。

Earlier live approval does not override the latest no-request instruction.

## Current Code

- Isolated server-only `google_w35.py`; no legacy Omni image path, default
  Provider registration, public route or browser credential.
- Fixed `gemini-omni-1.1-flash` per the current official Omni documentation;
  Files-backed video plus reviewed text,
  synchronous `background=false/store=false/stream=false`.
- Baseline source: synthetic `cfr-h264.mp4`, 2 seconds, 640x360, 30 fps,
  silent H.264 MP4. Intended interval [0, 2000000) microseconds. No source
  preparation/upload occurred this round.
- Callbacks resolve bytes server-side and recheck the runner's plan/source
  digest, exact interval and compiled instruction. No subrange packager exists:
  partial-source selections are rejected before upload, not sent as the whole
  source. This does not change local UI selection or existing DTOs.
- One logical Files upload (start + finalize), bounded matching-file ACTIVE
  checks, one Interactions POST. Keep the completed response; never GET an
  unstored interaction or retry an uncertain submission.
- Streamed bounded reception: 8 MiB JSON and 4 MiB unqualified output.
  Private candidate qualification retains full decode, ownership,
  duration/canvas and strict silence checks.
- `run_with_transport` owns cleanup. Delete only the confirmed uploaded input,
  once; failed/uncertain cleanup stays `cleanup_pending`.
- Exclusive durable marker blocks replay at the authorized path. Raw handles
  are memory-only. Crash recovery does not guess identities or repeat requests.
- ALL client factories require a valid permit and durable marker before
  invocation. Test injection no longer bypasses these checks.
- Header-only Key; standard current-thread HTTP logs suppressed. Synthetic
  tests check Key, handle, upload URL and raw-error redaction.
- No original-project mutation, automatic adoption/publication, audio mixing,
  resampling, production DTO or `preserve_source` changes.

## Cost Admission Is Not Billing Enforcement

Separate price-card, worst-case and account-hard-stop verification declarations
are mandatory. Missing/unverified/invalid values deny a permit. No rounding
hides fractional overages; worst case and account hard stop must fit USD 5.
Re-arm and repeated consumption are denied.

`verified` means an external verification DECLARATION, not a Google billing
lookup or a technical guarantee. The code does not verify evidence authenticity.
No real declaration has been made; test values are synthetic.

Application counts cannot bound one request's bill. Pricing estimates are not
actual charges; alerts/rate quotas do not necessarily stop spending. No effective
account hard stop or complete worst-case bound is verified here.
**This code cannot technically guarantee a USD 5 bill.** Actual charges need
Google billing/usage reconciliation. Do not develop a billing subsystem or
change account settings as part of this repair.

## Evidence And Stop Point

Historical `eda96ea` W3-5 tests: **55 passed in 4.41s**. Its combined regression,
compilation/whitespace checks, review results and live checklist are recorded in
`VIDEO-WORKBENCH-W3-5-LIVE-PREFLIGHT.md`.

All HTTP execution is synthetic and actual HTTP transport is blocked by a test
guard. No real Google request, paid invocation, credential read, private upload,
Provider activation, push or release occurred.

The three necessary code gaps (synchronous reception, ACTIVE gating and
owned-file cleanup) are offline-repaired/tested, pending acceptance. This does
not prove live wire compatibility, generated silence, output fidelity, remote
retention or Provider eligibility. Keep Provider unavailable.

Complete the final preflight checklist and obtain fresh explicit approval
before any real call. Missing cost evidence keeps admission blocked. Do not
reuse prior authorization on session restart.
