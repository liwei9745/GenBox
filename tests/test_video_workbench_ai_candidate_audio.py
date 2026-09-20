"""Decoded synthetic audio qualification, without network or provider calls."""

from copy import deepcopy
from fractions import Fraction

import pytest

from video_workbench.ai import records
from video_workbench.ai.candidates import AICandidateService
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import run_media
from test_video_workbench_ai_lifecycle import rig, OWNER, PROFILE_ID, CLIP, PROJECT_OUTPUT
from test_video_workbench_ai_candidates import (
    candidate_rig, run_candidate, candidate_record,
)


def audio_clip(media, path, frequency=440):
    generated = run_media([
        media.ffmpeg, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=green:s=320x180:r=25:d=1.92",
        "-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000:duration=1.92",
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264",
        "-threads", "1", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-t", "1.92", str(path),
    ], cwd=path.parent, timeout=10)
    assert generated.returncode == 0
    return path.read_bytes()


def audio_project(test_rig, tmp_path, *, policy="preserve_source", schema_version=2):
    payload = audio_clip(test_rig.service.media, tmp_path / "aligned-audio.mp4")
    imported = test_rig.service.import_files(
        OWNER, "audio_source", [("audio.mp4", payload)],
    )
    assert imported["job"]["state"] == "succeeded"
    asset = test_rig.service.asset(OWNER, imported["files"][0]["asset_id"])
    project = test_rig.service.projects.create(
        OWNER, "Synthetic audio candidate", PROJECT_OUTPUT, schema_version=schema_version,
    )
    project["asset_refs"] = [{
        "asset_id": asset.asset_id, "kind": "video",
        "digest": "sha256:" + asset.content_sha256,
    }]
    clip = {
        "clip_id": CLIP, "asset_id": asset.asset_id, "source_in_us": 0,
        "source_out_us": 1_920_000, "duration_us": 1_920_000,
        "timeline_start_us": 0, "playback_rate": {"num": 1, "den": 1},
    }
    if schema_version == 2:
        clip["audio"] = {"muted": True, "gain_milli": 750}
    project["tracks"][0]["clips"] = [clip]
    project = test_rig.service.projects.save(OWNER, project["project_id"], 1, project)
    test_rig.project, test_rig.asset = project, asset
    test_rig.selection = {
        "project_id": project["project_id"], "expected_project_revision": project["revision"],
        "clip_id": CLIP, "source": {
            "asset_id": asset.asset_id, "digest": "sha256:" + asset.content_sha256,
            "source_in_us": 0, "source_out_us": 1_920_000,
        }, "references": [],
    }
    profile = test_rig.workflow.profiles[PROFILE_ID]
    profile["output_rule"]["audio_behavior"] = (
        "preserves_source" if policy == "preserve_source" else "generates"
    )
    digest = records.make_value("profile", profile)["digest"]
    test_rig.workflow.transport_policies[PROFILE_ID]["profile_digest"] = digest
    test_rig.workflow.output_policies[PROFILE_ID].update(
        profile_digest=digest, expected_duration_us=1_920_000,
        canvas={"width": 320, "height": 180}, fps={"num": 25, "den": 1},
        audio_policy=policy, audio={"codec": "aac", "sample_rate_hz": 48000, "channels": 1},
    )
    return payload


@pytest.mark.parametrize("policy", ["preserve_source", "use_generated"])
def test_audio_candidate_qualifies_and_forks_without_changing_original(
    candidate_rig, tmp_path, policy,
):
    payload = audio_project(candidate_rig, tmp_path, policy=policy)
    source_document = deepcopy(candidate_rig.project)
    result, _, _ = run_candidate(candidate_rig, payload)
    assert result["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    assert candidate["facts"]["audio"]["sample_count"] == 92160
    fork = candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, source_document["revision"],
    )
    assert fork["tracks"][0]["clips"][0]["audio"] == {"muted": True, "gain_milli": 750}
    assert candidate_rig.service.projects.read(OWNER, source_document["project_id"]) == source_document
    assert candidate_rig.asset.storage_path.read_bytes() == payload


def test_schema1_with_audio_requires_explicit_conversion(candidate_rig, tmp_path):
    payload = audio_project(candidate_rig, tmp_path, schema_version=1)
    result, _, _ = run_candidate(candidate_rig, payload)
    assert result["state"] == "failed"
    candidate = candidate_record(candidate_rig)
    assert candidate["disposition"] == "mismatch"
    with pytest.raises(MediaIngestError):
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
        )


@pytest.mark.parametrize("policy,expected", [
    ("preserve_source", "failed"), ("use_generated", "completed"),
])
def test_changed_audio_requires_generated_audio_consent(candidate_rig, tmp_path, policy, expected):
    original = audio_project(candidate_rig, tmp_path, policy=policy)
    changed = audio_clip(candidate_rig.service.media, tmp_path / "changed-tone.mp4", frequency=880)
    result, _, _ = run_candidate(candidate_rig, changed)
    assert result["state"] == expected
    candidate = candidate_record(candidate_rig)
    assert candidate["disposition"] == ("private" if expected == "completed" else "mismatch")
    if expected == "failed":
        with pytest.raises(MediaIngestError):
            candidate_rig.service.ai_candidates.accept_candidate(
                OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
            )
    else:
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
        )
    assert candidate_rig.asset.storage_path.read_bytes() == original


def test_pcm_interval_requires_no_gaps_or_overlaps():
    check = AICandidateService._audio_interval_is_contiguous
    frames = [(Fraction(0), 1024), (Fraction(1024, 48000), 1024)]
    assert check(frames, Fraction(0), Fraction(2048, 48000), 48000)
    assert not check([(Fraction(0), 1024), (Fraction(1025, 48000), 1024)],
                     Fraction(0), Fraction(2048, 48000), 48000)
    assert not check([(Fraction(0), 1024), (Fraction(1023, 48000), 1024)],
                     Fraction(0), Fraction(2047, 48000), 48000)


def test_pcm_window_uses_shared_timeline_without_rebasing_delayed_audio():
    check = AICandidateService._audio_window
    frames = [(Fraction(1), 1024), (Fraction(1) + Fraction(1024, 48000), 1024)]
    start = Fraction(1) + Fraction(512, 48000)
    end = Fraction(1) + Fraction(1536, 48000)
    assert check(frames, start, end, 48000) == (512, 1024)
    with pytest.raises(ValueError):
        check(frames, Fraction(0), end, 48000)


@pytest.mark.parametrize("start,end", [
    (Fraction(1, 96000), Fraction(1024, 48000)),
    (Fraction(0), Fraction(2047, 96000)),
])
def test_pcm_window_rejects_half_sample_endpoints(start, end):
    with pytest.raises(ValueError):
        AICandidateService._audio_window([(Fraction(0), 1024)], start, end, 48000)
