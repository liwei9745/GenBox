"""Pure edit preflight against an injected, read-only trusted snapshot."""

from .contracts import (
    ClipFact, EditIntent, Reference, SourceFact, SourceInterval, ValidationContext,
)
from .admission import controlled_edit_profile
from .presets import validate_edits, validate_preset_shape
from .validation import (
    IMAGE_MIMES, LIMITS, VIDEO_MIMES, bounded, choice, identifier, integer,
    invalid, record, sequence, text, unique, validate_parameters, validate_profile,
)
from ..timeline.intervals import MAX_SELECTED_DURATION_US


ASSET_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}"
DIGEST = r"sha256:[a-f0-9]{64}"
PROJECT_ID = r"prj_[a-f0-9]{32}"


def _interval(raw, cls, field):
    record(raw, cls, field)
    identifier(raw["asset_id"], field + ".asset_id", ASSET_ID)
    if cls is SourceInterval:
        identifier(raw["digest"], "source.digest", DIGEST)
    else:
        identifier(raw["clip_id"], "clip_id", ASSET_ID)
    integer(raw["source_in_us"], field + ".source_in_us", 0)
    integer(raw["source_out_us"], field + ".source_out_us")
    if not 0 < raw["source_out_us"] - raw["source_in_us"] <= MAX_SELECTED_DURATION_US:
        invalid(field)
    return cls(**raw)


def validate_intent_fields(raw, profile):
    profile = validate_profile(profile)
    raw = bounded(raw, "intent")
    record(raw, EditIntent, "intent")
    if type(raw["contract_version"]) is not int or raw["contract_version"] != 1:
        invalid("contract_version")
    identifier(raw["intent_id"], "intent_id", r"int_[a-f0-9]{32}")
    for key in ("revision", "expected_project_revision", "capability_revision"):
        integer(raw[key], key)
    identifier(raw["project_id"], "project_id", PROJECT_ID)
    identifier(raw["clip_id"], "clip_id", ASSET_ID)
    identifier(raw["profile_id"], "profile_id", r"cap_[a-f0-9]{32}")
    if (raw["profile_id"], raw["capability_revision"]) != (
        profile.profile_id, profile.capability_revision
    ):
        invalid("profile_id", "stale_profile")
    if profile.readiness == "unavailable" or profile.operation != "video_edit":
        invalid("profile", "unavailable")
    text(raw["user_instruction"], "user_instruction", 8000)
    text(raw["target_description"], "target_description", 8000, empty=True)
    choice(raw["target_origin"], {"manual", "analysis_reviewed"}, "target_origin")
    if profile.evidence.level != "fixture" and (
        raw["target_origin"] != "analysis_reviewed" or not controlled_edit_profile(profile.as_dict())
    ):
        invalid("target_origin", "unresolved_intent")
    unresolved = tuple(text(item, "unresolved", 512) for item in
                       sequence(raw["unresolved"], "unresolved", 16))
    if unresolved or not raw["target_description"].strip():
        invalid("target_description" if not raw["target_description"].strip()
                else "unresolved", "unresolved_intent")
    changes, preserve = validate_edits(raw["changes"], raw["preserve"])
    validate_preset_shape(raw["preset_id"], changes)
    source = _interval(raw["source"], SourceInterval, "source")
    refs = []
    for item in sequence(raw["references"], "references", 8):
        record(item, Reference, "references")
        identifier(item["asset_id"], "references.asset_id", ASSET_ID)
        identifier(item["digest"], "references.digest", DIGEST)
        choice(item["role"], {"reference_image", "reference_video"}, "references.role")
        refs.append(Reference(**item))
    unique((source.asset_id, *(item.asset_id for item in refs)), "references.asset_id")
    parameters = validate_parameters(profile, raw["parameter_values"])
    choice(raw["audio_policy"], {"preserve_source", "use_generated", "silent"}, "audio_policy")
    return EditIntent(**{
        **raw, "source": source, "references": tuple(refs), "changes": changes,
        "preserve": preserve, "unresolved": unresolved, "parameter_values": parameters.values,
    })


