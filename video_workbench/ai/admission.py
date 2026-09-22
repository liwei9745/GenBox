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


def transport_matches(profile, policy):
    if profile["evidence"]["level"] == "fixture":
        return policy["evidence_level"] == "fixture"
    return (
        controlled_profile(profile)
        and policy["evidence_level"] == profile["evidence"]["level"]
        and policy["media_delivery"] == "inline_post"
    )


def execution_mode(profile):
    return "controlled_live" if controlled_profile(profile) else "offline_fixture"
