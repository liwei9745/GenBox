"""Offline, evidence-gated model catalogue tests; no provider/network access."""

from video_workbench.ai.understanding_catalog import (
    capability_catalog,
    catalog_preflight,
)


def test_catalog_contains_requested_layers_without_default_fallback():
    entries = capability_catalog()
    assert {entry["provider_id"] for entry in entries} == {
        "google", "qwen", "doubao", "openai", "glm", "minimax", "seedance",
    }
    assert all(entry["automatic_fallback"] is False for entry in entries)
    assert {entry["operation"] for entry in entries} == {"video_understand", "video_generate"}


def test_gemini_protocol_is_recorded_but_video_price_is_not_inferred_from_text():
    entry = next(item for item in capability_catalog() if item["provider_id"] == "google")
    assert entry["input_modes"] == ("native_video_file", "file_id")
    assert entry["file_readiness"]["states"] == ("ACTIVE",)
    assert entry["response_text_path"] == "steps[].model_output.content[].text"
    assert entry["pricing"]["input_text_usd_per_1m"] == 0.75
    assert entry["pricing"]["input_video_usd_per_1m"] is None
    assert entry["availability"] == "blocked"


def test_openai_is_frame_sequence_only_and_not_native_video():
    entry = next(item for item in capability_catalog() if item["provider_id"] == "openai")
    assert entry["input_modes"] == ("frame_sequence",)
    assert entry["limits"]["frame_sampling"] == "not_implemented"
    assert entry["availability"] == "blocked"


def test_qwen_and_doubao_require_separate_evidence_and_glm_minimax_stay_unverified():
    entries = {item["provider_id"]: item for item in capability_catalog()}
    assert entries["qwen"]["availability"] == "blocked"
    assert entries["doubao"]["file_readiness"]["states"] == ("ACTIVE",)
    assert entries["doubao"]["availability"] == "blocked"
    assert entries["glm"]["availability"] == "unverified"
    assert entries["minimax"]["availability"] == "unverified"


def test_domestic_entries_expose_synthetic_protocol_without_becoming_callable():
    entries = {item["provider_id"]: item for item in capability_catalog()}
    assert entries["qwen"]["synthetic_only"] is True
    assert entries["qwen"]["synthetic_protocol"]["submission_modes"] == (
        "native_video_file", "video_url", "frame_sequence",
    )
    assert entries["doubao"]["synthetic_only"] is True
    assert entries["doubao"]["synthetic_protocol"]["required_ready_state"] == "ACTIVE"
    assert entries["qwen"]["availability"] == entries["doubao"]["availability"] == "blocked"


def test_wsp8_generation_and_context_profiles_are_separate_and_editing_is_absent():
    entries = capability_catalog()
    seedance = next(item for item in entries if item["provider_id"] == "seedance")
    context = next(item for item in entries if item["model_id"] == "minimax-h3-context-ir-candidate")
    generation = next(item for item in entries if item["model_id"] == "minimax-h3-video-generation-candidate")
    assert seedance["capability"] == "generation"
    assert seedance["operation"] == "video_generate"
    assert context["capability"] == "understanding"
    assert generation["capability"] == "generation"
    assert all(item["capability"] != "editing" for item in entries)
    assert catalog_preflight("seedance", seedance["model_id"], "editing")["reason"] == "capability_mismatch"


def test_preflight_never_switches_model_and_rejects_unavailable_entries():
    result = catalog_preflight("google", "gemini-3.8-flash")
    assert result == {
        "provider_id": "google",
        "model_id": "gemini-3.8-flash",
        "allowed": False,
        "availability": "blocked",
        "reason": "missing_or_unverified_evidence",
        "automatic_fallback": False,
    }
    unknown = catalog_preflight("missing", "model")
    assert unknown["allowed"] is False
    assert unknown["automatic_fallback"] is False


def test_catalog_copy_cannot_mutate_static_evidence():
    entries = capability_catalog()
    entries[0]["pricing"]["input_video_usd_per_1m"] = 1.0
    fresh = capability_catalog()
    assert next(item for item in fresh if item["provider_id"] == "google")["pricing"]["input_video_usd_per_1m"] is None
