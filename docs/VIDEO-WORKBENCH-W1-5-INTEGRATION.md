# W1-5 Integrated Local Acceptance

Date: 2026-09-19. Status: IN PROGRESS.

## Objective

Verify the integrated WB-1 asset/project/UI slice against its frozen contract.
Preserve the existing W1-4 work and local DEV preference. Do not begin timeline,
online editing, production operations or release to bypass an open gate.

Coordinator owns this ledger, measurements, integration tests and authoritative
status alignment. The existing independent reviewer performs a bounded read-only
review of the integrated implementation; no additional implementation agents.
Review covers actual source, not only prior worker summaries.

## Evidence Plan

| Case | Required local evidence | Current result |
| --- | --- | --- |
| VA-01 | Project API/schema/concurrency/process recovery plus browser save/reopen/conflict | PASS local scope; no power-loss claim |
| VA-02 | File picker/drop, bytes/hashes, interruption/idempotency/source retention | PASS observed safety; unknown job-ID discovery unavailable |
| VA-03 | Exact-ID/digest-bound registration, pagination, lazy previews and object-URL lifecycle | PASS local scope |
| VA-04 | Frozen codec/timing/boundary/timeout/storage-fault fixtures | PASS frozen tests and physical staging byte limits; maximum-size decode / broader corpus NOT RUN |
| VA-12 | Local cancellation/termination, leases and confined cleanup | PASS observed safety; operator-assisted orphan repair NOT RUN |
| VA-13 | Production auth/CSRF, identity/path guards and sanitized local responses | PASS local tests/review; deployment log redaction NOT RUN |
| VA-15 | Current local workflows across four viewports, keyboard/focus and truthful states | PASS local shell; timeline controls NOT RUN |
| VA-20 | Reproducible warm shell open and metadata-only library baseline | PASS shell measurement; full frozen timeline envelope NOT RUN |

Later-phase VA-05 through VA-11, VA-16 through VA-19, timeline interaction,
timeline proxy seek, export timing and A/V sync remain NOT RUN. Existing
generation tests are compatibility evidence, not online-edit acceptance.

## Measurement Boundary

`tests/test_video_workbench_acceptance.py` uses real local APIs and synthetic
media: 20 deterministic 1920x1080 PNG assets plus manifest WAV audio, 21 project
references and 42 library candidates. Record fixture digests, runtime/cache
identity, ten warm opens and five warm library-page loads after warm-up.

The measured project is a schema-1 shell with zero clips, not the frozen
two-minute / 20-clip timeline. It measures the current usable-control budget
of two seconds without full media decoding. It does not waive or replace the
later timeline performance envelope. Library latency is descriptive; no new
unapproved hard limit is introduced.

## Known Limits To Review

- Accepted import with a lost response before the job ID reaches the browser
  is not automatically discoverable. No automatic POST replay occurs.
- Unknown pre-journal remnants are retained, never guessed and deleted.
- Maximum-size decoding/HTTP transfer, broader hostile-media corpora, native POSIX,
  power-loss durability and packaged-client verification are not implied by
  synthetic Windows source tests.
- The optional no-login service is a synthetic loopback-only lab, not the
  production app. Real media/configuration and the original service are untouched.

## Resume

Use checkout `GenBox-wb1-20260918`, branch `codex/wb1-baseline-20260918`.
Read STATUS, this packet and actual Git state. Preserve the four existing
`tmp-debug-media*` directories. Update case results only from completed commands
and independent review. Keep this packet IN PROGRESS when evidence is missing.

## Measured Local Baseline

VERIFIED on 2026-09-19, using:

