# W3-5 Live Attempt Preflight

Date: 2026-09-21. State: **BLOCKED BEFORE UPLOAD**.
Worktree: `GenBox-wb1-20260918`. Resume base: `d136a6e`.

## Authorization And Actual Outcome

USER-CONFIRMED: one synthetic silent H.264 source interval <=10 seconds,
one Files upload and one Interactions submission, USD 5 total ceiling,
private candidates only, no automatic retry/adoption/provider switch.
Stop immediately if the cost cannot be confirmed. This authorization was
not consumed: no authenticated Google HTTP request was sent by this continuation.

| Stage | Result |
| --- | --- |
| Source preflight | PASS: MP4/H.264, 198310 bytes, 2.000000 s, 640x360, 30 fps, one video stream, no audio |
| Source complete decode | PASS: FFmpeg exit 0 |
| Intended source interval | [0, 2000000) microseconds, entire approved synthetic fixture |
| Cost admission | BLOCKED: no verified total-charge bound |
| Files upload / Interactions submit | NOT RUN / NOT RUN |
| Remote status polling / result receive | NOT RUN / NOT RUN |
| Output format/duration/canvas/decode/silence | NOT AVAILABLE; no generated output |
| Private candidate | None created |
| Original project | Not accessed or changed |
| Remote cleanup | Not needed for this continuation: no remote resource created |
| Local live-test cleanup | No live-test temporary video or response file created |
| Charges caused by this continuation | USD 0: no model/file API calls, not an account-wide billing claim |
| Account quota / billed usage | UNVERIFIED; not queried |

Pre-existing untracked `tmp-debug-media*` directories were not changed or
included in the checkpoint. No provider secret/configuration was read or
printed in this continuation. Documentation reads used public pages only.

## Rechecked Public Evidence

VERIFIED DOCUMENTATION ONLY via the in-app browser on 2026-09-21:

- `https://ai.google.dev/gemini-api/docs/pricing?hl=zh-cn`,
  `gemini-omni-flash-preview`: input USD 1.50/million tokens, text output
  including thinking USD 9/million, video output USD 17.50/million; the
  displayed 720p approximation is USD 0.10/second. These unit prices alone
  do not bound all tokens or prove the account's actual final charge.
- `https://ai.google.dev/gemini-api/docs/omni?hl=zh-cn`,
  `edit_your_own_videos`: the Files example waits for input processing before
  submission; Python's top-level video/text input is an SDK example, not by
  itself proof of the raw REST body.
- `best-practices`: synchronous `background=false/store=false/stream=false`.
  `retrieving_videos_with_an_uri`: the displayed REST video part includes
  `mime_type` and a `:download?alt=media` URI, unlike the current W3-5 mock.
- `prompting-audio`: soundtrack generation is attempted by default.
  A request for silence is not a guarantee; strict local audio rejection
  remains required and no postprocessing is authorized.

Web retrieval returned no usable content; direct curl and the agent-reach
Jina route failed to connect. Browser documentation read succeeded. No
account access, uploaded media or paid request was needed for these reads.

## Remaining Live Blockers

1. **Cost boundary:** `W35Controller.arm` accepts an arbitrary caller estimate,
   not a verified upper bound. There is no usage/billing reconciliation, and
   rounding before comparison can admit a fractional amount above the cap.
   Never enter a guessed estimate just to unlock execution. Require a verified
   conservative bound over all charged categories or a confirmed hard spending
   control. A budget alert or short input duration alone is insufficient.
2. **Response lifecycle:** `submit()` discards the synchronous body except its
   ID, and callbacks subsequently GET an interaction requested with `store=false`.
   Preserve the single POST result; do not change storage consent silently.
   Validate Files ACTIVE before the one submission. Pin raw REST input/output
   shapes using official REST evidence rather than the SDK/mock alone.
3. **Bounded reception:** URI parsing currently rejects the documented
   `mime_type` plus download-URI form. HTTP `.post/.get` eagerly loads bodies
   before the local iterator-size check; a streaming bound needs offline
   verification. Do not loosen candidate MIME/decode/duration/canvas/audio rules.
4. **Cleanup and interruption:** no remote DELETE/cleanup journal is currently
   implemented in this transport. Permits/counters are only in memory and the
   controller can be re-armed after consumption. Resolve durable single-attempt
   admission and safe owned-file cleanup/recovery before live execution; do
   not record raw handles in public status/docs or delete unrelated remote files.

These are execution blockers, not a request for new audio/DTO capabilities.
No live failure has occurred because execution stopped before side effects.

## Scoped Changes And Tests

The inherited payload draft remains offline-only. Fixed one stale payload
assertion, pinned preflight/submission/receipt to `gemini-omni-flash-preview`,
and preserved `parse_inline_response`'s prior default model boundary while
allowing an explicit W3-5-only parser argument. No default provider, browser
route, old generation path or preserve_source behavior changed.

Initial related run: **1 failed, 43 passed in 5.59s** (stale assertion).
Final command:

```text
python -m pytest -q tests/test_video_workbench_ai_google_w35.py tests/test_video_workbench_ai_omni.py tests/test_video_workbench_ai_omni_wire.py tests/test_video_workbench_ai_omni_fixture.py -W error::pytest.PytestUnhandledThreadExceptionWarning
158 passed in 19.37s
```

Python compilation of both changed modules and the W3-5 test passed.
Diff whitespace validation passed after removing a Markdown trailing-space
issue. The checkpoint includes only the three source/test files and three
sanitized documentation files, not configuration, credentials or runtime data.

Source checks:

```text
ffprobe -v error -show_entries format=format_name,duration,size:stream=codec_type,codec_name,width,height,r_frame_rate -of json tests/fixtures/video_workbench/cfr-h264.mp4
ffmpeg -v error -xerror -nostdin -i tests/fixtures/video_workbench/cfr-h264.mp4 -map 0:v:0 -f null -
```

This is scoped local regression, not a new full-repository acceptance.
Do not enable the Provider. Resume with bounded offline fixes/evidence for
the blockers, preserving the exact one-shot scope and USD 5 stop condition;
never replay automatically on a process/session restart.
