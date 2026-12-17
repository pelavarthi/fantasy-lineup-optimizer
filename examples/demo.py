"""Demo: build lineups from the sample slate and check the guarantees.

    python examples/demo.py

The sample pool is fictional (31 players with made-up projections),
but everything after loading it is the real library: the exact
branch-and-bound optimum on raw projections, then five diverse
tournament lineups that discount popular players, share at most 6
of 9 players with each other, and use nobody in more than 60% of
the set. The checks at the end verify those promises instead of
trusting the printout, and the script exits non-zero if any fail.
"""

import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fantasy import (  # noqa: E402
    LineupConstraints,
    adjusted_points,
    best_lineup,
    build_lineups,
    contrarian_score,
    exposure_report,
    load_slate_csv,
    shared_players,
)
from fantasy.cli import format_lineup  # noqa: E402

SAMPLE = Path(__file__).with_name("sample_slate.csv")
LINEUPS = 5
MAX_OVERLAP = 6
MAX_EXPOSURE = 0.6
OWNERSHIP_WEIGHT = 0.4


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print(f"  ok: {message}")


def main():
    slate = load_slate_csv(SAMPLE)
    print(f"sample slate: {len(slate)} players, "
          f"${slate.contest.salary_cap:,} cap, "
          f"{len(slate.contest.slots)} slots\n")

    optimal = best_lineup(slate)
    print("best lineup on raw projections:")
    print(format_lineup(optimal))
    print()

    constraints = LineupConstraints(
        max_overlap=MAX_OVERLAP, max_exposure=MAX_EXPOSURE,
    )
    lineups = build_lineups(
        slate, LINEUPS,
        constraints=constraints,
        score=contrarian_score(OWNERSHIP_WEIGHT),
    )
    print(f"{LINEUPS} diverse lineups, ownership weight "
          f"{OWNERSHIP_WEIGHT}, max overlap {MAX_OVERLAP}, "
          f"max exposure {MAX_EXPOSURE:.0%}:")
    for number, lineup in enumerate(lineups, start=1):
        print()
        print(format_lineup(lineup, number))

    print("\nchecks:")
    for lineup in [optimal, *lineups]:
        lineup.validate()  # slots, positions, uniqueness, cap
    check(True, "every lineup fills all 9 slots under the cap")
    check(
        optimal.projected_points
        >= max(lineup.projected_points for lineup in lineups),
        "no diverse lineup beats the raw optimum on projections",
    )
    worst_overlap = max(
        shared_players(first, second)
        for first, second in combinations(lineups, 2)
    )
    check(
        worst_overlap <= MAX_OVERLAP,
        f"any two lineups share at most {worst_overlap} players",
    )
    report = exposure_report(lineups)
    hottest = max(report, key=lambda entry: entry.fraction)
    check(
        hottest.fraction <= MAX_EXPOSURE,
        f"most-used player is {hottest.name} in "
        f"{hottest.count} of {LINEUPS} lineups "
        f"({hottest.fraction:.0%})",
    )
    adjusted = [
        sum(adjusted_points(player, OWNERSHIP_WEIGHT)
            for player in lineup.players)
        for lineup in lineups
    ]
    check(
        adjusted == sorted(adjusted, reverse=True),
        "adjusted scores step down as diversity rules tighten",
    )
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
