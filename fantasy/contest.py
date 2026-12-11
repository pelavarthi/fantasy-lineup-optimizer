"""Contest rules: which slots a lineup has and what each slot accepts."""

from dataclasses import dataclass
from enum import Enum


class Position(str, Enum):
    QB = "QB"
    RB = "RB"
    WR = "WR"
    TE = "TE"
    DST = "DST"

    @classmethod
    def parse(cls, value):
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().upper())
        except ValueError:
            raise ValueError(f"unknown position: {value!r}") from None


# FLEX is a slot, not a position: it takes a leftover RB, WR, or TE.
FLEX_POSITIONS = frozenset({Position.RB, Position.WR, Position.TE})


@dataclass(frozen=True)
class Slot:
    name: str
    eligible: frozenset

    def __post_init__(self):
        if not self.name or not self.name.strip():
            raise ValueError("slot name must not be empty")
        if not self.eligible:
            raise ValueError(f"slot {self.name} accepts no positions")

    def accepts(self, position):
        return Position.parse(position) in self.eligible


@dataclass(frozen=True)
class Contest:
    """A set of slots plus a salary cap, e.g. DraftKings NFL Classic."""

    name: str
    salary_cap: int
    slots: tuple

    def __post_init__(self):
        if self.salary_cap <= 0:
            raise ValueError("salary cap must be positive")
        if not self.slots:
            raise ValueError("contest must have at least one slot")
        names = [slot.name for slot in self.slots]
        if len(set(names)) != len(names):
            raise ValueError("slot names must be unique")

    @property
    def slot_names(self):
        return tuple(slot.name for slot in self.slots)

    def slot(self, name):
        for slot in self.slots:
            if slot.name == name:
                return slot
        raise ValueError(f"unknown slot: {name!r}")

    def required_counts(self):
        """Minimum players needed per position, ignoring FLEX.

        FLEX can be filled by any of RB/WR/TE, so it adds one to the
        combined pool of those three instead of to a single position.
        """
        counts = {position: 0 for position in Position}
        for slot in self.slots:
            if len(slot.eligible) == 1:
                counts[next(iter(slot.eligible))] += 1
        return counts


def _slot(name, *positions):
    return Slot(name=name, eligible=frozenset(positions))


# DraftKings NFL Classic: 9 slots, $50,000 cap.
CLASSIC = Contest(
    name="NFL Classic",
    salary_cap=50_000,
    slots=(
        _slot("QB", Position.QB),
        _slot("RB1", Position.RB),
        _slot("RB2", Position.RB),
        _slot("WR1", Position.WR),
        _slot("WR2", Position.WR),
        _slot("WR3", Position.WR),
        _slot("TE", Position.TE),
        Slot(name="FLEX", eligible=FLEX_POSITIONS),
        _slot("DST", Position.DST),
    ),
)
