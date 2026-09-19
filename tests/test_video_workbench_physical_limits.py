"""Physical staging limits using bounded-memory synthetic bytes, not media decode."""

import hashlib
import shutil

import pytest

from video_workbench.media import MediaIngestError, MediaIngestManager
from video_workbench.media import ingest


MIB = 1024 * 1024
CHUNK = bytes(range(256)) * 4096


@pytest.fixture
def manager(tmp_path):
    # Keep space for the frozen reservation and operating-system headroom.
    if shutil.disk_usage(tmp_path).free < 4 * 1024 * MIB:
        pytest.skip("Physical boundary checks require 4 GiB of free temporary space")
    instance = MediaIngestManager(tmp_path / "physical-limits")
    try:
        yield instance
    finally:
        for staged in tuple(instance._issued.values()):
            instance.cleanup_staged(staged)
        assert not any(token is instance._reservation_token for token, _ in ingest._RESERVATIONS)


def chunks(length):
    whole, remainder = divmod(length, len(CHUNK))
    for _ in range(whole):
        yield CHUNK
    if remainder:
        yield CHUNK[:remainder]


def digest(length):
    result = hashlib.sha256()
    for block in chunks(length):
        result.update(block)
    return result.hexdigest()


@pytest.mark.parametrize("filename,limit", [
    ("synthetic.png", 64 * MIB),
    ("synthetic.mp4", 512 * MIB),
    ("synthetic.wav", 512 * MIB),
])
@pytest.mark.parametrize("extra", [0, 1])
def test_physical_per_file_boundary(manager, filename, limit, extra):
    if extra:
        with pytest.raises(MediaIngestError) as error:
            manager.stage_stream("physical_over", filename, chunks(limit + extra))
        assert error.value.code == "asset_too_large"
        assert not manager._issued
        assert not list(manager.staging_root.rglob(".upload-*"))
    else:
        staged = manager.stage_stream("physical_exact", filename, chunks(limit))
        assert staged.byte_length == staged.path.stat().st_size == limit
        assert staged.content_sha256 == digest(limit)
    # These arbitrary bytes pass byte admission only, never publication/decode.
    assert not manager.assets_root.exists()


@pytest.mark.parametrize("extra", [0, 1])
def test_physical_batch_boundary_and_rollback(manager, extra):
    files = [
        ("one.mp4", chunks(512 * MIB)),
        ("two.wav", chunks(512 * MIB)),
    ]
    if extra:
        files.append(("extra.png", chunks(extra)))
        with pytest.raises(MediaIngestError) as error:
            manager.stage_batch("physical_batch_over", files)
        assert error.value.code == "asset_too_large"
        assert not manager._issued
        assert not list(manager.staging_root.rglob(".upload-*"))
    else:
        staged = manager.stage_batch("physical_batch_exact", files)
        assert sum(item.path.stat().st_size for item in staged) == 1024 * MIB
        assert len(staged) == 2
    assert not manager.assets_root.exists()
