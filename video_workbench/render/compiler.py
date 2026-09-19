"""Immutable, integer-clock render specifications from validated snapshots."""

from dataclasses import dataclass

from ..media.ingest import _fail
from ..projects import schema


FPS = 30
SAMPLE_RATE = 48_000
US = 1_000_000


def boundary(time_us, rate):
    """Allocate on cumulative boundaries, never round each clip duration."""
    return (time_us * rate + US - 1) // US


@dataclass(frozen=True)
class Picture:
    asset_id: str
    source_in_us: int
    source_out_us: int
    start_us: int
    first_frame: int
    frames: int
    kind: str


@dataclass(frozen=True)
class Audio:
    asset_id: str
    source_in_us: int
    source_out_us: int
    start_us: int
    first_sample: int
    samples: int
    gain_milli: int


@dataclass(frozen=True)
class RenderSpec:
    width: int
    height: int
    duration_us: int
    frames: int
    samples: int
    pictures: tuple[Picture, ...]
    audio: tuple[Audio, ...]
    has_audio: bool
    warnings: tuple[str, ...]


def compile_snapshot(document, assets):
    """Assets must additionally be owner-resolved and leased by the caller."""
    project = schema.validate(document)
    refs = {ref["asset_id"]: ref for ref in project["asset_refs"]}
    for identity, ref in refs.items():
        asset = assets.get(identity)
        if (
            asset is None or asset.asset_id != identity or asset.state != "ready"
            or asset.kind != ref["kind"]
            or "sha256:" + asset.content_sha256 != ref["digest"]
        ):
            raise _fail("conflict", "render", field="asset_refs")
    picture_clips = project["tracks"][0]["clips"]
    if not picture_clips:
        raise schema.invalid("tracks")
    pictures, audio = [], []
    has_audio = False
    warnings = set()
    duration = 0
    for track in project["tracks"]:
        for clip in track["clips"]:
            asset = assets[clip["asset_id"]]
            metadata = asset.metadata
            if (
                type(metadata.video_streams) is not int
                or metadata.video_streams != (0 if asset.kind == "audio" else 1)
                or type(metadata.audio_streams) is not int
                or metadata.audio_streams not in (0, 1)
                or asset.kind == "audio" and metadata.audio_streams != 1
                or asset.kind == "image" and metadata.audio_streams != 0
            ):
                raise _fail("conflict", "render", field="tracks")
            if asset.kind != "image" and (
                type(metadata.duration_us) is not int
                or not 0 <= clip["source_in_us"] < clip["source_out_us"] <= metadata.duration_us
            ):
                raise _fail("conflict", "render", field="tracks")
            settings = clip.get("audio") if project["schema_version"] == 2 else (
                {"muted": False, "gain_milli": 1000} if metadata.audio_streams else None
            )
            if (settings is not None) != bool(metadata.audio_streams):
                raise schema.invalid("audio")
            start = clip["timeline_start_us"]
            end = start + clip["duration_us"]
            duration = max(duration, end)
            if track["kind"] == "picture":
                first = boundary(start, FPS)
                pictures.append(Picture(
                    asset.asset_id, clip["source_in_us"], clip["source_out_us"],
                    start, first, boundary(end, FPS) - first, asset.kind,
                ))
            if settings is not None:
                has_audio = True
                gain = 0 if settings["muted"] else settings["gain_milli"]
                if gain > 1000:
                    warnings.add("audio_gain_above_unity")
                first = boundary(start, SAMPLE_RATE)
                count = boundary(end, SAMPLE_RATE) - first
                if gain and count:
                    audio.append(Audio(
                        asset.asset_id, clip["source_in_us"], clip["source_out_us"],
                        start, first, count, gain,
                    ))
    picture_end = sum(clip["duration_us"] for clip in picture_clips)
    frames = boundary(duration, FPS)
    if duration > picture_end:
        warnings.add("black_tail")
        first = boundary(picture_end, FPS)
        pictures.append(Picture("", 0, 0, picture_end, first, frames - first, "black"))
    canvas = project["output_profile"]["canvas"]
    return RenderSpec(
        canvas["width"], canvas["height"], duration, frames,
        frames * (SAMPLE_RATE // FPS), tuple(pictures), tuple(audio),
        has_audio, tuple(sorted(warnings)),
    )
