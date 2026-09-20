# W3-2 L4 Candidate Acceptance

Date: 2026-09-20  
Status: In progress; local implementation evidence only.

## Scope

This checkpoint covers the local, offline L4 candidate path in the approved
W3-2 contract revision 1.0-rc3:

- bounded ffprobe/ffmpeg decode of edit output;
- private candidate materialization and owner-bound claims;
- decoded timing, container, codec, canvas, pixel-format and audio facts;
- mismatch candidates for complete but policy-incompatible output;
- populated-project acceptance and crash recovery.

No provider call, private upload, public route, dependency installation,
production mutation, push or release is included.

## Evidence Run

Working tree: `GenBox-wb1-20260918`  
Branch: `codex/wb1-baseline-20260918`

Commands executed:

```text
python -m pytest -q tests/test_video_workbench_ai_candidates.py
python -m pytest -q tests/test_video_workbench_ai_records.py tests/test_video_workbench_ai_lifecycle.py tests/test_video_workbench_ai_runner.py
python -m compileall -q video_workbench
git diff --check
```

Results from this continuation:

- candidate suite: **12 passed in 34.38s**
- records/lifecycle/runner regression: **445 passed in 277.61s**
- L1-L4 plus project/export/storage/jobs scoped regression:
  **1156 passed in 311.35s**
- Python compilation: passed
- whitespace check: passed

The candidate suite uses the real local media manager and synthetic fixture
video. It exercises private candidate preview/discard, normal asset isolation,
populated-fork acceptance, source/candidate tamper detection, missing/exact/
conflicting destination recovery, invalid bytes, and a fully decodable policy
mismatch (`av-aac.mp4`) that remains non-accepted.

## Implemented In This Checkpoint

- Actual container identification is derived from ffprobe `format_name`, not
  only the filename extension.
- Unknown streams, multiple video/audio streams, rotation metadata and
  unsupported container families fail closed.
- Candidate facts include frame timestamps and cadence measurements. Acceptance
  checks first PTS, cadence error, integer duration, output policy, and canvas.
- Audio facts are decoded to canonical little-endian binary64 PCM with bounded
  sample hashing. Selected intervals use the shared video timeline and exact
  native sample boundaries.
- `preserve_source` compares selected source/candidate PCM facts rather than
  trusting compressed metadata.
- Private mismatch candidates are not ordinary assets and cannot be accepted.
- Staging cleanup is safe when no stage was allocated.
- Prepared acceptance recovery was exercised through a fresh `AssetService`
  initialization; an exact destination was completed and the candidate became
  accepted without recreating the project.

## Remaining L4/L5 Work

- Add dedicated positive/negative audio-policy fixtures for generated and
  preserved audio, including delayed starts, gaps, overlaps and non-boundary
  intervals.
- Exercise wrong codec/FPS/canvas/pixel-format and VFR outputs with explicit
  assertions for candidate disposition and task state.
- Complete allocation, reservation, quarantine and settlement fault coverage;
  the current scoped run is not the final full-repository regression.
- Add corruption/ownership/restart cases for prepared acceptances and ordinary
  project mutation blocking.
- Perform independent read-only review, fix findings, then run the exact
  L1-L4 scoped regression and L5 integrated local restart/privacy/full suite.

This file intentionally does not claim L4 or L5 completion.
