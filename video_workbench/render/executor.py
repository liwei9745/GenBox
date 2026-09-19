"""Bounded sequential original-source render, without public publication."""

from contextlib import ExitStack
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

from ..media.ingest import _fail, _parse_rotation
from ..media.proxy import ProxyRenderer, _time_us
from ..media.models import ProbeMetadata
from ..media.worker import WorkerLimitError, check_cancelled, run_media
from .compiler import FPS, SAMPLE_RATE, US, boundary, compile_snapshot


TEMP_LIMIT = 1024 * 1024 * 1024
FILE_LIMIT = 256 * 1024 * 1024
RENDER_SECONDS = 120


def seconds(value):
    return f"{value // US}.{value % US:06d}"


@dataclass(frozen=True)
class Rendered:
    path: Path
    byte_length: int
    content_sha256: str
    duration_us: int
    frames: int
    has_audio: bool
    metadata: ProbeMetadata


class OriginalRenderer:
    def __init__(self, media, runtime):
        self.media = media
        self.runtime = runtime

    def _run(self, command, directory, deadline, *, render=True):
        check_cancelled()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _fail("probe_timeout", "render", retryable=True)
        try:
            result = run_media(
                command, cwd=directory, timeout=min(120 if render else 10, remaining),
                kind="render" if render else "probe",
            )
        except FileNotFoundError:
            raise _fail("dependency_missing", "render") from None
        except subprocess.TimeoutExpired:
            raise _fail("probe_timeout", "render", retryable=True) from None
        except (WorkerLimitError, OSError):
            raise _fail("internal", "render") from None
        if result.returncode:
            raise _fail("invalid_result", "render")
        return result

    def _base(self):
        return [
            self.media.ffmpeg, "-v", "error", "-nostdin", "-n", "-xerror",
            "-filter_threads", "1", "-filter_complex_threads", "1",
        ]

    def _source(self, asset):
        return [
            "-copyts", "-start_at_zero",
            *self.media._input_options("." + asset.metadata.format),
            "-i", str(asset.storage_path),
        ]

    def _video_options(self, frames):
        return [
            "-an", "-map_metadata", "-1", "-map_chapters", "-1",
            "-c:v", "libx264", "-threads", "1", "-preset", "veryfast", "-crf", "20",
            "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p", "-bf", "0",
            "-r", str(FPS), "-frames:v", str(frames), "-fs", str(FILE_LIMIT),
            "-f", "mp4",
        ]

    def _budget(self, directory):
        total = 0
        for path in directory.iterdir():
            self.media._assert_confined(path, self.media.staging_root)
            if not path.is_file():
                raise _fail("conflict", "render")
            length = path.stat().st_size
            if length >= FILE_LIMIT:
                raise _fail("disk_space", "render")
            total += length
        # Reserve room for the next bounded native output, not just prior files.
        if total + FILE_LIMIT > TEMP_LIMIT:
            raise _fail("disk_space", "render")

    def _verify_sources(self, assets):
        for asset in assets.values():
            check_cancelled()
            actual = self.media._read_record(self.media.assets_root / asset.asset_id)
            if actual != asset or actual.storage_path != asset.storage_path:
                raise _fail("conflict", "render", field="asset_refs")

    def render(self, document, assets, *, directory=None, reserved=False):
        """Caller owns asset authorization and cleanup/publication of result.path."""
        spec = compile_snapshot(document, assets)
        caller_staging = directory is not None
        directory = directory or self.media.staging_root / ("stage_" + uuid.uuid4().hex)
        self.media._assert_confined(directory, self.media.staging_root)
        issued = []
        keep = None
        with ExitStack() as stack:
            if not reserved:
                stack.enter_context(ProxyRenderer(self.media).reservation())
            stack.enter_context(self.runtime.lease(directory))
            for asset in assets.values():
                stack.enter_context(self.runtime.lease(asset.storage_path))
            self._verify_sources(assets)
            self.media._ensure_directory(directory)
            deadline = time.monotonic() + RENDER_SECONDS
            try:
                videos = []
                for index, clip in enumerate(spec.pictures):
                    if not clip.frames:
                        continue
                    self._budget(directory)
                    target = directory / f"picture_{index:02d}.mp4"
                    issued.append(target)
                    command = self._base()
                    if clip.kind == "black":
                        command += [
                            "-f", "lavfi", "-i",
                            f"color=c=black:s={spec.width}x{spec.height}:r={FPS}",
                        ]
                    else:
                        asset = assets[clip.asset_id]
                        command += self._source(asset)
                        # Keep frames preceding a sub-frame in-point, so fps can
                        # select the displayed frame even for a 1-us end slice.
                        shift = clip.source_in_us * FPS + (clip.first_frame * US - clip.start_us * FPS)
                        timing = (
                            f"trim=end={seconds(clip.source_out_us)},"
                            f"tpad=stop_mode=clone:stop_duration={seconds(spec.duration_us + US)},"
                            f"setpts=PTS-({shift}/{US * FPS})/TB,"
                        ) if clip.kind == "video" else f"loop=loop=-1:size=1:start=0,setpts=N/({FPS}*TB),"
                        command += [
                            "-vf", timing
                            + f"scale=w='max(2,trunc(iw*sar*min({spec.width}/(iw*sar),"
                            + f"{spec.height}/ih)/2)*2)':h='max(2,trunc(ih*min("
                            + f"{spec.width}/(iw*sar),{spec.height}/ih)/2)*2)',setsar=1,"
                            + f"pad={spec.width}:{spec.height}:(ow-iw)/2:(oh-ih)/2:color=black,"
                            + f"fps=fps={FPS}:start_time=0:round=up,trim=end_frame={clip.frames}",
                        ]
                    self._run(command + self._video_options(clip.frames) + [str(target)], directory, deadline)
                    videos.append(target)
                audio_files = []
                for index, clip in enumerate(spec.audio):
                    self._budget(directory)
                    target = directory / f"audio_{index:02d}.wav"
                    issued.append(target)
                    # Preserve common demuxer origin. Only subtract the selected
                    # source origin, never independently reset audio STARTPTS.
                    shift = clip.source_in_us * SAMPLE_RATE + (
                        clip.first_sample * US - clip.start_us * SAMPLE_RATE
                    )
                    filters = (
                        f"aresample={SAMPLE_RATE}:async=1:first_pts=0,"
                        f"apad=whole_len={boundary(clip.source_out_us, SAMPLE_RATE)},"
                        f"atrim=start={seconds(clip.source_in_us)}:end={seconds(clip.source_out_us)},"
                        f"asetpts=PTS-({shift}/{US * SAMPLE_RATE})/TB,"
                        f"aresample={SAMPLE_RATE}:async=1:first_pts=0,"
                        "aformat=sample_fmts=flt:channel_layouts=stereo,"
                        f"volume={clip.gain_milli}/1000,"
                        f"apad=whole_len={clip.samples},atrim=end_sample={clip.samples}"
                    )
                    self._run(
                        self._base() + self._source(assets[clip.asset_id]) + [
                            "-vn", "-af", filters, "-map", "0:a:0", "-map_metadata", "-1",
                            "-c:a", "pcm_f32le", "-threads", "1", "-fs", str(FILE_LIMIT),
                            "-f", "wav", str(target),
                        ], directory, deadline,
                    )
                    audio_files.append((target, clip))
                manifest = directory / "pictures.txt"
                issued.append(manifest)
                with manifest.open("x", encoding="ascii", newline="\n") as handle:
                    for path in videos:
                        handle.write(f"file '{path.name}'\n")
                self._budget(directory)
                target = directory / "output.mp4"
                issued.append(target)
                command = self._base() + [
                    "-f", "concat", "-safe", "1", "-protocol_whitelist", "file",
                    "-i", str(manifest),
                ]
                if spec.has_audio:
                    for path, _clip in audio_files:
                        command += ["-protocol_whitelist", "file", "-i", str(path)]
                    filters = []
                    labels = []
                    for index, (_path, clip) in enumerate(audio_files, 1):
                        label = f"a{index}"
                        filters.append(f"[{index}:a]adelay={clip.first_sample}S:all=1[{label}]")
                        labels.append(f"[{label}]")
                    if labels:
                        filters.append(
                            "".join(labels)
                            + f"amix=inputs={len(labels)}:normalize=0:dropout_transition=0,"
                            + "alimiter=limit=0.95:level=false:latency=true,"
                            + f"apad=whole_len={spec.samples},atrim=end_sample={spec.samples}[audio]"
                        )
                    else:
                        filters.append(
                            f"anullsrc=r={SAMPLE_RATE}:cl=stereo,"
                            f"atrim=end_sample={spec.samples}[audio]"
                        )
                    command += [
                        "-filter_complex", ";".join(filters), "-map", "0:v:0",
                        "-map", "[audio]", "-c:a", "aac", "-b:a", "192k",
                        "-ar", str(SAMPLE_RATE), "-ac", "2",
                    ]
                else:
                    command += ["-map", "0:v:0", "-an"]
                command += [
                    "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", "copy",
                    "-movflags", "+faststart", "-fs", str(FILE_LIMIT), "-f", "mp4", str(target),
                ]
                self._run(command, directory, deadline)
                self._budget(directory)
                metadata = self._validate(target, spec, deadline)
                self._verify_sources(assets)
                length, digest = self.media._hash_file(target)
                with target.open("r+b") as handle:
                    os.fsync(handle.fileno())
                check_cancelled()
                keep = target
                return Rendered(target, length, digest, spec.duration_us, spec.frames, spec.has_audio, metadata)
            finally:
                try:
                    if not caller_staging:
                        for path in reversed(issued):
                            self.media._assert_confined(path, directory)
                            if path != keep:
                                path.unlink(missing_ok=True)
                        if keep is None:
                            directory.rmdir()
                except OSError:
                    raise _fail("cleanup_pending", "cleanup", retryable=True) from None

    def _validate(self, path, spec, deadline):
        result = self._run([
            self.media.ffprobe, "-v", "error", "-of", "json", "-count_frames",
            "-show_entries", "format=start_time,duration:stream=codec_type,codec_name,"
            "start_time,duration,width,height,pix_fmt,sample_aspect_ratio,nb_read_frames,"
            "avg_frame_rate,time_base,sample_rate,channels:stream_tags=rotate:stream_side_data=rotation",
            *self.media._input_options(".mp4"), str(path),
        ], path.parent, deadline, render=False)
        try:
            data = json.loads(result.stdout)
            streams = data["streams"]
            video = [s for s in streams if s["codec_type"] == "video"]
            audio = [s for s in streams if s["codec_type"] == "audio"]
            expected_duration = spec.frames * US // FPS
            if (
                len(streams) != 1 + int(spec.has_audio) or len(video) != 1
                or len(audio) != int(spec.has_audio)
                or abs(_time_us(data["format"]["start_time"])) > 2000
                or abs(_time_us(data["format"]["duration"]) - expected_duration) > US // FPS
            ):
                raise ValueError
            v = video[0]
            if (
                v["codec_name"] != "h264" or v["pix_fmt"] != "yuv420p"
                or (v["width"], v["height"]) != (spec.width, spec.height)
                or v["sample_aspect_ratio"] != "1:1" or _parse_rotation(v) != 0
                or int(v["nb_read_frames"]) != spec.frames or v["avg_frame_rate"] != "30/1"
                or abs(_time_us(v["start_time"])) > 2000
                or abs(_time_us(v["duration"]) - expected_duration) > 2000
            ):
                raise ValueError
            if audio:
                a = audio[0]
                if (
                    a["codec_name"] != "aac" or a["channels"] != 2
                    or a["sample_rate"] != str(SAMPLE_RATE)
                    or abs(_time_us(a["start_time"])) > 2000
                    or abs(_time_us(a["duration"]) - expected_duration) > 50_000
                ):
                    raise ValueError
        except (ValueError, TypeError, KeyError):
            raise _fail("invalid_result", "render") from None
        self._run([
            self.media.ffmpeg, "-v", "error", "-nostdin", "-xerror",
            *self.media._input_options(".mp4"), "-i", str(path),
            "-map", "0:v:0", "-map", "0:a:0?", "-threads", "1", "-f", "null", "-",
        ], path.parent, deadline)
        try:
            time_base = tuple(int(n) for n in v["time_base"].split("/"))
            metadata = ProbeMetadata(
                format="mp4", video_codec="h264", audio_codec="aac" if spec.has_audio else None,
                width=spec.width, height=spec.height, duration_us=_time_us(v["duration"]),
                time_base=time_base, video_streams=1, audio_streams=int(spec.has_audio),
                rotation=0, sample_rate_hz=SAMPLE_RATE if spec.has_audio else None,
                channels=2 if spec.has_audio else None,
            )
            from .metadata import valid_export_metadata
            if not valid_export_metadata(metadata):
                raise ValueError
            return metadata
        except (ValueError, KeyError, TypeError):
            raise _fail("invalid_result", "render") from None
