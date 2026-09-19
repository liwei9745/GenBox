"""Pure interval evidence, not saved clips or online video-edit acceptance."""

from dataclasses import FrozenInstanceError

import pytest

from video_workbench.timeline.intervals import MAX_SELECTED_DURATION_US, VideoInterval


@pytest.mark.parametrize("bounds", [
    (1, 0, 1), (120_000_000, 0, 120_000_000),
    (180_000_000, 150_000_000, 180_000_000),
    (300_000_000, 100_000_000, 220_000_000),
])
def test_valid_intervals_and_long_source_late_selection(bounds):
    interval = VideoInterval(*bounds)
    assert interval.duration_us == bounds[2] - bounds[1]
    assert interval.source_duration_us == bounds[0]
    assert MAX_SELECTED_DURATION_US == 120_000_000


@pytest.mark.parametrize("bounds", [
    (0, 0, 1), (-1, 0, 1), (10, -1, 1), (10, 0, 11),
    (10, 5, 5), (10, 6, 5), (120_000_001, 0, 120_000_001),
    (300_000_000, 100_000_000, 220_000_001),
])
def test_invalid_bounds_do_not_clamp(bounds):
    with pytest.raises(ValueError):
        VideoInterval(*bounds)


@pytest.mark.parametrize("value", [
    True, False, 1.0, "1", None, float("nan"), float("inf"),
])
@pytest.mark.parametrize("field", range(3))
def test_interval_types_are_not_coerced(value, field):
    bounds = [10, 1, 9]
    bounds[field] = value
    with pytest.raises(ValueError):
        VideoInterval(*bounds)


def test_immutable_trim_and_exact_split_conservation():
    original = VideoInterval(180_000_000, 150_000_000, 180_000_000)
    trimmed = original.trim(150_123_456, 179_999_999)
    assert original.source_in_us == 150_000_000
    assert original.source_out_us == 180_000_000
    with pytest.raises(FrozenInstanceError):
        original.source_in_us = 0
    remainder = trimmed
    pieces = []
    for index in range(1, 101):
        left, remainder = remainder.split(trimmed.source_in_us + index * 123_457)
        pieces.append(left)
    pieces.append(remainder)
    assert sum(piece.duration_us for piece in pieces) == trimmed.duration_us
    assert all(a.source_out_us == b.source_in_us for a, b in zip(pieces, pieces[1:]))
    assert all(piece.source_duration_us == original.source_duration_us for piece in pieces)
    assert pieces[0].source_in_us == trimmed.source_in_us
    assert pieces[-1].source_out_us == trimmed.source_out_us


@pytest.mark.parametrize("bounds", [(0, 8), (2, 10), (7, 7), (8, 7)])
def test_trim_rejects_expansion_or_empty_ranges(bounds):
    original = VideoInterval(10, 1, 9)
    with pytest.raises(ValueError):
        original.trim(*bounds)
    assert original == VideoInterval(10, 1, 9)


@pytest.mark.parametrize("value", [
    0, 1, 9, 10, True, False, 4.0, "4", None, float("nan"), float("inf"),
])
def test_split_rejects_endpoints_and_invalid_types(value):
    original = VideoInterval(10, 1, 9)
    with pytest.raises(ValueError):
        original.split(value)
    assert original.duration_us == 8


@pytest.mark.parametrize("bounds", [(True, 9), (1, 9.0), ("1", 9), (1, None)])
def test_trim_rejects_non_integer_types(bounds):
    with pytest.raises(ValueError):
        VideoInterval(10, 1, 9).trim(*bounds)


def test_unknown_constructor_fields_rejected():
    with pytest.raises(TypeError):
        VideoInterval(10, 1, 9, duration_us=8)
