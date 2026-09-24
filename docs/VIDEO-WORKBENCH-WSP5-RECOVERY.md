# WSP-5 E1 Recovery Guide

Date: 2026-09-24

## Current Checkpoint

The latest local source checkpoint is `7cf9584`. It contains the offline E1
guidance layer and the stage accessibility closeout. The worktree is:

`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`

The four `tmp-debug-media*` directories are intentionally preserved and are
not part of the checkpoint.

## Resume Steps

1. Confirm `git rev-parse HEAD` and `git status --short` in the worktree.
2. Read `docs/STATUS.md` and `docs/VIDEO-WORKBENCH-WORKSPACE-STRATEGY.md`.
3. Run only the affected E1 workspace test when source changes are made:
   `C:\Python314\python.exe -m pytest -q tests/test_video_workbench_workspace_browser.py`
4. Run `node --check static/js/workbench.js` and `git diff --check`.
5. Keep real AI, real Keys, Provider activation, fees, private upload and
   publish disabled.

## LoopX Todo Note

The original E1 Todo used a legacy 29-second validation hook even though the
workspace browser suite takes about 32 seconds. It was superseded through the
legal LoopX lifecycle path using the existing evidence from checkpoint
`7cf9584`; the old command was not rerun and its timeout was not increased.

## Product Boundaries

E1 is a presentation of the existing source, intent, preflight, task and
candidate APIs. It must not automatically authorize, submit, accept, discard,
retry, switch models or hide unknown task state. Do not start live transport or
the full-repository regression as part of this recovery guide.
