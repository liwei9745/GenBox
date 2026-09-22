"""UA-2 analysis-only qualification; no registration or execution authority."""


def controlled_profile(raw):
    # Lazy import avoids the records/runner/understanding dependency cycle.
    from .understanding import ADAPTER, MODEL, REVISION, PROTOCOL_REF

    return (
        raw["operation"] == "video_understand"
        and raw["adapter_id"] == ADAPTER and raw["model_id"] == MODEL
        and raw["endpoint_revision"] == REVISION
        and raw["capability_revision"] == REVISION
        and raw["transport"]["submission_mode"] == "sync"
        and not raw["parameters"] and not raw["constraint_ids"]
        and raw["output_rule"]["kinds"] == ["text"]
        and raw["output_rule"]["mime_types"] == ["application/json"]
        and raw["evidence"]["level"] in {"documented", "live_scoped"}
        and PROTOCOL_REF in raw["evidence"]["source_refs"]
    )


UA3_EDIT_REF = "ua3_omni_offline_handoff"


def controlled_edit_profile(raw):
    """Narrow offline edit-plan eligibility, not execution permission."""
    return (
        raw["operation"] == "video_edit"
        and raw["adapter_id"] == "google-omni-interactions"
        and raw["provider_id"] == "google"
        and raw["model_id"] == "gemini-omni-1.1-flash"
        and raw["endpoint_revision"] == 1
        and raw["capability_revision"] == 1
        and raw["transport"]["submission_mode"] == "sync"
        and raw["evidence"]["level"] in {"documented", "live_scoped"}
        and UA3_EDIT_REF in raw["evidence"]["source_refs"]
        and not raw["parameters"] and not raw["constraint_ids"]
        and len(raw["input_rules"]) == 1
        and raw["input_rules"][0]["role"] == "source_video"
        and raw["input_rules"][0]["mime_types"] == ["video/mp4"]
        and raw["input_rules"][0]["max_duration_us"] <= 10_000_000
        and raw["output_rule"]["kinds"] == ["video"]
        and raw["output_rule"]["mime_types"] == ["video/mp4"]
        and raw["output_rule"]["duration_behavior"] == "preserve"
        and raw["output_rule"]["audio_behavior"] == "silent"
        and raw["output_rule"]["canvas_behavior"] == "preserve"
    )


def transport_matches(profile, policy):
    if profile["evidence"]["level"] == "fixture":
        return policy["evidence_level"] == "fixture"
    if controlled_edit_profile(profile):
        return (
            policy["evidence_level"] == profile["evidence"]["level"]
            and policy["media_delivery"] == "separate_upload"
        )
    return (
        controlled_profile(profile)
        and policy["evidence_level"] == profile["evidence"]["level"]
        and policy["media_delivery"] == "inline_post"
    )


def output_matches(profile, policy):
    if profile["evidence"]["level"] == "fixture":
        return policy["evidence_level"] == "fixture"
    return controlled_edit_profile(profile) and (
        policy["evidence_level"] == profile["evidence"]["level"]
        and policy["audio_policy"] == "silent" and policy["audio"] is None
        and policy["canvas_binding"]["mode"] == "preserve"
    )


def execution_mode(profile):
    return "controlled_live" if controlled_profile(profile) or controlled_edit_profile(profile) else "offline_fixture"
