"""Strict versioned project validation for the bounded auxiliary timeline."""

from datetime import datetime, timezone
import json
import re
import unicodedata

from ..media.ingest import _fail, _safe_id
from ..timeline.intervals import MAX_SELECTED_DURATION_US


MAX_PROJECT_BYTES = 4 * 1024 * 1024
_PROJECT_ID = re.compile(r"prj_[a-f0-9]{32}")
_DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z")
_FIELDS = {
    "schema_version", "project_id", "revision", "title", "output_profile",
    "asset_refs", "tracks", "candidate_refs", "created_at", "updated_at",
}
_CLIP_FIELDS = {
    "clip_id", "asset_id", "source_in_us", "source_out_us",
    "timeline_start_us", "duration_us", "playback_rate",
}
MAX_PICTURE_CLIPS = 20
MAX_AUDIO_CLIPS = 20
MIN_STILL_DURATION_US = 500_000
MAX_STILL_DURATION_US = 30_000_000


def invalid(field):
    return _fail("invalid_request", "admission", field=field)


def project_id(value):
    if type(value) is not str or not _PROJECT_ID.fullmatch(value):
        raise invalid("project_id")
    return value


def positive_revision(value, field="revision"):
    if type(value) is not int or value < 1:
        raise invalid(field)
    return value


def version(value):
    if type(value) is not int or value not in (1, 2):
        raise invalid("schema_version")
    return value


def title(value):
    if type(value) is not str or any(
        unicodedata.category(char) in {"Cc", "Cs"} for char in value
    ):
        raise invalid("title")
    value = value.strip()
    if not value or len(value) > 200:
        raise invalid("title")
    return value


def _keys(value, expected, field):
    if type(value) is not dict or set(value) != expected:
        raise invalid(field)


def output_profile(value):
    _keys(value, {"profile_id", "canvas", "fps", "fit_mode"}, "output_profile")
    _keys(value["canvas"], {"width", "height"}, "output_profile")
    _keys(value["fps"], {"num", "den"}, "output_profile")
    if any(type(item) is not int for item in (
        *value["canvas"].values(), *value["fps"].values(),
    )):
        raise invalid("output_profile")
    profiles = {
        "landscape_1080p_30": {"width": 1920, "height": 1080},
        "portrait_1080p_30": {"width": 1080, "height": 1920},
    }
    identity = value["profile_id"]
    if (
        type(identity) is not str or identity not in profiles
        or value["canvas"] != profiles[identity]
        or value["fps"] != {"num": 30, "den": 1}
        or value["fit_mode"] != "contain"
    ):
        raise invalid("output_profile")
    return {
        "profile_id": identity, "canvas": dict(value["canvas"]),
        "fps": dict(value["fps"]), "fit_mode": "contain",
    }


def timestamp(value):
    if type(value) is not str or not _TIMESTAMP.fullmatch(value):
        raise invalid("timestamps")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise invalid("timestamps") from None


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def encode(document):
    try:
        raw = json.dumps(
            document, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
        ).encode("ascii")
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise invalid("document") from None
    if len(raw) > MAX_PROJECT_BYTES:
        raise invalid("document")
    return raw


def _unique_pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError
        value[key] = item
    return value


def _reject_constant(_value):
    raise ValueError


def _audio(value):
    _keys(value, {"muted", "gain_milli"}, "audio")
    if (
        type(value["muted"]) is not bool or type(value["gain_milli"]) is not int
        or not 0 <= value["gain_milli"] <= 2000
    ):
        raise invalid("audio")


