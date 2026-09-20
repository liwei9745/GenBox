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
import stat
import struct
import subprocess
import tempfile
import threading
import uuid

from . import records as r
from . import lifecycle
from ..media import MediaIngestError
from ..media.ingest import _fail, run_media, WorkerLimitError
from ..media.models import AssetRecord, StagedMedia
from ..media.worker import check_cancelled, execution_scope, work_budget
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
                    self._verify_claim(snapshot, candidate)
                    return deepcopy(candidate)
        return None

    def _verify_claim(self, snapshot, candidate):
        directory = self._candidate_dir(candidate["asset_id"])
        with self.service.runtime.lease(directory / "original"):
            record = self.service.media._read_record(directory)
            material = next(
                item for item in snapshot["materializations"]
                if item["task_id"] == candidate["task_id"]
            )
            facts = candidate["facts"]
            if (
                record is None or record.origin != "ai_candidate"
                or record.kind != "video" or record.state != "ready"
                or record.asset_id != candidate["asset_id"]
                or "sha256:" + record.content_sha256 != candidate["digest"]
                or record.byte_length != facts["byte_length"]
                or self._identity(directory) != material["stage_identity"]
                or self._identity(directory / "original") != material["original_identity"]
                or self._identity(directory / "asset.json") != material["manifest_identity"]
            ):
                raise _fail("conflict", "lookup", field="candidate")
            metadata, audio = record.metadata, facts["audio"]
            if (
                metadata.format != facts["mime_type"].split("/")[1]
                or metadata.width != facts["width"] or metadata.height != facts["height"]
                or metadata.video_codec != facts["video_codec"]
                or metadata.rotation != 0 or metadata.video_streams != 1
                or metadata.time_base != (facts["time_base"]["num"], facts["time_base"]["den"])
                or metadata.audio_streams != int(audio is not None)
                or metadata.audio_codec != (audio["codec"] if audio else None)
                or metadata.sample_rate_hz != (audio["sample_rate_hz"] if audio else None)
                or metadata.channels != (audio["channels"] if audio else None)
                or metadata.duration_us is None
                or abs(metadata.duration_us - facts["duration_us"]) > self._epsilon_us(facts)
            ):
                raise _fail("conflict", "lookup", field="candidate")
            return record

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

    def _decoder_temp(self, staged, prefix, suffix):
        fd, raw_path = tempfile.mkstemp(prefix=prefix, suffix=suffix, dir=staged.path.parent)
        try:
            info = os.fstat(fd)
            handle = os.fdopen(fd, "w+b")
            return Path(raw_path), handle, {
                "device": format(info.st_dev, "x"), "inode": format(info.st_ino, "x"),
            }
        except Exception:
            os.close(fd)
            raise

    def _remove_decoder_temp(self, path, identity):
        try:
            self.service.media._assert_confined(path, self.service.media.root)
            info = path.lstat()
            if (
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or self._identity(path) != identity
            ):
                raise _fail("cleanup_pending", "cleanup")
            path.unlink()
        except FileNotFoundError:
            pass
        except (OSError, MediaIngestError):
            raise _fail("cleanup_pending", "cleanup", retryable=True) from None

    def _frame_pts(self, staged, time_base):
        media = self.service.media
        output, handle, identity = self._decoder_temp(staged, ".frames-", ".json")
        try:
            result = run_media([
                media.ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_frames", "-show_entries", "frame=best_effort_timestamp",
                "-of", "json",
                *media._input_options(Path(staged.filename).suffix.lower()), str(staged.path),
            ], cwd=staged.path.parent, timeout=120, kind="decode",
                stdout_sink=handle, stdout_limit=4 * 1024 * 1024)
            handle.flush()
            if result.returncode or os.fstat(handle.fileno()).st_size > 4 * 1024 * 1024:
                raise ValueError
            handle.seek(0)
            payload = json.load(handle)
            frames = payload["frames"]
            if not isinstance(frames, list) or not 0 < len(frames) <= 7202:
                raise ValueError
            pts = []
            for frame in frames:
                check_cancelled()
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
            handle.close()
            self._remove_decoder_temp(output, identity)

    def _audio_facts(
        self, staged, stream, video_origin, *, start_us=None, end_us=None,
        require_origin=True,
    ):
        try:
            rate = int(stream["sample_rate"])
            channels = int(stream["channels"])
            layout = stream["channel_layout"]
            if not 8000 <= rate <= 96000 or channels not in {1, 2}:
                raise ValueError
            if layout not in {"mono", "stereo"} or (layout == "mono") != (channels == 1):
                raise ValueError
            start = Fraction(Decimal(str(stream["start_time"])))
            time_base = self._rational(stream["time_base"])
            if require_origin and start_us is None and start != video_origin:
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidOperation, ZeroDivisionError):
            raise _fail("invalid_result", "probe") from None
        output, handle, identity = self._decoder_temp(staged, ".audio-", ".f64le")
        try:
            frames = self._audio_frames(staged, time_base)
            total_samples = sum(count for _, count in frames)
            selection_filter = []
            if start_us is None:
                samples = total_samples
                if require_origin and (
                    frames[0][0] != video_origin or not self._audio_interval_is_contiguous(
                        frames, video_origin, video_origin + Fraction(total_samples, rate), rate,
                    )
                ):
                    raise ValueError
            else:
                # Slice decoded samples without rebasing audio PTS, resampling
                # or materializing an unrelated full-length source PCM file.
                requested_start = video_origin + Fraction(start_us, 1_000_000)
                requested_end = video_origin + Fraction(end_us, 1_000_000)
                first_sample, samples = self._audio_window(
                    frames, requested_start, requested_end, rate,
                )
                selection_filter = [
                    "-af", f"atrim=start_sample={first_sample}:end_sample={first_sample + samples}",
                ]
            if not 0 < samples <= 120 * rate + 192:
                raise ValueError
            result = run_media([
                self.service.media.ffmpeg, "-hide_banner", "-v", "error", "-xerror",
                "-err_detect", "explode",
                *self.service.media._input_options(Path(staged.filename).suffix.lower()),
                "-i", str(staged.path), "-map", "0:a:0", "-vn", "-sn", "-dn",
                *selection_filter,
                "-acodec", "pcm_f64le", "-f", "f64le", "pipe:1",
            ], cwd=staged.path.parent, timeout=120, kind="decode",
                stdout_sink=handle, stdout_limit=120 * 96000 * 2 * 8 + 4096)
            handle.flush()
            if result.returncode:
                raise ValueError
            size = os.fstat(handle.fileno()).st_size
            stride = channels * 8
            if size <= 0 or size % stride or size > 120 * 96000 * 2 * 8 + 4096:
                raise ValueError
            if size // stride != samples:
                raise ValueError
            header = r.canonical({
                "pcm_format": "f64le", "sample_rate_hz": rate,
                "channels": channels, "channel_layout": layout,
                "sample_count": samples,
            }) + b"\n"
            digest = hashlib.sha256(header)
            handle.seek(0)
            remaining = samples * stride
            while chunk := handle.read(1024 * 1024):
                check_cancelled()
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
            handle.close()
            self._remove_decoder_temp(output, identity)

    def _audio_frames(self, staged, time_base):
        output, handle, identity = self._decoder_temp(staged, ".audio-frames-", ".json")
        try:
            result = run_media([
                self.service.media.ffprobe, "-v", "error",
                "-select_streams", "a:0", "-show_frames",
                "-show_entries", "frame=best_effort_timestamp,nb_samples",
                "-of", "json",
                *self.service.media._input_options(Path(staged.filename).suffix.lower()),
                str(staged.path),
            ], cwd=staged.path.parent, timeout=120, kind="decode",
                stdout_sink=handle, stdout_limit=4 * 1024 * 1024)
            handle.flush()
            if result.returncode or os.fstat(handle.fileno()).st_size > 4 * 1024 * 1024:
                raise ValueError
            handle.seek(0)
            payload = json.load(handle)
            frames = []
            for frame in payload["frames"]:
                check_cancelled()
                pts = int(frame["best_effort_timestamp"])
                count = int(frame["nb_samples"])
                if count <= 0:
                    raise ValueError
                frames.append((pts * time_base, count))
            if not frames:
                raise ValueError
            return frames
        except (FileNotFoundError, OSError, WorkerLimitError):
            raise _fail("dependency_missing", "probe") from None
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            raise _fail("invalid_result", "probe") from None
        finally:
            handle.close()
            self._remove_decoder_temp(output, identity)

    @staticmethod
    def _audio_interval_is_contiguous(frames, start, end, rate):
        try:
            AICandidateService._audio_window(frames, start, end, rate)
        except ValueError:
            return False
        return True

    @staticmethod
    def _audio_window(frames, start, end, rate):
        """Map continuous timeline coverage to an unchanged decoded PCM slice."""
        if end <= start:
            raise ValueError
        cursor, offset, first, total = start, 0, None, 0
        for pts, count in frames:
            check_cancelled()
            frame_end = pts + Fraction(count, rate)
            if frame_end <= start or pts >= end:
                offset += count
                continue
            left, right = max(start, pts), min(end, frame_end)
            if left != cursor:
                raise ValueError
            in_sample, out_sample = (left - pts) * rate, (right - pts) * rate
            if in_sample.denominator != 1 or out_sample.denominator != 1:
                raise ValueError
            if first is None:
                first = offset + int(in_sample)
            elif offset + int(in_sample) != first + total:
                raise ValueError
            total += int(out_sample - in_sample)
            cursor = right
            offset += count
        if first is None or cursor != end:
            raise ValueError
        return first, total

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
        if asset.metadata.audio_streams == 0:
            return None
        command = [
            self.service.media.ffprobe, "-v", "error", "-print_format", "json",
            "-show_streams", "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels,channel_layout,"
            "start_time,start_pts,time_base",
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
            if len(audio) != 1 or len(video) != 1:
                raise ValueError
            first = int(video[0]["start_pts"]) * self._rational(video[0]["time_base"])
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
        source = self.service.asset(owner, plan["binding"]["source"]["asset_id"])
        if project["schema_version"] == 1 and (audio is not None or source.metadata.audio_streams):
            raise _OutputMismatch("audio")
        if (audio is None) != (expected_audio is None) or audio is not None and any(
            audio[name] != expected_audio[name] for name in ("codec", "sample_rate_hz", "channels")
        ):
            raise _OutputMismatch("audio")
        if audio is not None and Fraction(
            abs(audio["duration_us"] - facts["duration_us"]), 1,
        ) > Fraction(1_000_000, audio["sample_rate_hz"]) + epsilon:
            raise _OutputMismatch("audio")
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

    def _stage_directory(self, task_id):
        r.identity(task_id, "task")
        directory = self.service.media.staging_root / task_id
        self.service.media._assert_confined(directory, self.service.media.staging_root)
        return directory

    @staticmethod
    def _sync_directory(directory):
        if os.name != "nt":
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    @staticmethod
    def _material_identities(material):
        return {
            name: material[field] for name, field in (
                ("directory", "stage_identity"), ("original", "original_identity"),
                ("asset.json", "manifest_identity"),
            ) if material[field] is not None
        }

    def _record_material(self, owner, task_id, **changes):
        """Persist issuance before any subsequent write to the issued object."""
        check_cancelled()
        with self.workflow._locked(owner):
            snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
            if task["state"] in r.TERMINAL or task["cancel_requested"]:
                raise _fail("job_cancelled", "publish")
            self._candidate_context(owner, snapshot, task)
            material = next(item for item in snapshot["materializations"] if item["task_id"] == task_id)
            if material["state"] not in {"reserved", "staging"}:
                raise _fail("conflict", "publish", field="materialization")
            self._set_material(snapshot, material, state="staging", **changes)
            self.workflow._settle(snapshot, task_id)
            return deepcopy(material)

    def _stage_private(self, owner, task_id, asset_id, suffix, raw):
        media = self.service.media
        if not isinstance(raw, (bytes, bytearray, memoryview)):
            raise _fail("invalid_result", "staging")
        length = memoryview(raw).nbytes
        if not 0 < length <= media.limits.max_video_audio_bytes:
            raise _fail("invalid_result", "staging")
        directory = self._stage_directory(task_id)
        target = self._candidate_dir(asset_id)
        if target.exists():
            raise _fail("conflict", "publish", field="asset_id")
        media._ensure_directory(media.staging_root)
        directory.mkdir()
        self._sync_directory(directory.parent)
        material = self._record_material(owner, task_id, stage_identity=self._identity(directory))
        self._assert_private_directory(directory, self._material_identities(material))
        original = directory / "original"
        digest = hashlib.sha256()
        with original.open("xb") as handle:
            info = os.fstat(handle.fileno())
            identity = {"device": format(info.st_dev, "x"), "inode": format(info.st_ino, "x")}
            handle.flush()
            os.fsync(handle.fileno())
            self._sync_directory(directory)
            material = self._record_material(owner, task_id, original_identity=identity)
            self._assert_private_directory(directory, self._material_identities(material))
            view = memoryview(raw).cast("B")
            for offset in range(0, length, 1024 * 1024):
                check_cancelled()
                chunk = view[offset:offset + 1024 * 1024]
                handle.write(chunk)
                digest.update(chunk)
            handle.flush()
            os.fsync(handle.fileno())
        material = self._record_material(
            owner, task_id, digest="sha256:" + digest.hexdigest(), byte_length=length,
        )
        self._assert_private_directory(directory, self._material_identities(material))
        staged = StagedMedia(
            job_id=task_id, filename="candidate" + suffix, kind="video",
            path=original, byte_length=length, content_sha256=digest.hexdigest(),
        )
        media._issued[original] = staged
        return staged

    def _prepare_private(self, owner, task_id, asset_id, staged, metadata):
        """Add a journaled manifest without copying the already-issued bytes."""
        check_cancelled()
        media = self.service.media
        directory = self._stage_directory(task_id)
        target = self._candidate_dir(asset_id)
        if target.exists():
            raise _fail("conflict", "publish", field="asset_id")
        original = directory / "original"
        manifest = directory / "asset.json"
        with self.workflow._locked(owner):
            snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
            if task["state"] in r.TERMINAL or task["cancel_requested"]:
                raise _fail("job_cancelled", "publish")
            material = next(item for item in snapshot["materializations"] if item["task_id"] == task_id)
            self._assert_private_directory(directory, self._material_identities(material))
            media._owned_stage(staged, verify_bytes=True)
        record = AssetRecord(
            asset_id=asset_id, kind="video", origin="ai_candidate",
            content_sha256=staged.content_sha256,
            byte_length=staged.byte_length, state="ready",
            metadata=metadata, storage_path=target / "original",
        )
        raw = json.dumps({**record.as_view(), "content_sha256": record.content_sha256},
                         ensure_ascii=True, sort_keys=True,
                         separators=(",", ":")).encode("ascii")
        if len(raw) > 16384:
            raise _fail("invalid_result", "publish")
        with manifest.open("xb") as handle:
            info = os.fstat(handle.fileno())
            identity = {"device": format(info.st_dev, "x"), "inode": format(info.st_ino, "x")}
            handle.flush()
            os.fsync(handle.fileno())
            self._sync_directory(directory)
            material = self._record_material(owner, task_id, manifest_identity=identity)
            identities = self._material_identities(material)
            self._assert_private_directory(directory, identities)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        self._sync_directory(directory)
        return directory, original, manifest, target, identities

    def _assert_private_directory(self, directory, identities, *, allow_missing=False):
        self.service.media._assert_confined(directory, self.service.media.staging_root)
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or self._identity(directory) != identities.get("directory"):
            raise _fail("cleanup_pending", "cleanup")
        expected = set(identities) - {"directory"}
        present = {path.name for path in directory.iterdir()}
        if not present <= expected or not allow_missing and present != expected:
            raise _fail("cleanup_pending", "cleanup")
        for name in present:
            path = directory / name
            self.service.media._assert_confined(path, directory)
            info = path.lstat()
            if (
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or self._identity(path) != identities[name]
            ):
                raise _fail("cleanup_pending", "cleanup")
        return present

    def _cleanup_private_directory(self, directory, identities):
        try:
            present = self._assert_private_directory(directory, identities, allow_missing=True)
            for name in present:
                path = directory / name
                if self._identity(directory) != identities["directory"] or self._identity(path) != identities[name]:
                    return False
                path.unlink()
            if self._identity(directory) != identities["directory"]:
                return False
            directory.rmdir()
            self._sync_directory(directory.parent)
            return True
        except (OSError, MediaIngestError):
            return False

    def _publish_private(self, directory, target, identities):
        media = self.service.media
        self._assert_private_directory(directory, identities)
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
            if task["state"] in r.TERMINAL:
                return deepcopy(task)
            material = next(item for item in snapshot["materializations"] if item["task_id"] == task_id)
            if material["state"] in {"reserved", "staging"} and self._cleanup_material(material):
                self._set_material(snapshot, material, state="released", reserved_bytes=0)
            state = "submission_unknown" if task["cancel_requested"] else "failed"
            return self.workflow._finish_task(
                snapshot, task, state, reason_code=None if task["cancel_requested"] else reason,
            )

    def _cleanup_material(self, material):
        """Release only absent or durably issued staging, never a published output."""
        try:
            directory = self._stage_directory(material["task_id"])
            target = self.service.media.assets_root / material["asset_id"]
            self.service.media._assert_confined(target, self.service.media.assets_root)
            try:
                target.lstat()
            except FileNotFoundError:
                pass
            else:
                return False
            try:
                directory.lstat()
            except FileNotFoundError:
                return True
            return self._cleanup_private_directory(directory, self._material_identities(material))
        except (OSError, MediaIngestError):
            return False

    def complete_edit(self, owner, task_id, output):
        cancelled = self.service._ai_active.get(task_id) or threading.Event()
        try:
            with work_budget(120), execution_scope(task_id, cancelled):
                return self._complete_edit(owner, task_id, output)
        except MediaIngestError as error:
            if error.code not in {"job_cancelled", "probe_timeout"}:
                raise
            return self._fail_edit(owner, task_id, reason=error.code)

    def _complete_edit(self, owner, task_id, output):
        r.identity(task_id, "task")
        staged = None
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
        try:
            staged = self._stage_private(owner, task_id, asset_id, suffix, output)
            metadata = self.service.media.probe(staged, ai_candidate=True)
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
            directory, original, manifest, target, identities = self._prepare_private(
                owner, task_id, asset_id, staged, metadata,
            )
            with self.workflow._locked(owner):
                snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
                if task["state"] in r.TERMINAL:
                    return deepcopy(task)
                if task["cancel_requested"]:
                    raise _fail("job_cancelled", "publish")
                material = next(item for item in snapshot["materializations"] if item["task_id"] == task_id)
                if material["candidate_id"] != candidate_id or material["asset_id"] != asset_id:
                    raise _fail("conflict", "publish", field="materialization")
                if self._material_identities(material) != identities:
                    raise _fail("conflict", "publish", field="materialization")

            check_cancelled()
            self._publish_private(directory, target, identities)

            with self.workflow._locked(owner):
                snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
                if task["state"] in r.TERMINAL:
                    return deepcopy(task)
                if task["cancel_requested"]:
                    raise _fail("job_cancelled", "publish")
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
                check_cancelled()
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
        except MediaIngestError as error:
            reason = error.code if error.code in {"job_cancelled", "probe_timeout"} else "invalid_result"
            result = self._fail_edit(owner, task_id, reason=reason)
            if error.code == "conflict":
                raise
            return result
        except subprocess.TimeoutExpired:
            return self._fail_edit(owner, task_id, reason="probe_timeout")
        except (OSError, ValueError, KeyError, TypeError):
            return self._fail_edit(owner, task_id)
        finally:
            # Disk cleanup needs durable identities, not the media manager's
            # in-memory pathname claim. Retire only this invocation's lease.
            if staged is not None:
                if self.service.media._issued.get(staged.path) is staged:
                    self.service.media._issued.pop(staged.path, None)
                    self.service.media._probed.pop(staged.path, None)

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

    def open_preview(self, owner, candidate_id):
        """Authorize and open the exact candidate handle used for preview."""
        r.identity(candidate_id, "cand")
        lease = None
        handle = None
        try:
            with self.workflow._locked(owner):
                snapshot, candidate = self.workflow._locate(
                    owner, "candidates", "candidate_id", candidate_id,
                )
                if candidate["disposition"] not in {"private", "mismatch"}:
                    raise _fail("conflict", "lookup", field="candidate")
                directory = self._candidate_dir(candidate["asset_id"])
                path = directory / "original"
                lease = self.service.runtime.lease(path)
                lease.__enter__()
                record = self._verify_claim(snapshot, candidate)
                flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
                fd = os.open(path, flags)
                handle = os.fdopen(fd, "rb")
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise _fail("conflict", "lookup", field="candidate")
                identity = self._identity(path)
                material = next(item for item in snapshot["materializations"]
                                if item["task_id"] == candidate["task_id"])
                if identity != material["original_identity"]:
                    raise _fail("conflict", "lookup", field="candidate")
                handle.seek(0)
                digest = hashlib.sha256()
                length = 0
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    length += len(chunk)
                if (
                    length != candidate["facts"]["byte_length"]
                    or "sha256:" + digest.hexdigest() != candidate["digest"]
                    or record.byte_length != length
                ):
                    raise _fail("conflict", "lookup", field="candidate")
                handle.seek(0)
                return {
                    "handle": handle,
                    "release": lambda: lease.__exit__(None, None, None),
                    "mime_type": candidate["facts"]["mime_type"],
                    "filename": candidate_id + "." + record.metadata.format,
                    "byte_length": length,
                }
        except BaseException:
            if handle is not None:
                handle.close()
            if lease is not None:
                lease.__exit__(None, None, None)
            raise

    @lifecycle._port
    def discard_candidate(self, owner, candidate_id, expected_candidate_revision):
        r.identity(candidate_id, "cand")
        r.number(expected_candidate_revision)
        with self.workflow._locked(owner):
            snapshot, candidate = self.workflow._locate(owner, "candidates", "candidate_id", candidate_id)
            if candidate["revision"] != expected_candidate_revision:
                raise _fail("conflict", "publish", field="candidate_revision")
            if candidate["disposition"] == "discarded":
                return deepcopy(candidate)
            if candidate["disposition"] not in {"private", "mismatch"} or any(
                item["candidate_id"] == candidate_id and item["state"] == "prepared"
                for item in snapshot["acceptances"]
            ):
                raise _fail("conflict", "publish", field="candidate")
            candidate.update(disposition="discarded", revision=candidate["revision"] + 1,
                             updated_at=lifecycle._now())
            self.workflow._commit(snapshot)
            return deepcopy(candidate)

    @work_budget(120)
    def _candidate_asset(self, snapshot, candidate):
        directory = self._candidate_dir(candidate["asset_id"])
        with self.service.runtime.lease(directory / "original"):
            record = self._verify_claim(snapshot, candidate)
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
                elif clip["audio"] is not None:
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
    @work_budget(120)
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
                if expected_candidate_revision not in {
                    existing["candidate_revision"], existing["candidate_revision"] + 1,
                } or candidate["revision"] != existing["candidate_revision"] + 1:
                    raise _fail("conflict", "preflight", field="candidate_revision")
                if expected_project_revision != existing["source_project_revision"]:
                    raise _fail("conflict", "preflight", field="project_revision")
                original = self._snapshot_value(snapshot, existing["destination_snapshot_digest"])
                try:
                    destination = self.service.projects._read(
                        self.service.projects._path(existing["destination_project_id"]),
                    )
                except MediaIngestError:
                    raise _fail("conflict", "lookup", field="destination_project_id") from None
                if (
                    destination["project_id"] != original["project_id"]
                    or destination["created_at"] != original["created_at"]
                    or destination["schema_version"] != original["schema_version"]
                    or destination["revision"] < original["revision"]
                    or destination["revision"] == original["revision"] and not r._equal(
                        destination, original,
                    )
                ):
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
            resources.enter_context(self.service.runtime.lease(
                self._candidate_dir(candidate["asset_id"]) / "original",
            ))
            candidate_asset, candidate_staged, candidate_facts = self._candidate_asset(snapshot, candidate)
            try:
                self._qualify_facts(owner, plan, project, candidate_facts, self._policy(snapshot, plan))
            except _OutputMismatch:
                raise _fail("conflict", "preflight", field="candidate") from None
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
                check_cancelled()
                self.service.projects._write_populated_fork(owner, destination, assets)
            except Exception:
                path = self.service.projects._path(acceptance["destination_project_id"])
                state = "conflict" if path.exists() else "interrupted"
                exact = False
                if path.exists():
                    try:
                        exact = r._equal(self.service.projects._read(path), destination)
                    except MediaIngestError:
                        pass
                if exact:
                    # Publication may have succeeded before fsync failed.
                    # Keep the prepared receipt for startup reconciliation.
                    raise _fail("conflict", "publish") from None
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
                    self._candidate_asset(snapshot, candidate)
                    candidate_valid = True
                except MediaIngestError as error:
                    if error.code in {"probe_timeout", "job_cancelled", "dependency_missing", "cleanup_pending"}:
                        continue
                    candidate_valid = False
                except subprocess.TimeoutExpired:
                    continue
                except (OSError, ValueError, KeyError, TypeError):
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
