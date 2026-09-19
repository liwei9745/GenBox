"""Frozen export metadata bounds, distinct from external-input admission."""

from ..media.models import ProbeMetadata


def valid_export_metadata(metadata):
    if not isinstance(metadata, ProbeMetadata):
        return False
    return (
        metadata.format == "mp4" and metadata.video_codec == "h264"
        and (metadata.width, metadata.height) in {(1920, 1080), (1080, 1920)}
        and metadata.video_streams == 1 and metadata.rotation == 0
        and type(metadata.duration_us) is int and 0 < metadata.duration_us <= 120_000_000
        and metadata.time_base is not None and len(metadata.time_base) == 2
        and all(type(n) is int and n > 0 for n in metadata.time_base)
        and (
            metadata.audio_streams == 0 and metadata.audio_codec is None
            and metadata.sample_rate_hz is None and metadata.channels is None
            or metadata.audio_streams == 1 and metadata.audio_codec == "aac"
            and metadata.sample_rate_hz == 48_000 and metadata.channels == 2
        )
    )