def _clips(clips, refs, kind, schema_version, seen):
    limit = MAX_PICTURE_CLIPS if kind == "picture" else MAX_AUDIO_CLIPS
    if len(clips) > limit:
        raise invalid("tracks")
    assets = {ref["asset_id"]: ref for ref in refs}
    previous_end = 0
    for clip in clips:
        _keys(clip, _CLIP_FIELDS | ({"audio"} if schema_version == 2 else set()), "tracks")
        identity = _safe_id(clip["clip_id"], field="clip_id")
        if identity in seen:
            raise invalid("clip_id")
        seen.add(identity)
        asset_id = _safe_id(clip["asset_id"], field="asset_id")
        if asset_id not in assets:
            raise invalid("asset_refs")
        media_kind = assets[asset_id]["kind"]
        if schema_version == 1 and media_kind != "video":
            raise _fail("unsupported_capability", "validate", field="tracks")
        if (
            kind == "picture" and media_kind not in {"video", "image"}
            or kind == "audio" and media_kind != "audio"
        ):
            raise invalid("tracks")
        if any(type(clip[field]) is not int for field in (
            "source_in_us", "source_out_us", "timeline_start_us", "duration_us",
        )):
            raise invalid("tracks")
        _keys(clip["playback_rate"], {"num", "den"}, "playback_rate")
        if (
            any(type(value) is not int for value in clip["playback_rate"].values())
            or clip["playback_rate"] != {"num": 1, "den": 1}
        ):
            raise invalid("playback_rate")
        if (
            not 0 <= clip["source_in_us"] < clip["source_out_us"]
            or clip["duration_us"] != clip["source_out_us"] - clip["source_in_us"]
            or clip["timeline_start_us"] < previous_end
            or kind == "picture" and clip["timeline_start_us"] != previous_end
        ):
            raise invalid("tracks")
        if media_kind == "image" and (
            clip["source_in_us"] != 0
            or not MIN_STILL_DURATION_US <= clip["duration_us"] <= MAX_STILL_DURATION_US
        ):
            raise invalid("tracks")
        if schema_version == 2:
            audio = clip["audio"]
            if media_kind == "image":
                if audio is not None:
                    raise invalid("audio")
            elif audio is not None or media_kind == "audio":
                _audio(audio)
        previous_end = clip["timeline_start_us"] + clip["duration_us"]
        if previous_end > MAX_SELECTED_DURATION_US:
            raise _fail("duration_limit", "validate", field="tracks")


def decode(raw):
    if len(raw) > MAX_PROJECT_BYTES:
        raise invalid("document")
    try:
        return json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise invalid("document") from None


def validate(document, *, normalize_title=False):
    _keys(document, _FIELDS, "document")
    schema_version = version(document["schema_version"])
    project_id(document["project_id"])
    positive_revision(document["revision"])
    clean_title = title(document["title"])
    if not normalize_title and clean_title != document["title"]:
        raise invalid("title")
    output_profile(document["output_profile"])
    if timestamp(document["created_at"]) > timestamp(document["updated_at"]):
        raise invalid("timestamps")
    refs = document["asset_refs"]
    if type(refs) is not list:
        raise invalid("asset_refs")
    seen = set()
    for ref in refs:
        _keys(ref, {"asset_id", "kind", "digest"}, "asset_refs")
        identity = _safe_id(ref["asset_id"], field="asset_id")
        if identity in seen:
            raise invalid("asset_refs")
        seen.add(identity)
        if (
            type(ref["kind"]) is not str or ref["kind"] not in {"video", "audio", "image"}
            or type(ref["digest"]) is not str or not _DIGEST.fullmatch(ref["digest"])
        ):
            raise invalid("asset_refs")
    tracks = document["tracks"]
    if type(tracks) is not list or len(tracks) != 2:
        raise invalid("tracks")
    clip_ids = set()
    for track, (identity, kind) in zip(
        tracks, (("trk_picture", "picture"), ("trk_audio", "audio")),
    ):
        _keys(track, {"track_id", "kind", "clips"}, "tracks")
        if track["track_id"] != identity or track["kind"] != kind or type(track["clips"]) is not list:
            raise invalid("tracks")
        if schema_version == 1 and kind == "audio" and track["clips"]:
            raise _fail("unsupported_capability", "validate", field="tracks")
        _clips(track["clips"], refs, kind, schema_version, clip_ids)
    if type(document["candidate_refs"]) is not list:
        raise invalid("candidate_refs")
    if document["candidate_refs"]:
        raise _fail("unsupported_capability", "validate", field="candidate_refs")
    # A serialized copy both enforces the frozen byte limit and detaches drafts.
    result = decode(encode(document))
    result["title"] = clean_title
    return result
