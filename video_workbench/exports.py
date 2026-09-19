"""Owner-bound immutable local exports with explicit, no-clobber publication."""

from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import os
import stat
import threading
import time
import uuid

from . import export_records as records
from .media import MediaIngestError
from .media.diagnostics import MediaDiagnostics
from .media.ingest import _fail, _safe_id
from .media.worker import check_cancelled, execution_scope
from .projects import schema
from .render.compiler import compile_snapshot
from .render.executor import OriginalRenderer


def _now():
    return datetime.now(timezone.utc)


class ExportService:
    def __init__(self, service):
        self.service = service
        self.media = service.media
        self.journal = records.Journal(self.media)
        self.plans_root, self.jobs_root = self.journal.plans, self.journal.jobs
        self.renderer = OriginalRenderer(self.media, service.runtime)
        self._lock = service.runtime.lock
        self._active = {}
        self._pending = {}

    def _read(self, path, owner="genbox-admin"):
        return self.journal.read(path, owner)

    def _write(self, path, data):
        self.journal.write(path, data)

    def _resolve(self, owner, document):
        assets = {}
        for ref in document["asset_refs"]:
            asset = self.service.asset(owner, ref["asset_id"])
            if asset.kind != ref["kind"] or "sha256:" + asset.content_sha256 != ref["digest"]:
                raise _fail("conflict", "preflight")
            assets[asset.asset_id] = asset
        return assets, compile_snapshot(document, assets)

    def _verify_snapshot(self, data):
        try:
            assets, spec = self._resolve(data["owner"], data["snapshot"]["document"])
        except MediaIngestError as error:
            if error.code in {"not_found", "invalid_result"}:
                raise _fail("conflict", "preflight") from None
            raise
        if records.snapshot(data["snapshot"]["document"], assets) != data["snapshot"]:
            raise _fail("conflict", "preflight")
        return assets, spec

    def _tools(self):
        for tool in (self.media.ffmpeg, self.media.ffprobe):
            if MediaDiagnostics._check(tool) != "available":
                raise _fail("dependency_missing", "preflight")

    def plan(self, owner, project_id, expected_revision):
        self.service._owner(owner)
        schema.project_id(project_id)
        schema.positive_revision(expected_revision, "expected_revision")
        with self.service._exclusive():
            self.service._ready(owner)
            document = self.service.projects.read(owner, project_id)
            if document["revision"] != expected_revision:
                raise _fail("conflict", "preflight")
            assets, spec = self._resolve(owner, document)
            self._tools()
            snapshot = records.snapshot(document, assets)
            now = _now()
            data = {
                "contract_version": 1, "owner": owner,
                "plan_id": "pln_" + uuid.uuid4().hex,
                "project_id": project_id, "project_revision": expected_revision,
                "snapshot_sha256": records.digest(snapshot), "snapshot": snapshot,
                "output_profile": document["output_profile"], "duration_us": spec.duration_us,
                "has_audio": spec.has_audio, "warnings": list(spec.warnings),
                "created_at": records.stamp(now), "expires_at": records.stamp(now + timedelta(minutes=15)),
            }
            self._write(self.journal.path(data["plan_id"], plan=True), data)
            return {key: deepcopy(data[key]) for key in records.PLAN_VIEW}

    def submit(self, owner, plan_id, idempotency_key):
        self.service._owner(owner)
        plan_path = self.journal.path(plan_id, plan=True)
        if type(idempotency_key) is not str or not records.IDEMPOTENCY.fullmatch(idempotency_key):
            raise _fail("invalid_request", "admission", field="idempotency_key")
        with self.service._exclusive():
            self.service._ready(owner)
            self.media._assert_confined(self.jobs_root, self.media.root)
            for path in self.jobs_root.glob("*.json"):
                previous = self._read(path, owner)
                if previous["idempotency_key"] == idempotency_key:
                    if previous["plan_id"] != plan_id:
                        raise _fail("conflict", "admission")
                    return self.get(owner, previous["view"]["job_id"])
            plan = self._read(plan_path, owner)
            if _now() >= schema.timestamp(plan["expires_at"]):
                raise _fail("conflict", "preflight")
            current = self.service.projects.read(owner, plan["project_id"])
            if current != plan["snapshot"]["document"]:
                raise _fail("conflict", "preflight")
            self._tools()
            resources = ExitStack()
            directory = data = path = None
            created = False
            try:
                resources.enter_context(self.service.proxies.reservation())
                assets, _ = self._verify_snapshot(plan)
                for asset in assets.values():
                    resources.enter_context(self.service.runtime.lease(asset.storage_path))
                directory = self.media.staging_root / ("stage_" + uuid.uuid4().hex)
                self.media._ensure_directory(self.media.staging_root)
                self.media._assert_confined(directory, self.media.staging_root)
                directory.mkdir()
                created = True
                info = directory.stat()
                resources.enter_context(self.service.runtime.lease(directory))
                identity = "exp_" + uuid.uuid4().hex
                now = records.stamp()
                data = {
                    "contract_version": 1, "owner": owner, "plan_id": plan_id,
                    "idempotency_key": idempotency_key, "snapshot": plan["snapshot"],
                    "snapshot_sha256": plan["snapshot_sha256"],
                    "view": {
                        "job_id": identity, "operation": "export", "state": "queued",
                        "stage": "admission", "progress": None, "asset_ids": [],
                        "project_id": plan["project_id"], "request_id": idempotency_key,
                        "created_at": now, "updated_at": now,
                    },
                    "error": None, "outcome": None, "output": None, "publication": None,
                    "staging": {
                        "directory": directory.name, "device": info.st_dev, "inode": info.st_ino,
                        "files": list(records.STAGING_FILES),
                    },
                }
                path = self.journal.path(identity)
                self._write(path, data)
                event = threading.Event()
                thread = threading.Thread(
                    target=self._run, args=(path, data, assets, event, resources), daemon=True,
                    name="workbench-export",
                )
                with self._lock:
                    self._active[identity] = (data, event, thread)
                    try:
                        thread.start()
                    except BaseException:
                        self._active.pop(identity)
                        raise
                return self._response(data)
            except BaseException:
                if data is not None:
                    data["outcome"] = "interrupted"
                    data["error"] = records.safe_error(_fail("internal", "recovery"))
                    try:
                        self._settle(path, data)
                    except Exception:
                        data["view"].update(state="finalizing", stage="cleanup")
                    if data["view"]["state"] not in records.TERMINAL:
                        with self._lock:
                            self._pending[data["view"]["job_id"]] = (data, resources)
                    else:
                        resources.close()
                else:
                    # Before journaling, only the exclusively created empty
                    # directory is ours; never recursively erase unknown data.
                    if created and directory.exists():
                        directory.rmdir()
                    resources.close()
                raise

    def _transition(self, path, data, state, stage):
        with self._lock:
            data["view"].update(state=state, stage=stage, updated_at=records.stamp())
            self._write(path, data)

    def _run(self, path, data, assets, event, resources):
        identity = data["view"]["job_id"]
        try:
            with execution_scope(identity, event):
                check_cancelled()
                self._transition(path, data, "running", "render")
                rendered = self.renderer.render(
                    data["snapshot"]["document"], assets,
                    directory=self.media.staging_root / data["staging"]["directory"], reserved=True,
                )
                check_cancelled()
                self._verify_snapshot(data)
                resources.enter_context(self.service.runtime.lease(
                    self.media.assets_root / ("ast_" + identity[4:]) / "original",
                ))
                self._publish_derived(path, data, rendered, event)
        except Exception as error:
            with self._lock:
                if data["outcome"] != "succeeded":
                    cancelled = isinstance(error, MediaIngestError) and error.code == "job_cancelled"
                    data["outcome"] = "cancelled" if cancelled else "failed"
                    data["error"] = None if cancelled else records.safe_error(
                        error if isinstance(error, MediaIngestError) else _fail("internal", "worker"),
                    )
                    if data["output"] is not None:
                        target = self.media.assets_root / data["output"]["asset_id"]
                        if not target.exists():
                            data["output"] = None
                            data["view"]["asset_ids"] = []
        finally:
            with self._lock:
                data["view"].update(state="finalizing", stage="cleanup", updated_at=records.stamp())
            try:
                self._settle(path, data)
            except Exception:
                with self._lock:
                    data["error"] = records.safe_error(_fail("cleanup_pending", "cleanup", retryable=True))
            with self._lock:
                if data["view"]["state"] not in records.TERMINAL:
                    self._pending[identity] = (data, resources)
                else:
                    resources.close()
                self._active.pop(identity, None)

    def _publish_derived(self, path, data, rendered, event):
        directory = self.media.staging_root / data["staging"]["directory"]
        if rendered.path != directory / "output.mp4":
            raise _fail("invalid_result", "publish")
        self.media._assert_confined(rendered.path, directory)
        if self.media._hash_file(rendered.path) != (rendered.byte_length, rendered.content_sha256):
            raise _fail("invalid_result", "publish")
        asset_id = "ast_" + data["view"]["job_id"][4:]
        with self._lock:
            if event.is_set():
                raise _fail("job_cancelled", "cancel")
            data["output"] = {
                "asset_id": asset_id, "byte_length": rendered.byte_length,
                "content_sha256": rendered.content_sha256, "metadata": rendered.metadata.as_dict(),
            }
            data["view"]["asset_ids"] = [asset_id]
            self._transition(path, data, "finalizing", "publish")
        pending = directory / "result"
        self.media._assert_confined(pending, directory)
        pending.mkdir()
        os.rename(rendered.path, pending / "original")
        manifest = {
            **data["output"], "kind": "video", "origin": "derived",
            "state": "ready", "preview_revision": 1,
        }
        with (pending / "asset.json").open("xb") as handle:
            handle.write(records.canonical(manifest))
            handle.flush()
            os.fsync(handle.fileno())
        with (pending / "original").open("r+b") as handle:
            os.fsync(handle.fileno())
        records.sync_directory(pending)
        target = self.media.assets_root / asset_id
        self.media._ensure_directory(self.media.assets_root)
        self.media._assert_confined(target, self.media.assets_root)
        # Only this short final decision is serialized with cancellation.
        with self._lock:
            if event.is_set():
                raise _fail("job_cancelled", "cancel")
            if target.exists():
                raise _fail("conflict", "publish")
            os.rename(pending, target)
            data["outcome"] = "succeeded"
            data["error"] = None
            self._write(path, data)
        records.sync_directory(self.media.assets_root)

    def _cleanup_render(self, data):
        staging = data["staging"]
        directory = self.media.staging_root / staging["directory"]
        self.media._assert_confined(directory, self.media.staging_root)
        if not directory.exists():
            return
        info = directory.lstat()
        if (info.st_dev, info.st_ino) != (staging["device"], staging["inode"]):
            raise _fail("cleanup_pending", "cleanup", retryable=True)
        allowed = set(staging["files"]) | {"result"}
        entries = list(directory.iterdir())
        if any(item.name not in allowed for item in entries):
            raise _fail("cleanup_pending", "cleanup", retryable=True)
        files = []
        result = directory / "result"
        for item in entries:
            self.media._assert_confined(item, directory)
            if item.name == "result":
                if not item.is_dir():
                    raise _fail("cleanup_pending", "cleanup", retryable=True)
                children = list(item.iterdir())
                if any(child.name not in {"original", "asset.json"} for child in children):
                    raise _fail("cleanup_pending", "cleanup", retryable=True)
                files.extend(children)
            else:
                files.append(item)
        for item in files:
            self.media._assert_confined(item, directory)
            info = item.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise _fail("cleanup_pending", "cleanup", retryable=True)
        for item in files:
            item.unlink()
        if result.exists():
            result.rmdir()
        directory.rmdir()

    def _settle(self, path, data):
        try:
            # Native-handle release can briefly lag process termination on
            # Windows. Retry only OS cleanup faults, within a fixed 300 ms.
            deadline = time.monotonic() + .3
            while True:
                try:
                    self._cleanup_render(data)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(.025)
            if data["outcome"] == "succeeded":
                self._output(data)
                data["error"] = None
            elif data["outcome"] == "cancelled":
                data["error"] = None
            elif data["error"] is None or data["error"]["code"] == "cleanup_pending":
                data["error"] = records.safe_error(_fail("internal", "recovery"))
            self._transition(path, data, data["outcome"], "cleanup")
        except (OSError, MediaIngestError):
            data["error"] = records.safe_error(_fail("cleanup_pending", "cleanup", retryable=True))
            self._transition(path, data, "finalizing", "cleanup")

    def _response(self, data):
        with self._lock:
            result = {"job": deepcopy(data["view"]), "error": deepcopy(data["error"])}
            if result["job"]["state"] in records.TERMINAL and result["job"]["job_id"] in self._active:
                result["job"].update(state="finalizing", stage="cleanup")
            return result

    def get(self, owner, job_id):
        self.service._owner(owner)
        path = self.journal.path(job_id)
        self.service._ready(owner)
        with self._lock:
            if job_id in self._active:
                return self._response(self._active[job_id][0])
            pending = self._pending.get(job_id)
            if pending is not None:
                # Pollers and close must share one cleanup owner through
                # terminal publication and release of the render reservation.
                data, resources = pending
                try:
                    self._settle(path, data)
                except Exception:
                    pass
                if data["view"]["state"] in records.TERMINAL:
                    try:
                        resources.close()
                    finally:
                        self._pending.pop(job_id, None)
                return self._response(data)
        data = self._read(path, owner)
        if data["view"]["state"] not in records.TERMINAL:
            self._recover_one(path, data)
        if data["view"]["state"] == "succeeded":
            self._output(data)
        return self._response(data)

    def cancel(self, owner, job_id):
        self.service._owner(owner)
        path = self.journal.path(job_id)
        self.service._ready(owner)
        with self._lock:
            active = self._active.get(job_id)
            if active:
                data, event, _ = active
                if data["outcome"] is None:
                    event.set()
                    self._transition(path, data, "cancel_requested", "cancel")
                return self._response(data)
        return self.get(owner, job_id)

    def _output(self, data):
        output = data["output"]
        if output is None:
            raise _fail("conflict", "publish")
        actual = self.media._read_record(self.media.assets_root / output["asset_id"])
        if actual is None or actual.origin != "derived" or (
            actual.byte_length != output["byte_length"]
            or actual.content_sha256 != output["content_sha256"]
            or actual.metadata.as_dict() != output["metadata"]
        ):
            raise _fail("conflict", "publish")
        return actual

    def claim(self, owner, asset_id):
        _safe_id(asset_id, field="asset_id")
        if not asset_id.startswith("ast_") or len(asset_id) != 36:
            return None
        path = self.journal.path("exp_" + asset_id[4:])
        if not path.exists():
            return None
        data = self._read(path, owner)
        identity = data["view"]["job_id"]
        with self._lock:
            if identity in self._active or identity in self._pending:
                return None
        if data["view"]["state"] != "succeeded":
            return None
        return self._output(data)

    def list_claims(self, owner):
        result = []
        self.media._assert_confined(self.jobs_root, self.media.root)
        for path in self.jobs_root.glob("*.json"):
            data = self._read(path, owner)
            if data["view"]["state"] == "succeeded":
                asset_id = data["output"]["asset_id"]
                try:
                    if self.claim(owner, asset_id):
                        result.append(asset_id)
                except MediaIngestError as error:
                    if error.code not in {"not_found", "conflict"}:
                        raise
        return result

    def _recover_one(self, path, data):
        if data["view"]["state"] in records.TERMINAL:
            return
        if data["output"] is not None:
            target = self.media.assets_root / data["output"]["asset_id"]
            if target.exists():
                self._output(data)
                data["outcome"] = "succeeded"
                data["error"] = None
        if data["outcome"] is None:
            data["outcome"] = "interrupted"
            data["error"] = records.safe_error(_fail("internal", "recovery"))
        self._settle(path, data)
        if data["view"]["state"] not in records.TERMINAL:
            # Startup cannot open admission while cleanup is unresolved.
            raise _fail("cleanup_pending", "cleanup", retryable=True)

    def recover(self):
        self.media._assert_confined(self.jobs_root, self.media.root)
        for path in self.jobs_root.glob("*.json"):
            data = self._read(path)
            self._recover_one(path, data)

    def close(self):
        with self._lock:
            active = list(self._active.values())
            for _, event, _ in active:
                event.set()
        deadline = time.monotonic() + 5
        for _, _, thread in active:
            thread.join(timeout=max(0, deadline - time.monotonic()))
        with self._lock:
            if self._active:
                raise _fail("cleanup_pending", "cleanup", retryable=True)
            for identity, (data, resources) in list(self._pending.items()):
                self._settle(self.journal.path(identity), data)
                if data["view"]["state"] in records.TERMINAL:
                    resources.close()
                    del self._pending[identity]
            if self._pending:
                raise _fail("cleanup_pending", "cleanup", retryable=True)

    def publish(self, owner, job_id):
        self.service._owner(owner)
        path = self.journal.path(job_id)
        with self.service._exclusive():
            response = self.get(owner, job_id)
            if response["job"]["state"] != "succeeded":
                raise _fail("conflict", "publish")
            data = self._read(path, owner)
            asset = self._output(data)
            library_id = "genbox_" + job_id[4:]
            target = self.service.videos / (library_id + ".mp4")
            self.media._assert_confined(target, self.service.videos)
            receipt = data["publication"]
            with self.service.runtime.lease(asset.storage_path):
                if receipt is not None:
                    if not target.is_file() or self.media._hash_file(target) != (
                        receipt["byte_length"], receipt["digest"],
                    ):
                        raise _fail("conflict", "publish")
                else:
                    if target.exists():
                        raise _fail("conflict", "publish")
                    receipt = {
                        "state": "pending", "asset_id": asset.asset_id,
                        "library_item_id": library_id, "digest": asset.content_sha256,
                        "byte_length": asset.byte_length,
                    }
                    data["publication"] = receipt
                    self._write(path, data)
                    progress = {"linked": False}
                    try:
                        self._copy_library(asset, target, job_id, progress)
                    except MediaIngestError as error:
                        self.media._assert_confined(target, self.service.videos)
                        temporary = target.parent / (".export-" + job_id[4:] + ".tmp")
                        self.media._assert_confined(temporary, self.service.videos)
                        if (
                            error.retryable and error.code == "disk_space"
                            and not progress["linked"] and not target.exists() and not temporary.exists()
                        ):
                            # Only this live, observed pre-publication failure
                            # can undo its intent. Restart ambiguity cannot.
                            data["publication"] = None
                            self._write(path, data)
                        raise
                if receipt["state"] != "complete":
                    receipt["state"] = "complete"
                    self._write(path, data)
            return {"job_id": job_id, "asset_id": asset.asset_id, "library_item_id": library_id}

    def _copy_library(self, asset, target, job_id, progress):
        temporary = target.parent / (".export-" + job_id[4:] + ".tmp")
        self.media._assert_confined(temporary, target.parent)
        issued = None
        try:
            with temporary.open("xb") as output:
                issued = os.fstat(output.fileno())
                self.media._assert_confined(asset.storage_path, self.media.assets_root)
                with asset.storage_path.open("rb") as source:
                    remaining = asset.byte_length
                    while remaining:
                        chunk = source.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise _fail("conflict", "publish")
                        output.write(chunk)
                        remaining -= len(chunk)
                    if source.read(1):
                        raise _fail("conflict", "publish")
                output.flush()
                os.fsync(output.fileno())
            self.media._assert_confined(temporary, target.parent)
            info = temporary.lstat()
            if (info.st_dev, info.st_ino, info.st_nlink) != (issued.st_dev, issued.st_ino, 1):
                raise _fail("conflict", "publish")
            if self.media._hash_file(temporary) != (asset.byte_length, asset.content_sha256):
                raise _fail("conflict", "publish")
            self.media._assert_confined(target, target.parent)
            # Atomic no-clobber on the same filesystem; unsupported filesystems fail closed.
            os.link(temporary, target)
            progress["linked"] = True
            temporary.unlink()
            records.sync_directory(target.parent)
        except FileExistsError:
            raise _fail("conflict", "publish") from None
        except OSError:
            raise _fail("disk_space", "publish", retryable=True) from None
        finally:
            if issued is not None and temporary.exists():
                self.media._assert_confined(temporary, target.parent)
                info = temporary.lstat()
                if (info.st_dev, info.st_ino) != (issued.st_dev, issued.st_ino):
                    raise _fail("cleanup_pending", "cleanup", retryable=True)
                temporary.unlink()
