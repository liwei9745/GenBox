"""WSP-7 synthetic protocol tests; all media and responses are local fixtures."""

import pytest

from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.synthetic_protocol import (
    SyntheticGenerationSession,
    SyntheticProtocolSession,
    build_generation_request,
    build_synthetic_request,
    generation_event,
    synthetic_event,
    validate_video_boundary,
)


MEDIA = b"synthetic-h264-mp4"


def suggestion():
    return {
        "target_description": "主体清晰，构图不变。",
        "ambiguity": "none",
        "changes": [{
            "target": "subject", "property": "appearance",
            "instruction": "轻微提升清晰度。",
        }],
        "preserve": [{"target": "composition", "property": "camera"}],
        "unresolved": [],
    }


def test_catalog_shaped_requests_never_embed_media_or_enable_network():
    request = build_synthetic_request(
        "qwen", "qwen-vl-video-candidate", media=MEDIA,
        prompt="理解画面", input_mode="native_video_file",
    )
    assert request["media"]["digest"].startswith("sha256:")
    assert "data" not in request["media"]
    assert request["network"] == "disabled"
    assert request["retry"] is request["fallback"] is request["model_switch"] is False


def test_doubao_requires_active_ready_state_before_synthetic_submission():
    with pytest.raises(AIContractError):
        build_synthetic_request(
            "doubao", "doubao-video-understanding-candidate", media=MEDIA,
            prompt="理解画面", input_mode="file_id", remote_state="PROCESSING",
        )
    request = build_synthetic_request(
        "doubao", "doubao-video-understanding-candidate", media=MEDIA,
        prompt="理解画面", input_mode="file_id", remote_state="ACTIVE",
    )
    assert request["remote_state"] == "ACTIVE"


@pytest.mark.parametrize("kwargs", [
    {"mime_type": "video/quicktime"},
    {"codec": "hevc"},
    {"audio": "aac"},
    {"source_interval": "subrange"},
    {"preserve_source": False},
    {"duration_seconds": 11},
    {"media": b""},
])
def test_shared_boundary_rejects_transform_or_out_of_scope_input(kwargs):
    values = {"media": MEDIA, "duration_seconds": 1}
    values.update(kwargs)
    with pytest.raises(AIContractError):
        validate_video_boundary(**values)


def test_single_use_session_exposes_failed_truncated_and_unknown_without_retry():
    request = build_synthetic_request(
        "qwen", "qwen-vl-video-candidate", media=MEDIA,
        prompt="理解画面", input_mode="native_video_file",
    )
    session = SyntheticProtocolSession("qwen", "qwen-vl-video-candidate", request)
    submitted = session.submit()
    assert submitted["state"] == "submitted"
    assert session.submit_calls == 1
    with pytest.raises(AIContractError):
        session.submit()
    for state in ("failed", "truncated", "unknown"):
        result = session.apply(synthetic_event(
            state=state, request_digest=session.request_digest,
            reason_code="synthetic_" + state,
        ))
        assert result["state"] == state
        assert result["automatic_retry"] is False
        assert result["automatic_fallback"] is False


def test_completed_payload_reuses_existing_suggestion_validation():
    request = build_synthetic_request(
        "doubao", "doubao-video-understanding-candidate", media=MEDIA,
        prompt="理解画面", input_mode="video_url", remote_state="ACTIVE",
    )
    session = SyntheticProtocolSession("doubao", "doubao-video-understanding-candidate", request)
    session.submit()
    result = session.apply(synthetic_event(
        state="completed", request_digest=session.request_digest,
        suggestion=suggestion(),
    ))
    assert result["state"] == "completed"
    assert result["suggestion"]["target_description"] == "主体清晰，构图不变。"


def test_event_digest_mismatch_never_selects_a_result():
    request = build_synthetic_request(
        "qwen", "qwen-vl-video-candidate", media=MEDIA,
        prompt="理解画面", input_mode="frame_sequence",
    )
    session = SyntheticProtocolSession("qwen", "qwen-vl-video-candidate", request)
    session.submit()
    with pytest.raises(AIContractError):
        session.apply(synthetic_event(
            state="completed", request_digest="sha256:" + "0" * 64,
            suggestion=suggestion(),
        ))


def test_qwen_video_url_and_frame_sequence_keep_structured_text_contract():
    for mode in ("video_url", "frame_sequence"):
        request = build_synthetic_request(
            "qwen", "qwen-vl-video-candidate", media=MEDIA,
            prompt="输出结构化目标描述", input_mode=mode,
        )
        assert request["capability"] == "understanding"
        assert request["input_mode"] == mode
        assert request["network"] == "disabled"


def test_minimax_context_ir_is_understanding_only_and_editing_is_rejected():
    request = build_synthetic_request(
        "minimax", "minimax-h3-context-ir-candidate", media=MEDIA,
        prompt="理解上下文", input_mode="prompt_context",
    )
    assert request["capability"] == "understanding"
    with pytest.raises(AIContractError):
        build_synthetic_request(
            "minimax", "minimax-h3-context-ir-candidate", media=MEDIA,
            prompt="编辑视频", input_mode="prompt_context", capability="editing",
        )


def test_seedance_async_states_url_expiry_and_download_failures_stay_private():
    request = build_generation_request(
        "seedance", "seedance-video-generation-candidate", prompt="生成短片",
    )
    session = SyntheticGenerationSession("seedance", "seedance-video-generation-candidate", request)
    assert session.submit()["state"] == "queued"
    for state in ("running", "cancelled", "failed", "unknown"):
        reason = "synthetic_" + state if state in {"cancelled", "failed", "unknown"} else None
        result = session.apply(generation_event(
            state=state, request_digest=session.request_digest,
            reason_code=reason,
        ), now=100)
        assert result["state"] == state
        assert result["automatic_retry"] is False
    succeeded = session.apply(generation_event(
        state="succeeded", request_digest=session.request_digest,
        video_url="https://synthetic.invalid/seedance.mp4", expires_at=200,
    ), now=100)
    assert succeeded["state"] == "succeeded"
    assert succeeded["disposition"] == "private_candidate"
    assert session.download(now=150, outcome="failed")["state"] == "download_failed"
    assert session.download(now=201)["state"] == "expired"


def test_generation_submit_is_single_use_and_expired_success_is_not_success():
    request = build_generation_request(
        "minimax", "minimax-h3-video-generation-candidate", prompt="生成视频",
        media=MEDIA,
    )
    session = SyntheticGenerationSession("minimax", "minimax-h3-video-generation-candidate", request)
    session.submit()
    with pytest.raises(AIContractError):
        session.submit()
    expired = session.apply(generation_event(
        state="succeeded", request_digest=session.request_digest,
        video_url="https://synthetic.invalid/minimax.mp4", expires_at=50,
    ), now=50)
    assert expired["state"] == "expired"
    assert expired["automatic_fallback"] is False