```powershell
python -m pytest tests/test_video_workbench_acceptance.py -q -s -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: `1 passed in 17.51s`.

- Windows build 19045, Python 3.14.3, Chromium 145.0.7632.6, 1440x900.
- Intel Core i5-13400, 10 cores / 16 logical processors, 15.6 GiB RAM.
- Test temporary storage: NVMe SSD; repository/fixture storage: SATA SSD.
  Verified through `Get-CimInstance`, `Get-Partition | Get-Disk` and
  `Get-PhysicalDisk`, without recording machine or disk serial identities.
- FFmpeg and ffprobe `7.0.2-full_build-www.gyan.dev`.
- Warm filesystem/browser cache after one excluded iteration; loopback-only
  actual API, no provider discovery or online media.
- Warm open samples (ms): 197.35, 210.40, 223.93, 199.31, 203.39, 101.81,
  193.78, 133.62, 196.62, 201.85. Nearest-rank p95: **223.93 ms**.
- Library page samples (ms): 164.49, 171.45, 156.84, 161.03, 174.17.
  Nearest-rank p95: **174.17 ms**. Zero unselected preview requests; exactly
  one after explicit candidate selection.

The test writes all input digests and samples to its temporary
`w1-5-shell-measurements.json` and prints them for reproducibility. The still
recipe is fixed in source; the audio digest is checked by the fixture manifest.
No timeline/seek/export or cold-cache performance claim follows from this result.

## Integrated Review And Repair

Independent initial review ran 381 backend tests (`381 passed in 84.56s`) and
reproduced a P2 issue: import/proxy jobs could publish a terminal outcome before
cleanup, causing the browser to stop polling and miss subsequent cleanup errors.

The fix keeps the durable crash-recovery outcome but projects `running/cleanup`
while the job still has an active owned worker. This reuses frozen state/stage
values; it does not add DTO fields or weaken deletion/lease guards. Published
assets remain available on cleanup failure.

Evidence:

- `tests/test_video_workbench_jobs.py`: `14 passed in 9.51s`.
- Delayed-cleanup browser test: `1 passed in 6.36s`; UI stays nonterminal until
  cleanup settles, then exposes failure while retaining the published asset.
- Lost accepted-response test: `1 passed in 3.93s`; actual API receives one
  upload, a test fetch wrapper hides its response, and refresh does not replay
  the POST. Completed assets appear, but unknown job IDs are not auto-discovered.
  This is client-response-loss fault injection, not physical network-failure proof.
- Independent final recheck ran the job suite, delayed-cleanup browser test and
  performance test: **`16 passed in 33.04s`**, no skips, no residual correctness
  finding in the fix.
- Reviewed `assets.py` SHA-256:
  `4622537C6F243457F56E09FAE8E342166B8976A63195209317B745FF51EEF6E3`.

Review baseline: `f057e477f8de623a785944759b8da8b084d9520b` plus the preserved
W1-4/W1-5 working-tree changes, not a newly published integrated commit.
Final-source scoped command:

```powershell
$suites = (Get-ChildItem tests/test_video_workbench*.py).FullName
python -m pytest @suites tests/test_setup_security.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **`461 passed in 225.54s`**. This includes all workbench modules and
setup security on the final cleanup fix, including final browser regressions.
The whole-repository run started before that fix reported
**`2257 passed in 485.11s`**; do not describe it as a final-source whole-suite
rerun. Compilation and diff checks pass. A local checkpoint preserves the
reviewed source and documents; no push/release or service restart occurred.

## Next Gate

W1-5 remains IN PROGRESS, not whole-phase acceptance. Resolve the remaining
evidence matrix (maximum-size decode/HTTP transfer, broader hostile-media corpus,
operator recovery and deployment-log verification), and reconcile the frozen
two-minute timeline performance envelope with its WB-2 dependency through an
explicit contract decision. Do not silently weaken that envelope or begin WB-2
to avoid it. The next safe work is additional local boundary/recovery evidence,
followed by final-source whole-suite verification and stable-checkpoint review.

## Physical Byte Admission Checkpoint

On 2026-09-19:

```powershell
python -m pytest tests/test_video_workbench_physical_limits.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **`8 passed in 5.75s`**, zero skips. Uses default frozen limits and
actual disk writes, not mocked sizes or lowered test limits: 64 MiB PNG-suffix
input, 512 MiB MP4/WAV-suffix input, and a 1 GiB two-file batch, each at the
limit and one byte beyond. Memory input is streamed in reusable 1 MiB chunks.
Oversize tests verify cleanup; every test verifies reservation release.

These arbitrary synthetic bytes are never decoded or published. This is not
proof that a maximum-size real media file decodes or traverses multipart/browser
upload successfully. Tests explicitly skip if less than 4 GiB of temporary
space is available; skips are not passes.

Read-only reviewer verified test validity and confirmed the prior cleanup fix
is unchanged in checkpoint `fc62967` with its recorded source digest.
No additional reviewer test run is claimed.

The proposed resolution of phase-dependent gates is documented in
`VIDEO-WORKBENCH-W1-5-GATE-DECISION.md`. It requires user confirmation and does
not change the frozen contract or declare WB-2 started.
