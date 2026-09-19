"""Non-destructive, integer-microsecond source intervals for AI preparation."""

from dataclasses import dataclass


MAX_SELECTED_DURATION_US = 120_000_000


def _integer(value):
    if type(value) is not int:
        raise ValueError("interval values must be integer microseconds")


@dataclass(frozen=True)
class VideoInterval:
    source_duration_us: int
    source_in_us: int
    source_out_us: int

    def __post_init__(self):
        for value in (self.source_duration_us, self.source_in_us, self.source_out_us):
            _integer(value)
        if not 0 <= self.source_in_us < self.source_out_us <= self.source_duration_us:
            raise ValueError("interval is outside source bounds")
        if self.duration_us > MAX_SELECTED_DURATION_US:
            raise ValueError("selected interval exceeds project duration limit")

    @property
    def duration_us(self):
        return self.source_out_us - self.source_in_us

    def trim(self, source_in_us, source_out_us):
        """Return a subinterval; expanding a selection requires a new interval."""
        _integer(source_in_us)
        _integer(source_out_us)
        if source_in_us < self.source_in_us or source_out_us > self.source_out_us:
            raise ValueError("trim must remain inside the selected interval")
        return VideoInterval(self.source_duration_us, source_in_us, source_out_us)

    def split(self, source_at_us):
        """Split at a source timestamp, retaining both half-open boundaries."""
        _integer(source_at_us)
        if not self.source_in_us < source_at_us < self.source_out_us:
            raise ValueError("split must be inside the selected interval")
        return (
            VideoInterval(self.source_duration_us, self.source_in_us, source_at_us),
            VideoInterval(self.source_duration_us, source_at_us, self.source_out_us),
        )
