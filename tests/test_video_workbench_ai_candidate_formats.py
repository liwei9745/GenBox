"""Real synthetic timing/format qualification, independent of provider metadata."""

from copy import deepcopy
import pytest

from video_workbench.ai import records
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import run_media
from test_video_workbench_ai_lifecycle import rig, OWNER, PROFILE_ID, FIXTURES, snapshot
from test_video_workbench_ai_candidates import (
    candidate_rig, run_candidate, candidate_record, one_second_candidate,
    _select_project, project_path,
)


@pytest.mark.parametrize("size,fps,duration,pixel,disposition", [
    ("320x180", 30, 2, "yuv420p", "mismatch"),
    ("640x360", 25, 2, "yuv420p", "mismatch"),
    ("640x360", 30, 1, "yuv420p", "mismatch"),
    ("640x360", 30, 3, "yuv420p", "mismatch"),
    ("640x360", 30, 2, "yuv444p", None),
])
def test_actual_output_mismatch_never_becomes_an_accepted_asset(
    candidate_rig, tmp_path, size, fps, duration, pixel, disposition,
):
    path = tmp_path / "mismatched.mp4"
    generated = run_media([
        candidate_rig.service.media.ffmpeg, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=c=red:s={size}:r={fps}:d={duration}",
        "-an", "-c:v", "libx264", "-threads", "1", "-pix_fmt", pixel, str(path),
    ], cwd=tmp_path, timeout=10)
    assert generated.returncode == 0
    result, _, _ = run_candidate(candidate_rig, path.read_bytes())
    assert result["state"] == "failed"
    if disposition is None:
        assert snapshot(candidate_rig)["candidates"] == []
    else:
        candidate = candidate_record(candidate_rig)
        assert candidate["disposition"] == disposition
        with pytest.raises(MediaIngestError):
            candidate_rig.service.ai_candidates.accept_candidate(
                OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
            )


def test_vfr_is_measured_and_retained_only_as_mismatch(candidate_rig):
    result, _, _ = run_candidate(candidate_rig, (FIXTURES / "vfr-h264.mp4").read_bytes())
    assert result["state"] == "failed"
    candidate = candidate_record(candidate_rig)
    assert candidate["disposition"] == "mismatch"
    assert candidate["facts"]["max_cadence_error_us"] > 2000


def test_silent_webm_candidate_can_be_qualified_and_accepted(candidate_rig, tmp_path):
    profile = candidate_rig.workflow.profiles[PROFILE_ID]
    profile["output_rule"]["mime_types"] = ["video/webm"]
    digest = records.make_value("profile", profile)["digest"]
    candidate_rig.workflow.transport_policies[PROFILE_ID]["profile_digest"] = digest
    candidate_rig.workflow.output_policies[PROFILE_ID].update(
        profile_digest=digest, mime_type="video/webm", container="webm",
        video_codec="vp9", fps={"num": 25, "den": 1},
    )
    path = tmp_path / "qualified.webm"
    generated = run_media([
        candidate_rig.service.media.ffmpeg, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=green:s=640x360:r=25:d=2",
        "-an", "-c:v", "libvpx-vp9", "-threads", "1", "-pix_fmt", "yuv420p", str(path),
    ], cwd=tmp_path, timeout=10)
    assert generated.returncode == 0
    result, _, _ = run_candidate(candidate_rig, path.read_bytes())
    assert result["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    assert candidate["facts"]["mime_type"] == "video/webm"
    assert candidate["facts"]["video_codec"] == "vp9"
    assert candidate["facts"]["duration_us"] == 2_000_000
    fork = candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
    )
    assert fork["tracks"][0]["clips"][0]["asset_id"] == candidate["asset_id"]


def test_long_original_allows_short_visual_selection_after_120_seconds(
    candidate_rig, one_second_candidate, tmp_path,
):
    service = candidate_rig.service
    path = tmp_path / "long-source.mp4"
    generated = run_media([
        service.media.ffmpeg, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=red:s=640x360:r=5:d=130",
        "-an", "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", str(path),
    ], cwd=tmp_path, timeout=10)
    assert generated.returncode == 0
    source_bytes = path.read_bytes()
    imported = service.import_files(
        OWNER, "long-visual-source", [("long-source.mp4", source_bytes)],
    )
    assert imported["job"]["state"] == "succeeded"
    asset = service.asset(OWNER, imported["files"][0]["asset_id"])
    assert asset.metadata.duration_us == 130_000_000
    document = deepcopy(candidate_rig.project)
    document["asset_refs"] = [{
        "asset_id": asset.asset_id, "kind": "video",
        "digest": "sha256:" + asset.content_sha256,
    }]
    document["tracks"][0]["clips"][0].update(
        asset_id=asset.asset_id, source_in_us=125_000_000,
        source_out_us=128_000_000, duration_us=3_000_000,
    )
    candidate_rig.asset = asset
    candidate_rig.selection["source"].update(
        asset_id=asset.asset_id, digest="sha256:" + asset.content_sha256,
    )
    project = _select_project(candidate_rig, document, 126_000_000, 127_000_000)
    before = project_path(candidate_rig).read_bytes()
    result, _, _ = run_candidate(candidate_rig, one_second_candidate)
    assert result["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    fork = service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, project["revision"],
    )
    assert [
        (clip["asset_id"], clip["source_in_us"], clip["source_out_us"],
         clip["timeline_start_us"], clip["duration_us"])
        for clip in fork["tracks"][0]["clips"]
    ] == [
        (asset.asset_id, 125_000_000, 126_000_000, 0, 1_000_000),
        (candidate["asset_id"], 0, 1_000_000, 1_000_000, 1_000_000),
        (asset.asset_id, 127_000_000, 128_000_000, 2_000_000, 1_000_000),
    ]
    assert asset.storage_path.read_bytes() == source_bytes
    assert project_path(candidate_rig).read_bytes() == before


def test_silent_vp8_is_candidate_only_and_legacy_import_stays_rejected(candidate_rig, tmp_path):
    profile = candidate_rig.workflow.profiles[PROFILE_ID]
    profile["output_rule"]["mime_types"] = ["video/webm"]
    digest = records.make_value("profile", profile)["digest"]
    candidate_rig.workflow.transport_policies[PROFILE_ID]["profile_digest"] = digest
    candidate_rig.workflow.output_policies[PROFILE_ID].update(
        profile_digest=digest, mime_type="video/webm", container="webm",
        video_codec="vp8", fps={"num": 25, "den": 1},
    )
    path = tmp_path / "qualified-vp8.webm"
    generated = run_media([
        candidate_rig.service.media.ffmpeg, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=blue:s=640x360:r=25:d=2",
        "-an", "-c:v", "libvpx", "-threads", "1", "-pix_fmt", "yuv420p", str(path),
    ], cwd=tmp_path, timeout=10)
    assert generated.returncode == 0

    legacy = candidate_rig.service.media.stage_stream(
        "legacy-vp8", "legacy.webm", path.read_bytes(),
    )
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.media.probe(legacy)
    assert caught.value.code == "unsupported_media"
    candidate_rig.service.media.cleanup_staged(legacy)

    result, _, _ = run_candidate(candidate_rig, path.read_bytes())
    assert result["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    assert candidate["facts"]["mime_type"] == "video/webm"
    assert candidate["facts"]["video_codec"] == "vp8"
    fork = candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
    )
    assert fork["tracks"][0]["clips"][0]["asset_id"] == candidate["asset_id"]
