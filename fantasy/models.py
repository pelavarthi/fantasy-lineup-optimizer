"""Player, slate, and lineup data model with validation."""

import math
from dataclasses import dataclass

from .contest import CLASSIC, FLEX_POSITIONS, Position


@dataclass(frozen=True)
class Player:
    name: str
    position: Position
    team: str
    salary: int
    projected_points: float
    # Share of the field expected to roster him, 0 to 1. Optional:
    # sources without ownership leave it at 0 and nothing changes.
    projected_ownership: float = 0.0

    def __post_init__(self):
        name = self.name.strip() if isinstance(self.name, str) else ""
        if not name:
            raise ValueError("player name must not be empty")
        team = self.team.strip().upper() if isinstance(self.team, str) else ""
        if not team:
            raise ValueError(f"{name}: team must not be empty")
        if isinstance(self.salary, bool) or not isinstance(self.salary, int):
            raise ValueError(f"{name}: salary must be a whole dollar amount")
        if self.salary <= 0:
            raise ValueError(f"{name}: salary must be positive")
        points = float(self.projected_points)
        if not math.isfinite(points) or points < 0:
            raise ValueError(f"{name}: projected points must be finite and >= 0")
        if isinstance(self.projected_ownership, bool):
            raise ValueError(f"{name}: projected ownership must be 0 to 1")
        ownership = float(self.projected_ownership)
        if not math.isfinite(ownership) or not 0 <= ownership <= 1:
            raise ValueError(f"{name}: projected ownership must be 0 to 1")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "team", team)
        object.__setattr__(self, "position", Position.parse(self.position))
        object.__setattr__(self, "projected_points", points)
        object.__setattr__(self, "projected_ownership", ownership)

    @property
    def value(self):
        """Projected points per $1,000 of salary."""
        return self.projected_points / (self.salary / 1000)


@dataclass(frozen=True)
class Slate:
    """The pool of players available for one contest."""

    players: tuple
    contest: object = CLASSIC

    def __post_init__(self):
        players = tuple(self.players)
        seen = set()
        for player in players:
            key = player.name.lower()
            if key in seen:
                raise ValueError(f"duplicate player in slate: {player.name}")
            seen.add(key)
        object.__setattr__(self, "players", players)

    def __len__(self):
        return len(self.players)

    def by_position(self, position):
        position = Position.parse(position)
        return tuple(p for p in self.players if p.position == position)

    def for_slot(self, slot_name):
        slot = self.contest.slot(slot_name)
        return tuple(p for p in self.players if slot.accepts(p.position))

    def problems(self):
        """Reasons this pool cannot fill a lineup, empty if it can."""
        issues = []
        for position, needed in self.contest.required_counts().items():
            have = len(self.by_position(position))
            if have < needed:
                issues.append(
                    f"need {needed} {position.value}, slate has {have}"
                )
        flex_slots = sum(
            1 for slot in self.contest.slots if slot.eligible == FLEX_POSITIONS
        )
        if flex_slots:
            needed = sum(
                self.contest.required_counts()[p] for p in FLEX_POSITIONS
            ) + flex_slots
            have = sum(len(self.by_position(p)) for p in FLEX_POSITIONS)
            if have < needed:
                issues.append(
                    f"need {needed} RB/WR/TE including FLEX, slate has {have}"
                )
        return issues

    def validate(self):
        issues = self.problems()
        if issues:
            raise ValueError("slate cannot fill a lineup: " + "; ".join(issues))


@dataclass(frozen=True)
class Lineup:
    """One player assigned to each slot of a contest."""

    assignments: tuple  # tuple of (slot_name, Player), in contest order
    contest: object = CLASSIC

    @classmethod
    def build(cls, picks, contest=CLASSIC):
        """Build from a {slot_name: Player} dict, ordered by the contest."""
        unknown = set(picks) - set(contest.slot_names)
        if unknown:
            raise ValueError(f"unknown slots: {sorted(unknown)}")
        assignments = tuple(
            (name, picks[name]) for name in contest.slot_names if name in picks
        )
        return cls(assignments=assignments, contest=contest)

    @property
    def players(self):
        return tuple(player for _, player in self.assignments)

    @property
    def salary(self):
        return sum(player.salary for player in self.players)

    @property
    def projected_points(self):
        return sum(player.projected_points for player in self.players)

    @property
    def remaining_salary(self):
        return self.contest.salary_cap - self.salary

    def problems(self):
        issues = []
        filled = [name for name, _ in self.assignments]
        for name in self.contest.slot_names:
            if name not in filled:
                issues.append(f"{name} slot is empty")
        if len(set(filled)) != len(filled):
            issues.append("a slot is filled more than once")
        names = [player.name.lower() for player in self.players]
        if len(set(names)) != len(names):
            issues.append("a player appears more than once")
        for slot_name, player in self.assignments:
            if slot_name in self.contest.slot_names:
                if not self.contest.slot(slot_name).accepts(player.position):
                    issues.append(
                        f"{player.name} ({player.position.value}) "
                        f"cannot fill {slot_name}"
                    )
        if self.salary > self.contest.salary_cap:
            issues.append(
                f"salary ${self.salary:,} is over the "
                f"${self.contest.salary_cap:,} cap"
            )
        return issues

    def is_valid(self):
        return not self.problems()

    def validate(self):
        issues = self.problems()
        if issues:
            raise ValueError("invalid lineup: " + "; ".join(issues))
