"""Build many diverse lineups, not just the single best one.

One optimal lineup is a single bet: if its quarterback busts, every
entry busts. Players entering many contests want a portfolio of strong
lineups that do not all share the same core, so one bad game cannot
sink the whole set.

The builder works one lineup at a time. The first is the plain
optimum. Each next lineup is the exact optimum among lineups that
share at most ``max_overlap`` players with every lineup already
built, so diversity is a hard rule the search obeys, not a penalty
that hopes for the best. Scores therefore step down gently: lineup
two is the best lineup that is genuinely different from lineup one,
and so on.
"""

from dataclasses import dataclass

from .contest import FLEX_POSITIONS, Position
from .optimizer import NoFeasibleLineup, optimize_lineup
from .ownership import capped_players, max_appearances


@dataclass(frozen=True)
class LineupConstraints:
    """Rules every built lineup must obey.

    ``max_overlap`` caps how many players any two lineups may share
    (6 of 9 by default, so each pair differs in at least 3 spots).
    ``locked`` players appear in every lineup and ``banned`` players
    in none. ``min_salary`` is a salary floor: spend at least this
    much of the cap instead of leaving money unused. ``max_per_team``
    limits stacking one team's players. ``flex_position`` forces the
    FLEX slot to a single position (RB, WR, or TE). ``max_exposure``
    caps the share of the finished set any one player may appear in
    (0.3 of 10 lineups is 3 appearances), and ``exposure_caps``
    overrides that share player by player -- a star you trust can
    run hotter than the rest of the pool.
    """

    max_overlap: int = 6
    locked: frozenset = frozenset()
    banned: frozenset = frozenset()
    min_salary: int = 0
    max_per_team: object = None
    flex_position: object = None
    max_exposure: object = None
    exposure_caps: object = None

    def __post_init__(self):
        object.__setattr__(self, "locked", _names(self.locked, "locked"))
        object.__setattr__(self, "banned", _names(self.banned, "banned"))
        if self.locked & self.banned:
            raise ValueError(
                f"players both locked and banned: "
                f"{sorted(self.locked & self.banned)}"
            )
        if isinstance(self.max_overlap, bool) \
                or not isinstance(self.max_overlap, int) \
                or self.max_overlap < 0:
            raise ValueError("max_overlap must be a non-negative whole number")
        if self.flex_position is not None:
            position = Position.parse(self.flex_position)
            if position not in FLEX_POSITIONS:
                raise ValueError("FLEX can only be an RB, WR, or TE")
            object.__setattr__(self, "flex_position", position)
        if self.max_exposure is not None:
            # Reuse the cap check: a bad share fails here, not midway
            # through building the set.
            max_appearances(self.max_exposure, 1)
        caps = {}
        for name, cap in (self.exposure_caps or {}).items():
            name = str(name).strip()
            if not name:
                raise ValueError("exposure cap names must not be empty")
            max_appearances(cap, 1)
            caps[name] = float(cap)
        # Stored as sorted pairs so the frozen dataclass stays hashable.
        object.__setattr__(self, "exposure_caps", tuple(sorted(caps.items())))

    def cap_for(self, name):
        """The exposure share allowed for one player, or None."""
        return dict(self.exposure_caps).get(name, self.max_exposure)


def _names(values, label):
    names = frozenset(str(value).strip() for value in values)
    if "" in names:
        raise ValueError(f"{label} player names must not be empty")
    return names


def shared_players(first, second):
    """How many players two lineups have in common."""
    return len({p.name for p in first.players}
               & {p.name for p in second.players})


def build_lineups(slate, count, constraints=None, score=None):
    """Build ``count`` lineups obeying ``constraints``, best first.

    Each lineup is the highest-scoring one that satisfies every rule
    and shares at most ``max_overlap`` players with each lineup built
    before it, so no two lineups are duplicates and the set spreads
    across different cores. Raises NoFeasibleLineup when the pool
    cannot supply that many lineups under the rules.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive whole number")
    rules = constraints or LineupConstraints()
    roster = len(slate.contest.slots)
    if count > 1 and rules.max_overlap >= roster:
        raise ValueError(
            "max_overlap must be below the roster size, "
            "or lineups could repeat"
        )
    if len(rules.locked) > rules.max_overlap and count > 1:
        raise ValueError(
            "locked players appear in every lineup, so max_overlap "
            "must be at least the number of locked players"
        )
    for name in rules.locked:
        cap = rules.cap_for(name)
        if cap is not None and max_appearances(cap, count) < count:
            raise ValueError(
                f"{name} is locked into every lineup, so his exposure "
                f"cap must allow all {count} of them"
            )

    slot_positions = None
    if rules.flex_position is not None:
        slot_positions = {"FLEX": {rules.flex_position}}

    lineups = []
    for number in range(1, count + 1):
        previous = [{p.name for p in lineup.players} for lineup in lineups]
        # A player who has hit his exposure cap sits out the rest of
        # the set, exactly as if he had been banned for those lineups.
        spent = capped_players(
            lineups, count,
            max_exposure=rules.max_exposure,
            exposure_caps=dict(rules.exposure_caps),
        )
        try:
            result = optimize_lineup(
                slate,
                score=score,
                banned=rules.banned | spent,
                locked=rules.locked,
                min_salary=rules.min_salary,
                max_per_team=rules.max_per_team,
                previous=previous,
                max_overlap=rules.max_overlap if previous else None,
                slot_positions=slot_positions,
            )
        except NoFeasibleLineup as error:
            raise NoFeasibleLineup(
                f"could only build {len(lineups)} of {count} lineups "
                f"under these constraints"
            ) from error
        result.lineup.validate()
        lineups.append(result.lineup)
    return tuple(lineups)
