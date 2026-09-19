"""Original semantic presets and literal review compilation, with no AI calls."""

import json
import unicodedata

from .contracts import Change, EditIntent, Preserve, PresetFields, ReviewedInstruction
from .validation import bounded, choice, invalid, keys, record, sequence, text, unique


PROPERTIES = frozenset({
    "presence", "identity", "appearance", "clothing", "motion", "background",
    "lighting", "camera", "style", "audio", "other",
})
SIMPLE_PRESETS = {
    "local_add": {"presence"},
    "local_remove": {"presence"},
    "local_replace": {"identity"},
    "attribute_change": {"appearance", "clothing"},
    "global_change": {"background", "lighting", "camera", "style"},
}
PRESET_IDS = frozenset(SIMPLE_PRESETS) | {"complex_edit", "free_edit"}


def _conflict_key(item):
    target = " ".join(unicodedata.normalize("NFKC", item.target).casefold().split())
    return target, item.property


def validate_edits(changes, preserve):
    result = []
    for raw_items, cls, field in ((changes, Change, "changes"), (preserve, Preserve, "preserve")):
        items = []
        for raw in sequence(raw_items, field, 16):
            record(raw, cls, field)
            text(raw["target"], field + ".target", 256)
            choice(raw["property"], PROPERTIES, field + ".property")
            if cls is Change:
                text(raw["instruction"], "changes.instruction")
            items.append(cls(**raw))
        unique(tuple(_conflict_key(item) for item in items), field)
        result.append(tuple(items))
    changes, preserve = result
    if {_conflict_key(item) for item in changes} & {_conflict_key(item) for item in preserve}:
        invalid("preserve", "unresolved_intent")
    return changes, preserve


def validate_preset_shape(preset_id, changes):
    choice(preset_id, PRESET_IDS, "preset_id")
    if preset_id in SIMPLE_PRESETS:
        if len(changes) != 1 or changes[0].property not in SIMPLE_PRESETS[preset_id]:
            invalid("changes")
    elif preset_id == "complex_edit" and len(changes) < 2:
        invalid("changes")


def create_preset(preset_id, user_fields):
    choice(preset_id, PRESET_IDS, "preset_id")
    raw = bounded(user_fields, "preset")
    keys(raw, {
        "user_instruction", "target_description", "target", "property",
        "change_instruction", "changes", "preserve",
    }, "preset")
    text(raw["user_instruction"], "user_instruction", 8000)
    text(raw["target_description"], "target_description", 8000, empty=True)
    changes = sequence(raw["changes"], "changes", 16)
    if preset_id in SIMPLE_PRESETS:
        if changes:
            invalid("changes")
        choice(raw["property"], SIMPLE_PRESETS[preset_id], "changes.property")
        changes = ({
            "target": raw["target"], "property": raw["property"],
            "instruction": raw["change_instruction"],
        },)
    elif any(raw[key] is not None for key in ("target", "property", "change_instruction")):
        invalid("preset")
    changes, preserve = validate_edits(changes, raw["preserve"])
    validate_preset_shape(preset_id, changes)
    return PresetFields(
        preset_id, raw["user_instruction"], raw["target_description"], "manual",
        changes, preserve,
        () if raw["target_description"].strip() else ("target_description_required",),
    )


def compile_review(intent, profile):
    # A review is display data, not a consent or execution grant. Execution must
    # resolve current context again at the future W3-2 boundary.
    from .intents import validate_intent_fields

    if type(intent) is not EditIntent:
        invalid("intent")
    intent = validate_intent_fields(intent, profile)
    detail = json.dumps({
        "user_instruction": intent.user_instruction,
        "target_description": intent.target_description,
        "changes": [item.as_dict() for item in intent.changes],
        "preserve": [item.as_dict() for item in intent.preserve],
    }, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return ReviewedInstruction(
        intent.user_instruction, intent.target_description, intent.changes,
        intent.preserve, detail, intent.profile_id, intent.capability_revision,
    )
