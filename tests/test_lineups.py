import itertools
import random

import pytest

from fantasy import (
    LineupConstraints,
    Player,
    Slate,
    build_lineups,
    shared_players,
)
from fantasy.optimizer import NoFeasibleLineup, best_lineup
from tests.test_optimizer import base_pool, player


def big_pool():
    rng = random.Random(20261214)
    teams = ["KC", "BUF", "DAL", "MIA", "NYJ", "SF", "PHI", "CIN"]
    pool = []
    for position, count in [("QB", 6), ("RB", 16), ("WR", 20),
                            ("TE", 8), ("DST", 6)]:
        for i in range(count):
            salary = rng.randrange(2500, 9500, 100)
            points = round(salary / 380 + rng.uniform(-3, 3), 1)
            pool.append(player(
                f"{position} {i}", position, salary, max(points, 1.0),
                team=teams[rng.randrange(len(teams))],
            ))
    return pool


def names(lineup):
    return {p.name for p in lineup.players}


def test_builds_many_diverse_lineups():
    slate = Slate(big_pool())
    lineups = build_lineups(slate, 10)
    assert len(lineups) == 10
    for lineup in lineups:
        lineup.validate()
        assert len(names(lineup)) == 9
    # No duplicates, and every pair differs in at least 3 spots.
    assert len({frozenset(names(lineup)) for lineup in lineups}) == 10
    for first, second in itertools.combinations(lineups, 2):
        assert shared_players(first, second) <= 6
    # Best first, then the best that is different enough, and so on.
    scores = [lineup.projected_points for lineup in lineups]
    assert scores == sorted(scores, reverse=True)
    assert lineups[0].projected_points == pytest.approx(
        best_lineup(slate).projected_points
    )


def test_tighter_overlap_spreads_lineups_further():
    lineups = build_lineups(
        Slate(big_pool()), 5, LineupConstraints(max_overlap=4)
    )
    for first, second in itertools.combinations(lineups, 2):
        assert shared_players(first, second) <= 4


def test_each_lineup_is_exactly_the_best_allowed():
    # Brute-force every valid lineup of the small pool, then check
    # each built lineup is the best one obeying the overlap limit
    # against the lineups built before it.
    slate = Slate(base_pool())
    contest = slate.contest
    pools = [slate.for_slot(name) for name in contest.slot_names]
    valid = []
    for combo in itertools.product(*pools):
        if len({p.name for p in combo}) != len(combo):
            continue
        if sum(p.salary for p in combo) > contest.salary_cap:
            continue
        valid.append((
            sum(p.projected_points for p in combo),
            {p.name for p in combo},
        ))

    built = build_lineups(slate, 3, LineupConstraints(max_overlap=5))
    earlier = []
    for lineup in built:
        allowed = [
            points for points, combo in valid
            if all(len(combo & other) <= 5 for other in earlier)
        ]
        assert lineup.projected_points == pytest.approx(max(allowed))
        earlier.append(names(lineup))


def test_locked_and_banned_players():
    rules = LineupConstraints(
        locked={"Qb Two"}, banned={"Rb One", "Wr One"}
    )
    lineups = build_lineups(Slate(big_pool() + base_pool()), 3, rules)
    for lineup in lineups:
        assert "Qb Two" in names(lineup)
        assert "Rb One" not in names(lineup)
        assert "Wr One" not in names(lineup)


def test_flex_position_forces_that_position():
    rules = LineupConstraints(flex_position="WR")
    for lineup in build_lineups(Slate(base_pool()), 2, rules):
        flex = dict(lineup.assignments)["FLEX"]
        assert flex.position.value == "WR"
    with pytest.raises(ValueError, match="FLEX"):
        LineupConstraints(flex_position="QB")


def test_min_salary_spends_the_cap():
    # The plain optimum leaves $2,500 unused; a floor forces the
    # pricey defense in and a downgrade elsewhere to pay for it.
    pool = base_pool() + [player("Gold Dst", "DST", 6000, 8.5)]
    slate = Slate(pool)
    assert best_lineup(slate).salary == 47_500
    lineup = build_lineups(
        slate, 1, LineupConstraints(min_salary=49_000)
    )[0]
    assert lineup.salary >= 49_000
    assert "Gold Dst" in names(lineup)


def test_max_per_team_limits_stacking():
    teams = ["KC", "BUF", "KC", "KC", "DAL", "NYJ", "KC",
             "MIA", "DAL", "NYJ", "KC", "BUF", "KC", "BUF"]
    pool = [
        Player(name=p.name, position=p.position, team=team,
               salary=p.salary, projected_points=p.projected_points)
        for p, team in zip(base_pool(), teams)
    ]
    lineup = build_lineups(
        Slate(pool), 1, LineupConstraints(max_per_team=2)
    )[0]
    counts = {}
    for member in lineup.players:
        counts[member.team] = counts.get(member.team, 0) + 1
    assert max(counts.values()) <= 2


def test_impossible_requests_raise_clearly():
    slate = Slate(base_pool())
    # Overlap of 4 cannot stretch this small pool to 3 lineups.
    with pytest.raises(NoFeasibleLineup, match="could only build 2 of 3"):
        build_lineups(slate, 3, LineupConstraints(max_overlap=4))
    with pytest.raises(ValueError, match="count"):
        build_lineups(slate, 0)
    with pytest.raises(ValueError, match="repeat"):
        build_lineups(slate, 2, LineupConstraints(max_overlap=9))
    with pytest.raises(ValueError, match="locked"):
        build_lineups(slate, 2, LineupConstraints(
            max_overlap=1, locked={"Qb One", "Rb One"}))
    with pytest.raises(ValueError, match="both locked and banned"):
        LineupConstraints(locked={"Qb One"}, banned={"Qb One"})
    with pytest.raises(ValueError, match="not on the slate"):
        build_lineups(slate, 1, LineupConstraints(locked={"Nobody"}))
