"""Owner-bound atomic AI snapshots under the existing media-root writer lease."""

import os
from pathlib import Path
import stat
import tempfile

from . import records
from ..media import MediaIngestError
from ..media.ingest import _fail


class AIStore:
    def __init__(self, asset_service):
        self.service = asset_service
        self.root = asset_service.media.root / "ai"

    def _path(self, project_id):
        records.identity(project_id, "prj")
        path = self.root / project_id / "state.json"
        self.service.media._assert_confined(path, self.root)
        return path

    def read(self, owner, project_id):
        self.service._owner(owner)
        with self.service.runtime.lock:
            self.service._ready(owner)
            self.service.projects.read(owner, project_id)
            return self._read(self._path(project_id), missing=True)

    def commit(self, owner, project_id, expected_revision, snapshot, *, settlement_id=None):
        self.service._owner(owner)
        records.number(expected_revision, 0)
        draft = records.validate_snapshot(snapshot, project_id)
        if draft["store_revision"] != expected_revision:
            raise _fail("conflict", "publish")
        with self.service._exclusive(), self.service.runtime.lock:
            self.service._ready(owner)
            self.service.projects.read(owner, project_id)
            return self._commit_locked(project_id, expected_revision, draft,
                                       settlement_id=settlement_id)

    def _commit_locked(self, project_id, expected_revision, draft, *, settlement_id=None):
        path = self._path(project_id)
        previous = self._read(path, missing=True)
        if previous["store_revision"] != expected_revision:
            raise _fail("conflict", "publish")
        records.validate_change(previous, draft)
        result = records.validate_snapshot(
            {**draft, "store_revision": expected_revision + 1}, project_id,
        )
        self._reservations(previous, result, settlement_id)
        raw = records.canonical(result)
        self._account(project_id, result, len(raw))
        self._write(path, raw)
        return result

    @staticmethod
    def _reservations(previous, current, settlement_id):
        old = {item["operation_id"]: item for item in previous["metadata_reservations"]}
        new = {item["operation_id"]: item for item in current["metadata_reservations"]}
        if settlement_id is not None and settlement_id not in old:
            records.invalid()
        for key, reservation in old.items():
            after = new.get(key, {"reserved_bytes": 0, "reserved_records": 0})
            if any(after[field] < reservation[field] for field in ("reserved_bytes", "reserved_records")):
                if key != settlement_id:
                    records.invalid()
        for key in new.keys() - old.keys():
            expected = (records.TASK_RESERVATION, 16) if key.startswith("task_") else (
                records.ACCEPT_RESERVATION, 4)
            if (new[key]["reserved_bytes"], new[key]["reserved_records"]) != expected:
                records.invalid()
        if settlement_id is not None:
            for collection in ("values", "instructions", "analyses", "edit_plans", "consents", "submits"):
                if not records._equal(previous[collection], current[collection]):
                    records.invalid()
            growth = max(0, len(records.canonical(current)) - len(records.canonical(previous)))
            slots = max(0, sum(len(current[name]) - len(previous[name]) for name in records.COLLECTIONS))
            remaining = new.get(settlement_id, {"reserved_bytes": 0, "reserved_records": 0})
            spent = old[settlement_id]
            if growth > spent["reserved_bytes"] - remaining["reserved_bytes"] or (
                slots > spent["reserved_records"] - remaining["reserved_records"]
            ):
                records.invalid()
            if settlement_id in new and (
                spent["reserved_bytes"] - remaining["reserved_bytes"] != growth
                or spent["reserved_records"] - remaining["reserved_records"] != slots
            ):
                # Active work may spend only actual growth; unused capacity
                # is released only alongside durable terminal settlement.
                records.invalid()

    def _read(self, path, *, missing=False):
        media = self.service.media
        media._assert_confined(path, self.root)
        try:
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags | getattr(os, "O_NONBLOCK", 0))
            with os.fdopen(fd, "rb") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > records.MAX_SNAPSHOT_BYTES:
                    raise ValueError
                raw = handle.read(records.MAX_SNAPSHOT_BYTES + 1)
            data = records.decode(raw)
            if data["store_revision"] < 1:
                raise ValueError
            return records.validate_snapshot(data, path.parent.name)
        except FileNotFoundError:
            if missing:
                return records.empty_snapshot(path.parent.name)
            raise _fail("not_found", "lookup") from None
        except (ValueError, TypeError, KeyError, OSError, RecursionError, MediaIngestError):
            raise _fail("internal", "lookup") from None

    def _account(self, project_id, draft, raw_size):
        media = self.service.media
        media._assert_confined(self.root, media.root)
        total = raw_size + sum(item["reserved_bytes"] for item in draft["metadata_reservations"])
        projects = 1
        if self.root.exists():
            try:
                for directory in self.root.iterdir():
                    media._assert_confined(directory, self.root)
                    if not directory.is_dir():
                        raise ValueError
                    records.identity(directory.name, "prj")
                    if directory.name == project_id:
                        continue
                    path = directory / "state.json"
                    media._assert_confined(path, directory)
                    if not path.exists():
                        # An uncommitted directory is not a corrupt committed store.
                        continue
                    data = self._read(path)
                    projects += 1
                    total += len(records.canonical(data)) + sum(
                        item["reserved_bytes"] for item in data["metadata_reservations"])
            except (OSError, ValueError, MediaIngestError):
                raise _fail("internal", "admission") from None
        if projects > records.MAX_PROJECTS or total > records.MAX_ROOT_BYTES:
            raise _fail("disk_space", "admission")

    def _write(self, path, raw):
        media = self.service.media
        root = path.parent
        media._ensure_directory(root)
        media._assert_confined(path, root)
        temporary = None
        issued = None
        published = False
        try:
            fd, name = tempfile.mkstemp(prefix=".ai-", suffix=".tmp", dir=root)
            temporary = Path(name)
            with os.fdopen(fd, "wb") as handle:
                info = os.fstat(handle.fileno())
                issued = (info.st_dev, info.st_ino)
                media._assert_confined(temporary, root)
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            self._assert_issued(temporary, issued)
            media._assert_confined(path, root)
            os.replace(temporary, path)
            published = True
            temporary = None
            self._sync_directory(root)
        except OSError:
            raise _fail("conflict" if published else "disk_space", "publish",
                        retryable=not published) from None
        finally:
            if temporary is not None and issued is not None:
                try:
                    self._assert_issued(temporary, issued)
                    temporary.unlink()
                except FileNotFoundError:
                    pass
                except (OSError, MediaIngestError):
                    raise _fail("cleanup_pending", "cleanup", retryable=True) from None

    def _assert_issued(self, path, issued):
        self.service.media._assert_confined(path, self.root)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or (
            info.st_dev, info.st_ino
        ) != issued:
            raise _fail("cleanup_pending", "cleanup", retryable=True)

    @staticmethod
    def _sync_directory(root):
        if os.name != "nt":
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
