"""Ownership-aware scoring and exposure caps.

Projected points say how good a player is. Projected ownership --
the share of the field expected to roster him -- says how much
those points separate you from everyone else. In a big tournament
the chalk quarterback scoring 30 barely moves you, because half
the field got the same 30; a quiet player scoring 30 jumps you
past all of them. So tournament lineups trade a little projection
for uniqueness.

The trade is one number, ``weight``: a player's adjusted score is
``projected * (1 - weight * ownership)``. Weight 0 is the raw
projection (right for cash games, where beating half the field is
the whole job). Weight 0.5 makes a 40%-owned player keep 80% of
his projection, which is usually enough to push a near-equal
low-owned player ahead of him without reaching for long shots.

Exposure is the same idea across your own lineups: the fraction
of them containing a player. A cap (say 30%) keeps one bust from
sinking the whole portfolio, the way max-overlap keeps lineups
from sharing one core. Caps are enforced while building: once a
player has appeared in his allowed share of the lineups, he is
banned from the rest.
"""

import math
from collections import Counter
from dataclasses import dataclass


def _check_weight(weight):
    if isinstance(weight, bool) or not isinstance(weight, (int, float)) \
            or not math.isfinite(weight) or not 0 <= weight <= 1:
        raise ValueError("ownership weight must be between 0 and 1")
    return float(weight)


def _check_cap(cap, label="exposure cap"):
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) \
            or not math.isfinite(cap) or not 0 < cap <= 1:
        raise ValueError(f"{label} must be a fraction above 0 and at most 1")
    return float(cap)


def adjusted_points(player, weight=0.5):
    """Projected points discounted for how popular the player is."""
    weight = _check_weight(weight)
    return player.projected_points * (1 - weight * player.projected_ownership)


def contrarian_score(weight=0.5):
    """A score function for the optimizer that fades the chalk.

    Pass it as ``score=`` to ``optimize_lineup`` or ``build_lineups``
    and "best" starts meaning best after the ownership discount,
    with the search itself unchanged.
    """
    weight = _check_weight(weight)
    return lambda player: adjusted_points(player, weight)


def total_ownership(lineup):
    """Sum of projected ownership across the lineup, as a fraction.

    A lineup of nine 20%-owned players totals 1.8. Lower means the
    lineup is more different from the field as a whole, not just
    at one spot.
    """
    return sum(player.projected_ownership for player in lineup.players)


def average_ownership(lineup):
    """Mean projected ownership per roster spot."""
    players = lineup.players
    if not players:
        return 0.0
    return total_ownership(lineup) / len(players)


@dataclass(frozen=True)
class Exposure:
    """How often one player appears across a set of lineups."""

    name: str
    count: int
    fraction: float


def exposure_report(lineups):
    """Every player's exposure, most-used first."""
    lineups = tuple(lineups)
    if not lineups:
        return ()
    counts = Counter(
        player.name for lineup in lineups for player in lineup.players
    )
    report = [
        Exposure(name=name, count=count, fraction=count / len(lineups))
        for name, count in counts.items()
    ]
    return tuple(sorted(report, key=lambda e: (-e.fraction, e.name)))


def max_appearances(cap, count):
    """Lineups a player may appear in under an exposure cap.

    The cap is a share of the finished set, so 30% of 10 lineups
    allows 3 appearances. The floor is one appearance: a 20% cap
    on 3 lineups still lets a player in once rather than banning
    the whole pool.
    """
    cap = _check_cap(cap)
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive whole number")
    return max(1, math.floor(cap * count))


def capped_players(lineups, count, max_exposure=None, exposure_caps=None):
    """Players who have used up their exposure allowance.

    ``count`` is the size of the finished set, not how many lineups
    exist so far, because the cap is a share of the final portfolio.
    ``exposure_caps`` overrides ``max_exposure`` player by player.
    """
    caps = {}
    for name, cap in (exposure_caps or {}).items():
        caps[str(name).strip()] = _check_cap(cap, f"exposure cap for {name}")
    if max_exposure is not None:
        max_exposure = _check_cap(max_exposure, "max_exposure")
    if max_exposure is None and not caps:
        return frozenset()

    counts = Counter(
        player.name for lineup in lineups for player in lineup.players
    )
    capped = set()
    for name, appearances in counts.items():
        cap = caps.get(name, max_exposure)
        if cap is not None and appearances >= max_appearances(cap, count):
            capped.add(name)
    return frozenset(capped)
