"""Private AI candidate qualification and populated-project acceptance.

Candidate bytes live below the private AI store until an explicit acceptance.
They are never admitted through the ordinary asset/project APIs while private.
"""

from copy import deepcopy
from contextlib import ExitStack
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import tempfile
import uuid

from . import records as r
from . import lifecycle
from ..media import MediaIngestError
from ..media.ingest import _fail, run_media, WorkerLimitError
from ..media.models import AssetRecord, StagedMedia
from ..projects import schema


class _OutputMismatch(Exception):
    """A bounded, fully decoded output disagrees with trusted policy."""


class AICandidateService:
    def __init__(self, asset_service, workflow):
        self.service = asset_service
        self.workflow = workflow

    @staticmethod
    def _identity(path):
        info = path.lstat()
        return {"device": format(info.st_dev, "x"), "inode": format(info.st_ino, "x")}

    def _candidate_dir(self, asset_id):
        r.asset_id(asset_id)
        return self.service.media._asset_dir(asset_id)

    def claim_accepted(self, owner, asset_id):
        """Return an accepted candidate claim without acquiring the writer lock."""
        self.service._owner(owner)
        r.asset_id(asset_id)
        root = self.workflow.store.root
        with self.service.runtime.lock:
            self.service._ready(owner)
            self.service.media._assert_confined(root, self.service.media.root)
            if not root.exists():
                return None
            for directory in sorted(root.iterdir()):
                self.service.media._assert_confined(directory, root)
                r.identity(directory.name, "prj")
                snapshot = self.workflow.store._read(directory / "state.json", missing=True)
                for candidate in snapshot["candidates"]:
                    if candidate["asset_id"] != asset_id:
                        continue
                    if candidate["disposition"] != "accepted" or candidate["acceptance_id"] is None:
                        return None
                    acceptance = next(
                        (item for item in snapshot["acceptances"]
                         if item["acceptance_id"] == candidate["acceptance_id"]),
                        None,
                    )
                    if acceptance is None or acceptance["state"] != "completed":
                        return None
                    return deepcopy(candidate)
        return None

    def accepted_asset_ids(self, owner):
        """Return only owner-bound candidate assets with completed acceptance."""
        self.service._owner(owner)
        root = self.workflow.store.root
        accepted = set()
        with self.service.runtime.lock:
            self.service._ready(owner)
            if not root.exists():
                return accepted
            for directory in sorted(root.iterdir()):
                self.service.media._assert_confined(directory, root)
                if not directory.is_dir() or directory.is_symlink():
                    continue
                try:
                    r.identity(directory.name, "prj")
                    snapshot = self.workflow.store._read(directory / "state.json", missing=True)
                except (MediaIngestError, OSError, ValueError, TypeError, KeyError):
                    continue
                for candidate in snapshot["candidates"]:
                    if candidate["disposition"] != "accepted":
                        continue
                    acceptance = next(
                        (item for item in snapshot["acceptances"]
                         if item["acceptance_id"] == candidate["acceptance_id"]),
                        None,
                    )
                    if acceptance is not None and acceptance["state"] == "completed":
                        accepted.add(candidate["asset_id"])
        return accepted

    def assert_project_writable(self, owner, project_id):
        """Block ordinary saves while a populated fork is prepared."""
        self.service._owner(owner)
        r.identity(project_id, "prj")
        root = self.workflow.store.root
        self.service.media._assert_confined(root, self.service.media.root)
        if not root.exists():
            return
        for directory in sorted(root.iterdir()):
            self.service.media._assert_confined(directory, root)
            if not directory.is_dir() or directory.is_symlink():
                continue
            r.identity(directory.name, "prj")
            snapshot = self.workflow.store._read(directory / "state.json", missing=True)
            if any(
                acceptance["state"] == "prepared"
                and acceptance["destination_project_id"] == project_id
                for acceptance in snapshot["acceptances"]
            ):
                raise _fail("conflict", "save", field="project_id")

    @staticmethod
    def _rational(value):
        if not isinstance(value, str) or "/" not in value:
            raise ValueError
        left, right = value.split("/", 1)
        num, den = int(left), int(right)
        if num <= 0 or den <= 0:
            raise ValueError
        return Fraction(num, den)

    def _details(self, staged, *, allow_delayed_audio=False):
        media = self.service.media
        command = [
            media.ffprobe, "-v", "error", "-print_format", "json",
            "-count_frames", "-show_streams", "-show_format",
            "-show_entries",
            "stream=index,codec_type,codec_name,pix_fmt,width,height,time_base,"
            "start_pts,duration_ts,avg_frame_rate,nb_read_frames,nb_frames,"
            "sample_rate,channels,channel_layout,start_time,duration,tags,"
            "side_data_list:"
            "format=format_name,duration",
            *media._input_options(Path(staged.filename).suffix.lower()),
            str(staged.path),
        ]
        try:
            result = run_media(command, cwd=staged.path.parent,
                               timeout=media.limits.probe_timeout_seconds)
        except (FileNotFoundError, OSError, WorkerLimitError):
            raise _fail("dependency_missing", "probe") from None
        if result.returncode:
            raise _fail("invalid_result", "probe")
        try:
            payload = json.loads(result.stdout)
            streams = payload["streams"]
            if any(item.get("codec_type") not in {"video", "audio"} for item in streams):
                raise ValueError
            video = [item for item in streams if item.get("codec_type") == "video"]
            audio = [item for item in streams if item.get("codec_type") == "audio"]
            if len(video) != 1 or len(audio) > 1:
                raise ValueError
            stream = video[0]
            tags = stream.get("tags") or {}
            side_data = stream.get("side_data_list") or []
            if str(tags.get("rotate", "0")) not in {"0", "0.0"} or any(
                item.get("rotation") not in (None, 0, "0", "0.0")
                for item in side_data if isinstance(item, dict)
            ):
                raise ValueError
            fps = self._rational(stream["avg_frame_rate"])
            time_base = self._rational(stream["time_base"])
            pts = self._frame_pts(staged, time_base)
            frame_count = len(pts)
            period = Fraction(fps.denominator, fps.numerator)
            first = pts[0]
            last_end = pts[-1] + period
            duration = last_end - first
            max_error = max(
                (abs((right - left) - period) for left, right in zip(pts, pts[1:])),
                default=Fraction(0),
            )
            first_pts_us = self._round_us(first)
            last_frame_end_us = self._round_us(last_end)
            duration_us = self._round_us(duration)
            max_cadence_error_us = self._ceil_us(max_error)
            audio_facts = self._audio_facts(
                staged, audio[0], first, require_origin=not allow_delayed_audio,
            ) if audio else None
            format_name = str((payload.get("format") or {}).get("format_name") or "")
            mime_type = self._mime_for_format(format_name)
            if mime_type is None:
                raise ValueError
            return {
                "mime_type": mime_type,
                "byte_length": staged.byte_length, "duration_us": duration_us,
                "width": int(stream["width"]), "height": int(stream["height"]),
                "video_codec": str(stream["codec_name"]), "pixel_format": str(stream["pix_fmt"]),
                "fps": {"num": fps.numerator, "den": fps.denominator},
                "time_base": {"num": time_base.numerator, "den": time_base.denominator},
                "frame_count": frame_count, "first_pts_us": first_pts_us,
                "last_frame_end_us": last_frame_end_us,
                "max_cadence_error_us": max_cadence_error_us,
                "audio": audio_facts,
            }
        except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            raise _fail("invalid_result", "probe") from None

    @staticmethod
    def _mime_for_format(format_name):
        names = {item.strip().casefold() for item in format_name.split(",") if item.strip()}
        if "mp4" in names:
            return "video/mp4"
        if "webm" in names:
            return "video/webm"
        return None

    @staticmethod
    def _epsilon_us(facts):
        # One timestamp tick, bounded by the contract's 2 ms tolerance.
        tick = Fraction(facts["time_base"]["num"], facts["time_base"]["den"])
        return min(2000, AICandidateService._ceil_us(tick))

    @staticmethod
    def _round_us(value):
        scaled = value * 1_000_000
        if scaled >= 0:
            return (scaled.numerator * 2 + scaled.denominator) // (2 * scaled.denominator)
        return -((-scaled.numerator * 2 + scaled.denominator) // (2 * scaled.denominator))

    @staticmethod
    def _ceil_us(value):
        scaled = value * 1_000_000
        return (scaled.numerator + scaled.denominator - 1) // scaled.denominator

    def _frame_pts(self, staged, time_base):
        media = self.service.media
        fd, raw_path = tempfile.mkstemp(prefix=".frames-", suffix=".json", dir=staged.path.parent)
        os.close(fd)
        output = Path(raw_path)
        output.unlink()
        try:
            result = run_media([
                media.ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_frames", "-show_entries", "frame=best_effort_timestamp",
                "-of", "json", "-o", str(output),
                *media._input_options(Path(staged.filename).suffix.lower()), str(staged.path),
            ], cwd=staged.path.parent, timeout=120, kind="decode")
            if result.returncode or not output.is_file() or output.stat().st_size > 4 * 1024 * 1024:
                raise ValueError
            payload = json.loads(output.read_bytes())
            frames = payload["frames"]
            if not isinstance(frames, list) or not 0 < len(frames) <= 7202:
                raise ValueError
            pts = []
            for frame in frames:
                if type(frame) is not dict or set(frame) - {"best_effort_timestamp", "side_data_list"}:
                    raise ValueError
                value = int(frame["best_effort_timestamp"])
                pts.append(value * time_base)
            if any(right <= left for left, right in zip(pts, pts[1:])):
                raise ValueError
            return pts
        except (FileNotFoundError, OSError, WorkerLimitError):
            raise _fail("dependency_missing", "probe") from None
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            raise _fail("invalid_result", "probe") from None
        finally:
            try:
                output.unlink(missing_ok=True)
            except OSError:
                raise _fail("cleanup_pending", "cleanup", retryable=True) from None

    def _audio_facts(
        self, staged, stream, video_origin, *, start_us=None, end_us=None,
        require_origin=True,
    ):
        try:
            rate = int(stream["sample_rate"])
            channels = int(stream["channels"])
            layout = stream.get("channel_layout") or ("mono" if channels == 1 else "stereo")
            if layout not in {"mono", "stereo"} or (layout == "mono") != (channels == 1):
                raise ValueError
            start = Fraction(Decimal(str(stream["start_time"])))
            time_base = self._rational(stream["time_base"])
            if require_origin and start_us is None and start != video_origin:
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidOperation, ZeroDivisionError):
            raise _fail("invalid_result", "probe") from None
        fd, raw_path = tempfile.mkstemp(prefix=".audio-", suffix=".f64le", dir=staged.path.parent)
        os.close(fd)
        output = Path(raw_path)
        try:
            result = run_media([
                self.service.media.ffmpeg, "-hide_banner", "-v", "error", "-xerror",
                "-err_detect", "explode",
                *self.service.media._input_options(Path(staged.filename).suffix.lower()),
                "-i", str(staged.path), "-map", "0:a:0", "-vn", "-sn", "-dn",
                "-acodec", "pcm_f64le", "-f", "f64le", "-y", str(output),
            ], cwd=staged.path.parent, timeout=120, kind="decode")
            if result.returncode or not output.is_file():
                raise ValueError
            size = output.stat().st_size
            stride = channels * 8
            if size <= 0 or size % stride or size > 120 * 96000 * 2 * 8 + 4096:
                raise ValueError
            total_samples = size // stride
            if start_us is None:
                first_sample, samples = 0, total_samples
            else:
                # The source interval is expressed on the one shared video
                # timeline.  Decode order is retained; selection is by exact
                # native sample boundaries and never by a retiming filter.
                frames = self._audio_frames(staged)
                if not frames:
                    raise ValueError
                first_pts = frames[0][0]
                last_end = frames[-1][0] + Fraction(frames[-1][1], rate)
                requested_start = video_origin + Fraction(start_us, 1_000_000)
                requested_end = video_origin + Fraction(end_us, 1_000_000)
                first_sample_fraction = (requested_start - first_pts) * rate
                end_sample_fraction = (requested_end - first_pts) * rate
                if (
                    first_sample_fraction.denominator != 1
                    or end_sample_fraction.denominator != 1
                    or first_sample_fraction < 0
                    or end_sample_fraction <= first_sample_fraction
                    or end_sample_fraction > total_samples
                    or requested_start < first_pts
                    or requested_end > last_end
                ):
                    raise ValueError
                first_sample = first_sample_fraction.numerator
                samples = end_sample_fraction.numerator - first_sample
                if not self._audio_interval_is_contiguous(
                    frames, requested_start, requested_end, rate,
                ):
                    raise ValueError
            header = r.canonical({
                "pcm_format": "f64le", "sample_rate_hz": rate,
                "channels": channels, "channel_layout": layout,
                "sample_count": samples,
            }) + b"\n"
            digest = hashlib.sha256(header)
            with output.open("rb") as handle:
                handle.seek(first_sample * stride)
                remaining = samples * stride
                while chunk := handle.read(1024 * 1024):
                    if remaining <= 0:
                        break
                    chunk = chunk[:remaining]
                    if len(chunk) % 8:
                        raise ValueError
                    clean = bytearray(len(chunk))
                    for offset in range(0, len(chunk), 8):
                        value = struct.unpack_from("<d", chunk, offset)[0]
                        if not math.isfinite(value):
                            raise ValueError
                        struct.pack_into("<d", clean, offset, 0.0 if value == 0.0 else value)
                    digest.update(clean)
                    remaining -= len(chunk)
                if remaining != 0:
                    raise ValueError
            duration_us = self._round_us(Fraction(samples, rate))
            return {
                "codec": str(stream["codec_name"]), "sample_rate_hz": rate,
                "channels": channels, "channel_layout": layout,
                "duration_us": duration_us, "sample_count": samples,
                "pcm_format": "f64le", "pcm_digest": "sha256:" + digest.hexdigest(),
            }
        except (FileNotFoundError, OSError, WorkerLimitError):
            raise _fail("dependency_missing", "probe") from None
        except (KeyError, TypeError, ValueError, struct.error):
            raise _fail("invalid_result", "probe") from None
        finally:
            try:
                output.unlink(missing_ok=True)
            except OSError:
                raise _fail("cleanup_pending", "cleanup", retryable=True) from None

    def _audio_frames(self, staged):
        fd, raw_path = tempfile.mkstemp(
            prefix=".audio-frames-", suffix=".json", dir=staged.path.parent,
        )
        os.close(fd)
        output = Path(raw_path)
        try:
            result = run_media([
                self.service.media.ffprobe, "-v", "error",
                "-select_streams", "a:0", "-show_frames",
                "-show_entries", "frame=best_effort_timestamp,nb_samples",
                "-of", "json", "-o", str(output),
                *self.service.media._input_options(Path(staged.filename).suffix.lower()),
                str(staged.path),
            ], cwd=staged.path.parent, timeout=120, kind="decode")
            if result.returncode or not output.is_file() or output.stat().st_size > 4 * 1024 * 1024:
                raise ValueError
            payload = json.loads(output.read_bytes())
            # Audio PTS is in the stream time base; re-probe the stream so the
            # frame helper never trusts a filename or a caller-provided rate.
            probe = run_media([
                self.service.media.ffprobe, "-v", "error", "-select_streams", "a:0",
                "-show_entries", "stream=time_base,sample_rate",
                "-of", "json",
                *self.service.media._input_options(Path(staged.filename).suffix.lower()),
                str(staged.path),
            ], cwd=staged.path.parent, timeout=120, kind="decode")
            if probe.returncode:
                raise ValueError
            stream = json.loads(probe.stdout)["streams"][0]
            base = self._rational(stream["time_base"])
            rate = int(stream["sample_rate"])
            frames = []
            for frame in payload["frames"]:
                pts = int(frame["best_effort_timestamp"])
                count = int(frame["nb_samples"])
                if count <= 0:
                    raise ValueError
                frames.append((pts * base, count))
            if not frames or any(
                right[0] != left[0] + Fraction(left[1], rate)
                for left, right in zip(frames, frames[1:])
            ):
                raise ValueError
            return frames
        except (FileNotFoundError, OSError, WorkerLimitError):
            raise _fail("dependency_missing", "probe") from None
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            raise _fail("invalid_result", "probe") from None
        finally:
            try:
                output.unlink(missing_ok=True)
            except OSError:
                raise _fail("cleanup_pending", "cleanup", retryable=True) from None

    @staticmethod
    def _audio_interval_is_contiguous(frames, start, end, rate):
        cursor = start
        for pts, count in frames:
            frame_end = pts + Fraction(count, rate)
            if frame_end <= cursor:
                continue
            if pts > cursor:
                return False
            if end <= frame_end:
                return ((end - pts) * rate).denominator == 1
            cursor = frame_end
        return False

    def _policy(self, snapshot, plan):
        return self.workflow._value(
            snapshot, plan["binding"]["output_policy_digest"], "output_policy",
        )

    def _source_audio_facts(self, owner, plan, project):
        source = plan["binding"]["source"]
        asset = self.service.asset(owner, source["asset_id"])
        staged = StagedMedia(
            "source_check", "source." + asset.metadata.format, "video",
            asset.storage_path, asset.byte_length, asset.content_sha256,
        )
        details = self._details(staged, allow_delayed_audio=True)
        if details["audio"] is None:
            return None
        # `_details` proves the source video origin and stream shape.  Reprobe
        # the audio stream for the exact selected native sample window.
        command = [
            self.service.media.ffprobe, "-v", "error", "-print_format", "json",
            "-show_streams", "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels,channel_layout,"
            "start_time,time_base",
            *self.service.media._input_options(Path(staged.filename).suffix.lower()),
            str(staged.path),
        ]
        result = run_media(command, cwd=staged.path.parent,
                           timeout=self.service.media.limits.probe_timeout_seconds)
        if result.returncode:
            raise _fail("invalid_result", "probe")
        try:
            streams = json.loads(result.stdout)["streams"]
            audio = [item for item in streams if item.get("codec_type") == "audio"]
            video = [item for item in streams if item.get("codec_type") == "video"]
            first = self._frame_pts(
                staged, self._rational(video[0]["time_base"]),
            )[0]
            return self._audio_facts(
                staged, audio[0], first,
                start_us=source["source_in_us"],
                end_us=source["source_out_us"],
            )
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
            raise _fail("invalid_result", "probe") from None

    def _qualify_facts(self, owner, plan, project, facts, policy):
        epsilon = self._epsilon_us(facts)
        if abs(facts["first_pts_us"]) > epsilon or facts["max_cadence_error_us"] > epsilon:
            raise _OutputMismatch("timing")
        if abs(
            facts["last_frame_end_us"] - facts["first_pts_us"]
            - policy["expected_duration_us"]
        ) > epsilon:
            raise _OutputMismatch("duration")
        if facts["mime_type"] != policy["mime_type"] or (
            facts["video_codec"] != policy["video_codec"]
            or facts["pixel_format"] != policy["pixel_format"]
            or (facts["width"], facts["height"]) != (
                policy["canvas"]["width"], policy["canvas"]["height"]
            )
            or facts["fps"] != policy["fps"]
        ):
            raise _OutputMismatch("output")
        audio = facts["audio"]
        expected_audio = policy["audio"]
        if policy["audio_policy"] == "silent":
            if audio is not None:
                raise _OutputMismatch("audio")
            return
        if policy["audio_policy"] == "use_generated":
            if audio is None or expected_audio is None or any(
                audio[name] != expected_audio[name]
                for name in ("codec", "sample_rate_hz", "channels")
            ):
                raise _OutputMismatch("audio")
            if abs(audio["duration_us"] - policy["expected_duration_us"]) > (
                1_000_000 // audio["sample_rate_hz"] + epsilon
            ):
                raise _OutputMismatch("audio")
            return
        if policy["audio_policy"] != "preserve_source":
            raise _OutputMismatch("audio")
        source_audio = self._source_audio_facts(owner, plan, project)
        if (audio is None) != (source_audio is None):
            raise _OutputMismatch("audio")
        if audio is not None and (
            audio["sample_rate_hz"] != source_audio["sample_rate_hz"]
            or audio["channels"] != source_audio["channels"]
            or audio["channel_layout"] != source_audio["channel_layout"]
            or audio["sample_count"] != source_audio["sample_count"]
            or audio["pcm_digest"] != source_audio["pcm_digest"]
        ):
            raise _OutputMismatch("audio")

    def _prepare_private(self, asset_id, staged, metadata):
        """Build a complete private asset directory beside the staged bytes."""
        media = self.service.media
        target = self._candidate_dir(asset_id)
        if target.exists():
            raise _fail("conflict", "publish", field="asset_id")
        directory = Path(tempfile.mkdtemp(prefix=".candidate-", dir=staged.path.parent))
        media._assert_confined(directory, media.staging_root)
        original = directory / "original"
        manifest = directory / "asset.json"
        try:
            os.replace(staged.path, original)
            record = AssetRecord(
                asset_id=asset_id, kind="video", origin="ai_candidate",
                content_sha256=staged.content_sha256,
                byte_length=staged.byte_length, state="ready",
                metadata=metadata, storage_path=target / "original",
            )
            raw = json.dumps({**record.as_view(), "content_sha256": record.content_sha256},
                             ensure_ascii=True, sort_keys=True,
                             separators=(",", ":")).encode("ascii")
            with manifest.open("xb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            return directory, original, manifest, target
        except OSError:
            try:
                shutil.rmtree(directory)
            except OSError:
                pass
            raise _fail("disk_space", "publish", retryable=True) from None

    def _publish_private(self, directory, target):
        media = self.service.media
        media._assert_confined(directory, media.staging_root)
        media._assert_confined(target, media.assets_root)
        if target.exists():
            raise _fail("conflict", "publish", field="asset_id")
        try:
            os.rename(directory, target)
            if os.name != "nt":
                fd = os.open(media.assets_root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        except OSError:
            if target.exists():
                raise _fail("conflict", "publish") from None
            raise _fail("disk_space", "publish", retryable=True) from None

    def _candidate_context(self, owner, snapshot, task):
        submit = next(item for item in snapshot["submits"] if item["submit_id"] == task["submit_id"])
        if submit["plan"]["operation"] != "edit":
            raise _fail("conflict", "preflight", field="task")
        _, plan = self.workflow._locate_plan(owner, submit["plan"])
        if task["state"] not in {"downloading", "submitted", "polling"}:
            raise _fail("conflict", "publish", field="task")
        return submit, plan

    def _set_material(self, snapshot, material, **changes):
        material.update(changes, revision=material["revision"] + 1,
                        updated_at=lifecycle._now())

    def _fail_edit(self, owner, task_id, reason="invalid_result"):
        with self.workflow._locked(owner):
            snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
            return self.workflow._finish_task(snapshot, task, "failed", reason_code=reason)

    def complete_edit(self, owner, task_id, output):
        r.identity(task_id, "task")
        if not isinstance(output, (bytes, bytearray, memoryview)):
            return self._fail_edit(owner, task_id)
        staged = None
        candidate_directory = None
        candidate_target = None
        disposition = "private"
        with self.workflow._locked(owner):
            snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
            submit, plan = self._candidate_context(owner, snapshot, task)
            policy = self._policy(snapshot, plan)
            material = next(
                item for item in snapshot["materializations"]
                if item["task_id"] == task_id
            )
            candidate_id = material["candidate_id"]
            asset_id = material["asset_id"]
            suffix = ".mp4" if policy["container"] == "mp4" else ".webm"
            raw = bytes(output)
        try:
            staged = self.service.media.stage_stream(
                "ai_candidate_" + uuid.uuid4().hex, "candidate" + suffix, raw,
            )
            metadata = self.service.media.probe(staged)
            facts = self._details(staged)
            project = self.service.projects._read(
                self.service.projects._path(plan["binding"]["project_id"]),
            )
            try:
                self._qualify_facts(owner, plan, project, facts, policy)
            except _OutputMismatch:
                # A fully decoded, bounded output with a trusted-but-mismatched
                # shape remains available for comparison.  Hard decode/probe
                # failures never reach this branch and produce no candidate.
                disposition = "mismatch"
            facts = r.validate_record("candidates", {
                "record_version": 1, "candidate_id": candidate_id, "revision": 1,
                "task_id": task_id, "plan": submit["plan"], "asset_id": asset_id,
                "digest": "sha256:" + staged.content_sha256, "facts": facts,
                "disposition": "private", "acceptance_id": None,
                "created_at": lifecycle._now(), "updated_at": lifecycle._now(),
            })["facts"]
            directory, original, manifest, target = self._prepare_private(
                asset_id, staged, metadata,
            )
            candidate_directory = directory
            candidate_target = target
            with self.workflow._locked(owner):
                snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
                material = next(item for item in snapshot["materializations"] if item["task_id"] == task_id)
                if material["candidate_id"] != candidate_id or material["asset_id"] != asset_id:
                    raise _fail("conflict", "publish", field="materialization")
                self._set_material(snapshot, material, state="staging",
                                   stage_identity=self._identity(directory),
                                   original_identity=self._identity(original),
                                   manifest_identity=self._identity(manifest))
                # Materialization identity issuance is its own durable
                # boundary. A later crash must leave a known staging record,
                # never an in-memory claim that can be mistaken for publish.
                self.workflow._commit(snapshot)

            self._publish_private(directory, target)

            with self.workflow._locked(owner):
                snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
                material = next(item for item in snapshot["materializations"] if item["task_id"] == task_id)
                if material["candidate_id"] != candidate_id or material["asset_id"] != asset_id:
                    raise _fail("conflict", "publish", field="materialization")
                if (
                    material["state"] != "staging"
                    or self._identity(target) != material["stage_identity"]
                    or self._identity(target / "original") != material["original_identity"]
                    or self._identity(target / "asset.json") != material["manifest_identity"]
                ):
                    raise _fail("conflict", "publish", field="materialization")
                record = self.service.media._read_record(target)
                if (
                    record is None or record.origin != "ai_candidate"
                    or record.asset_id != asset_id
                    or record.content_sha256 != staged.content_sha256
                    or record.byte_length != staged.byte_length
                ):
                    raise _fail("invalid_result", "publish", field="candidate")
                snapshot["candidates"].append({
                    "record_version": 1, "candidate_id": candidate_id, "revision": 1,
                    "task_id": task_id, "plan": submit["plan"], "asset_id": asset_id,
                    "digest": "sha256:" + staged.content_sha256, "facts": deepcopy(facts),
                    "disposition": disposition, "acceptance_id": None,
                    "created_at": lifecycle._now(), "updated_at": lifecycle._now(),
                })
                self._set_material(snapshot, material, state="published",
                                   reserved_bytes=0, digest="sha256:" + staged.content_sha256,
                                   byte_length=staged.byte_length)
                self.workflow._change_task(
                    task, state="completed" if disposition == "private" else "failed",
                    reason_code=None if disposition == "private" else "invalid_result",
                    result_ref={"kind": "candidate", "id": candidate_id, "revision": 1},
                )
                self.workflow._settle(snapshot, task_id)
                return deepcopy(task)
        except (MediaIngestError, OSError, ValueError, KeyError, TypeError):
            return self._fail_edit(owner, task_id)
        finally:
            # A staged file is moved into the known candidate directory before
            # publication.  If qualification or the durable settlement fails,
            # remove only that exact issued directory, then release the stage
            # reservation.  Never scan or delete by a caller-controlled name.
            if candidate_directory is not None and candidate_directory.exists():
                try:
                    self.service.media._assert_confined(
                        candidate_directory, self.service.media.staging_root,
                    )
                    if candidate_target is None or not candidate_target.exists():
                        shutil.rmtree(candidate_directory)
                except OSError:
                    pass
            # ``os.replace`` moves the issued stage path, so the normal
            # cleanup guard intentionally refuses it.  Once the candidate is
            # published (or the exact staging directory was removed), retire
            # that manager-owned lease explicitly.
            if staged is not None and staged.path not in self.service.media._issued:
                try:
                    self.service.media._probed.pop(staged.path, None)
                    self.service.media._release_reservation(staged.job_id)
                except (AttributeError, MediaIngestError):
                    pass
            if staged is not None:
                try:
                    self.service.media.cleanup_staged(staged)
                except MediaIngestError:
                    pass

    @lifecycle._port
    def preview_candidate(self, owner, candidate_id):
        r.identity(candidate_id, "cand")
        with self.workflow._locked(owner):
            _, candidate = self.workflow._locate(owner, "candidates", "candidate_id", candidate_id)
            if candidate["disposition"] not in {"private", "mismatch"}:
                raise _fail("conflict", "lookup", field="candidate")
            return {
                "candidate_id": candidate["candidate_id"], "revision": candidate["revision"],
                "plan": deepcopy(candidate["plan"]), "facts": deepcopy(candidate["facts"]),
                "disposition": candidate["disposition"],
            }

    @lifecycle._port
    def discard_candidate(self, owner, candidate_id, expected_candidate_revision):
        r.identity(candidate_id, "cand")
        r.number(expected_candidate_revision)
        with self.workflow._locked(owner):
            snapshot, candidate = self.workflow._locate(owner, "candidates", "candidate_id", candidate_id)
            if candidate["revision"] != expected_candidate_revision:
                raise _fail("conflict", "publish", field="candidate_revision")
            if candidate["disposition"] not in {"private", "mismatch"}:
                return deepcopy(candidate)
            candidate.update(disposition="discarded", revision=candidate["revision"] + 1,
                             updated_at=lifecycle._now())
            self.workflow._commit(snapshot)
            return deepcopy(candidate)

    def _candidate_asset(self, candidate):
        directory = self._candidate_dir(candidate["asset_id"])
        record = self.service.media._read_record(directory)
        if (
            record is None or record.origin != "ai_candidate"
            or record.asset_id != candidate["asset_id"]
            or "sha256:" + record.content_sha256 != candidate["digest"]
            or record.byte_length != candidate["facts"]["byte_length"]
        ):
            raise _fail("conflict", "preflight", field="candidate")
        staged = StagedMedia(
            "candidate_check", "candidate." + record.metadata.format, "video",
            record.storage_path, record.byte_length, record.content_sha256,
        )
        facts = self._details(staged)
        if not r._equal(facts, candidate["facts"]):
            raise _fail("conflict", "preflight", field="candidate")
        return record, staged, facts

    @staticmethod
    def _new_clip_id():
        return "clip_" + uuid.uuid4().hex

    def _destination(self, project, plan, candidate, acceptance_id, destination_id):
        binding = plan["binding"]
        selected = binding["source"]
        duration = selected["source_out_us"] - selected["source_in_us"]
        if candidate["facts"]["duration_us"] != duration:
            raise _fail("conflict", "preflight", field="duration")
        draft = deepcopy(project)
        now = lifecycle._now()
        draft.update(
            project_id=destination_id, revision=1,
            created_at=now, updated_at=now, candidate_refs=[],
        )
        draft["asset_refs"].append({
            "asset_id": candidate["asset_id"], "kind": "video",
            "digest": candidate["digest"],
        })
        picture = draft["tracks"][0]
        rebuilt = []
        found = False
        for clip in picture["clips"]:
            if clip["clip_id"] != binding["clip_id"]:
                rebuilt.append(clip)
                continue
            found = True
            if not (
                clip["asset_id"] == selected["asset_id"]
                and clip["source_in_us"] <= selected["source_in_us"]
                < selected["source_out_us"] <= clip["source_out_us"]
            ):
                raise _fail("conflict", "preflight", field="source")
            segments = []
            if selected["source_in_us"] > clip["source_in_us"]:
                prefix = deepcopy(clip)
                prefix["source_out_us"] = selected["source_in_us"]
                prefix["duration_us"] = prefix["source_out_us"] - prefix["source_in_us"]
                segments.append(prefix)
            candidate_clip = {
                "clip_id": clip["clip_id"] if not segments else self._new_clip_id(),
                "asset_id": candidate["asset_id"], "source_in_us": 0,
                "source_out_us": duration, "timeline_start_us": 0,
                "duration_us": duration, "playback_rate": {"num": 1, "den": 1},
            }
            if project["schema_version"] == 2:
                policy = self._policy_from_plan(plan)
                if candidate["facts"]["audio"] is None:
                    candidate_clip["audio"] = None
                elif policy["audio_policy"] == "preserve_source":
                    if clip["audio"] is None:
                        raise _fail("conflict", "preflight", field="audio")
                    candidate_clip["audio"] = deepcopy(clip["audio"])
                else:
                    candidate_clip["audio"] = {"muted": False, "gain_milli": 1000}
            elif candidate["facts"]["audio"] is not None:
                raise _fail("unsupported_capability", "preflight", field="audio")
            segments.append(candidate_clip)
            if selected["source_out_us"] < clip["source_out_us"]:
                suffix = deepcopy(clip)
                suffix["clip_id"] = self._new_clip_id()
                suffix["source_in_us"] = selected["source_out_us"]
                suffix["duration_us"] = suffix["source_out_us"] - suffix["source_in_us"]
                segments.append(suffix)
            start = clip["timeline_start_us"]
            for index, segment in enumerate(segments):
                if index and segment["clip_id"] == clip["clip_id"]:
                    segment["clip_id"] = self._new_clip_id()
                segment["timeline_start_us"] = start
                start += segment["duration_us"]
            rebuilt.extend(segments)
        if not found or len(rebuilt) > schema.MAX_PICTURE_CLIPS:
            raise _fail("conflict", "preflight", field="tracks")
        picture["clips"] = rebuilt
        return schema.validate(draft)

    def _policy_from_plan(self, plan):
        snapshot = self.workflow.store._read(
            self.workflow.store._path(plan["binding"]["project_id"]), missing=True,
        )
        return self._policy(snapshot, plan)

    def _all_assets(self, owner, project, candidate_asset, resources):
        assets = {}
        for ref in project["asset_refs"]:
            asset = self.service.asset(owner, ref["asset_id"])
            if (
                asset.kind != ref["kind"] or asset.state != "ready"
                or "sha256:" + asset.content_sha256 != ref["digest"]
            ):
                raise _fail("conflict", "preflight", field="asset_refs")
            resources.enter_context(self.service.runtime.lease(asset.storage_path))
            length, digest = self.service.media._hash_file(asset.storage_path)
            if length != asset.byte_length or "sha256:" + digest != ref["digest"]:
                raise _fail("conflict", "preflight", field="asset_refs")
            assets[asset.asset_id] = asset
        resources.enter_context(self.service.runtime.lease(candidate_asset.storage_path))
        assets[candidate_asset.asset_id] = candidate_asset
        return assets

    def _prepared(self, snapshot, candidate):
        return next((
            item for item in snapshot["acceptances"]
            if item["candidate_id"] == candidate["candidate_id"]
        ), None)

    def _snapshot_value(self, snapshot, digest):
        return self.workflow._value(snapshot, digest, "project_snapshot")

    def _settle_acceptance(self, snapshot, candidate, acceptance, state):
        acceptance["state"] = state
        acceptance["updated_at"] = lifecycle._now()
        if state == "completed":
            candidate.update(
                disposition="accepted", acceptance_id=acceptance["acceptance_id"],
                revision=candidate["revision"] + 1, updated_at=acceptance["updated_at"],
            )
        snapshot["metadata_reservations"] = [
            item for item in snapshot["metadata_reservations"]
            if item["operation_id"] != acceptance["acceptance_id"]
        ]
        return self.workflow._commit(snapshot, settlement_id=acceptance["acceptance_id"])

    @lifecycle._port
    def accept_candidate(self, owner, candidate_id, expected_candidate_revision,
                         expected_project_revision):
        r.identity(candidate_id, "cand")
        r.number(expected_candidate_revision)
        r.number(expected_project_revision)
        with self.workflow._locked(owner) as resources:
            snapshot, candidate = self.workflow._locate(
                owner, "candidates", "candidate_id", candidate_id,
            )
            existing = self._prepared(snapshot, candidate)
            if existing and existing["state"] == "completed":
                # Completion increments the candidate revision exactly once;
                # replay therefore supplies the current accepted revision,
                # while the receipt retains the private revision it consumed.
                if expected_candidate_revision not in {
                    existing["candidate_revision"], existing["candidate_revision"] + 1,
                } or candidate["revision"] != expected_candidate_revision:
                    raise _fail("conflict", "preflight", field="candidate_revision")
                destination = self._snapshot_value(snapshot, existing["destination_snapshot_digest"])
                if not r._equal(self.service.projects._read(
                    self.service.projects._path(existing["destination_project_id"]),
                ), destination):
                    raise _fail("conflict", "lookup", field="destination_project_id")
                return destination
            if candidate["disposition"] != "private" or (
                candidate["revision"] != expected_candidate_revision
                or candidate["plan"]["operation"] != "edit"
                or candidate["plan"]["plan_id"] == ""
            ):
                raise _fail("conflict", "preflight", field="candidate_revision")
            _, plan = self.workflow._locate_plan(owner, candidate["plan"])
            if plan["binding"]["project_id"] != snapshot["project_id"]:
                raise _fail("conflict", "preflight", field="project_id")
            if plan["binding"]["expected_project_revision"] != expected_project_revision:
                raise _fail("conflict", "preflight", field="project_revision")
            self.workflow._revalidate(owner, snapshot, plan, resources, expiry=False)
            project = self.service.projects._read(
                self.service.projects._path(plan["binding"]["project_id"]),
            )
            if project["revision"] != expected_project_revision:
                raise _fail("conflict", "preflight", field="project_revision")
            candidate_asset, candidate_staged, candidate_facts = self._candidate_asset(candidate)
            self._qualify_facts(owner, plan, project, candidate_facts, self._policy(snapshot, plan))
            assets = self._all_assets(owner, project, candidate_asset, resources)
            if existing is None:
                acceptance_id = lifecycle._id("acc")
                destination_id = lifecycle._id("prj")
                destination = self._destination(
                    project, plan, candidate, acceptance_id, destination_id,
                )
                value = r.make_value("project_snapshot", destination)
                snapshot["values"].append(value)
                now = lifecycle._now()
                acceptance = {
                    "record_version": 1, "acceptance_id": acceptance_id,
                    "candidate_id": candidate_id,
                    "candidate_revision": candidate["revision"],
                    "source_project_id": project["project_id"],
                    "source_project_revision": project["revision"],
                    "source_project_digest": "sha256:" + hashlib.sha256(
                        schema.encode(project)).hexdigest(),
                    "plan_digest": r.digest(plan),
                    "destination_project_id": destination_id,
                    "destination_snapshot_digest": value["digest"],
                    "state": "prepared", "created_at": now, "updated_at": now,
                }
                snapshot["acceptances"].append(acceptance)
                snapshot["metadata_reservations"].append({
                    "operation_id": acceptance_id,
                    "reserved_bytes": r.ACCEPT_RESERVATION,
                    "reserved_records": 4,
                })
                snapshot = self.workflow._commit(snapshot)
                candidate = next(item for item in snapshot["candidates"] if item["candidate_id"] == candidate_id)
                acceptance = next(item for item in snapshot["acceptances"] if item["acceptance_id"] == acceptance_id)
            elif existing["state"] == "interrupted":
                acceptance = existing
                destination = self._snapshot_value(snapshot, acceptance["destination_snapshot_digest"])
                acceptance["state"] = "prepared"
                acceptance["updated_at"] = lifecycle._now()
                snapshot["metadata_reservations"].append({
                    "operation_id": acceptance["acceptance_id"],
                    "reserved_bytes": r.ACCEPT_RESERVATION,
                    "reserved_records": 4,
                })
                snapshot = self.workflow._commit(snapshot)
                candidate = next(item for item in snapshot["candidates"] if item["candidate_id"] == candidate_id)
                acceptance = next(item for item in snapshot["acceptances"] if item["acceptance_id"] == acceptance["acceptance_id"])
            else:
                raise _fail("conflict", "preflight", field="acceptance")
            try:
                self.service.projects._write_populated_fork(owner, destination, assets)
            except Exception:
                path = self.service.projects._path(acceptance["destination_project_id"])
                state = "conflict" if path.exists() else "interrupted"
                self._settle_acceptance(snapshot, candidate, acceptance, state)
                raise
            snapshot = self._settle_acceptance(snapshot, candidate, acceptance, "completed")
            return deepcopy(destination)

    def _recover_locked(self):
        root = self.workflow.store.root
        if not root.exists():
            return
        for directory in sorted(root.iterdir()):
            snapshot = self.workflow.store._read(directory / "state.json", missing=True)
            for acceptance in list(snapshot["acceptances"]):
                if acceptance["state"] != "prepared":
                    continue
                candidate = next(item for item in snapshot["candidates"]
                                 if item["candidate_id"] == acceptance["candidate_id"])
                destination = self._snapshot_value(snapshot, acceptance["destination_snapshot_digest"])
                path = self.service.projects._path(acceptance["destination_project_id"])
                try:
                    self._candidate_asset(candidate)
                    candidate_valid = True
                except (MediaIngestError, OSError, ValueError, KeyError, TypeError):
                    candidate_valid = False
                if not candidate_valid:
                    state = "conflict"
                elif not path.exists():
                    state = "interrupted"
                else:
                    try:
                        state = "completed" if r._equal(
                            self.service.projects._read(path), destination,
                        ) else "conflict"
                    except (MediaIngestError, OSError, ValueError, KeyError, TypeError):
                        state = "conflict"
                snapshot = self._settle_acceptance(snapshot, candidate, acceptance, state)