def _fact(raw):
    record(raw, SourceFact, "assets")
    identifier(raw["asset_id"], "assets.asset_id", ASSET_ID)
    identifier(raw["digest"], "assets.digest", DIGEST)
    kind = choice(raw["kind"], {"image", "video"}, "assets.kind")
    image = kind == "image"
    choice(raw["mime_type"], IMAGE_MIMES if image else VIDEO_MIMES, "assets.mime_type")
    integer(raw["byte_length"], "assets.byte_length", 1,
            LIMITS.max_still_bytes if image else LIMITS.max_video_audio_bytes)
    integer(raw["width"], "assets.width", 1,
            LIMITS.max_still_width if image else LIMITS.max_video_width)
    integer(raw["height"], "assets.height", 1,
            LIMITS.max_still_height if image else LIMITS.max_video_height)
    if image:
        if raw["duration_us"] is not None:
            invalid("assets.duration_us")
    else:
        integer(raw["duration_us"], "assets.duration_us")
    for field in ("ready", "owner_matches"):
        if type(raw[field]) is not bool or not raw[field]:
            invalid("assets." + field)
    return SourceFact(**raw)


def _context(value):
    if type(value) is not ValidationContext:
        invalid("context")
    # The descriptor has its own 64 KiB budget; enclosing it must not shrink
    # that approved limit. Validate the small context facts independently.
    profile = validate_profile(value.current_profile)
    envelope = ValidationContext(
        value.project_id, value.project_revision, value.clip, None, value.assets,
    )
    raw = bounded(envelope, "context")
    record(raw, ValidationContext, "context")
    identifier(raw["project_id"], "project_id", PROJECT_ID)
    integer(raw["project_revision"], "project_revision")
    clip = _interval(raw["clip"], ClipFact, "clip")
    assets = tuple(_fact(item) for item in sequence(raw["assets"], "assets", 9, 1))
    unique(tuple(item.asset_id for item in assets), "assets.asset_id")
    return ValidationContext(raw["project_id"], raw["project_revision"], clip, profile, assets)


def validate_intent(raw, profile, resolve_context):
    profile = validate_profile(profile)
    intent = validate_intent_fields(raw, profile)
    if not callable(resolve_context):
        invalid("context")
    try:
        resolved = resolve_context(intent.project_id, intent.clip_id, intent.profile_id)
    except Exception:
        raise RuntimeError("AI context resolution failed") from None
    context = _context(resolved)
    if context.current_profile != profile:
        invalid("profile", "stale_profile")
    if (context.project_id, context.project_revision, context.clip.clip_id) != (
        intent.project_id, intent.expected_project_revision, intent.clip_id
    ):
        invalid("project_revision")
    source = intent.source
    if context.clip.asset_id != source.asset_id or not (
        context.clip.source_in_us <= source.source_in_us < source.source_out_us
        <= context.clip.source_out_us
    ):
        invalid("source")
    facts = {item.asset_id: item for item in context.assets}
    if set(facts) != {source.asset_id, *(item.asset_id for item in intent.references)}:
        invalid("assets")
    source_fact = facts[source.asset_id]
    if source_fact.kind != "video" or context.clip.source_out_us > source_fact.duration_us:
        invalid("source")
    inputs = {"source_video": [(source, source_fact)]}
    for reference in intent.references:
        inputs.setdefault(reference.role, []).append((reference, facts[reference.asset_id]))
    rules = {item.role: item for item in profile.input_rules}
    if inputs.keys() - rules.keys():
        invalid("references.role")
    for role, rule in rules.items():
        selected = inputs.get(role, [])
        if not rule.min_count <= len(selected) <= rule.max_count:
            invalid("references" if role != "source_video" else "source")
        for reference, fact in selected:
            if reference.digest != fact.digest or fact.kind not in rule.kinds or (
                fact.mime_type not in rule.mime_types or fact.byte_length > rule.max_bytes_each
                or fact.width > rule.max_width or fact.height > rule.max_height
            ):
                invalid("source" if role == "source_video" else "references")
            duration = (source.source_out_us - source.source_in_us
                        if role == "source_video" else fact.duration_us)
            if fact.kind == "video" and not rule.min_duration_us <= duration <= rule.max_duration_us:
                invalid("source.duration_us" if role == "source_video" else "references.duration_us")
    return intent
