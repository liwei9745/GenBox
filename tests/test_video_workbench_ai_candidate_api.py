"""P3 candidate projection and same-handle preview authorization."""

import pytest

from video_workbench.ai.views import AIViews
from video_workbench.media import MediaIngestError

from test_video_workbench_ai_candidates import (
    candidate_record, candidate_rig, run_candidate,
)
from test_video_workbench_ai_lifecycle import OWNER, rig


def test_private_candidate_view_and_same_handle_preview(candidate_rig):
    finished, _, _ = run_candidate(candidate_rig)
    assert finished["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    view = AIViews(candidate_rig.service).candidate(OWNER, candidate["candidate_id"])
    assert view["candidate_id"] == candidate["candidate_id"]
    assert view["preview_available"] is True
    assert view["expected"]["audio_policy"] == "silent"
    assert "digest" not in str(view)
    opened = candidate_rig.service.ai_candidates.open_preview(
        OWNER, candidate["candidate_id"],
    )
    try:
        content = opened["handle"].read()
        assert len(content) == candidate["facts"]["byte_length"]
        assert opened["mime_type"] == "video/mp4"
    finally:
        opened["handle"].close()
        opened["release"]()


def test_discarded_candidate_cannot_open_preview(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    candidate_rig.service.ai_candidates.discard_candidate(
        OWNER, candidate["candidate_id"], candidate["revision"],
    )
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.ai_candidates.open_preview(
            OWNER, candidate["candidate_id"],
        )
    assert caught.value.code == "conflict"
