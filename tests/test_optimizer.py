import itertools
import random
import time

import pytest

from fantasy import Player, Slate
from fantasy.contest import CLASSIC, Contest, Slot
from fantasy.optimizer import NoFeasibleLineup, best_lineup, optimize_lineup


def player(name, position, salary, points, team="KC"):
    return Player(
        name=name, position=position, team=team,
        salary=salary, projected_points=points,
    )


def base_pool():
    return [
        player("Qb One", "QB", 7000, 22.0),
        player("Qb Two", "QB", 5500, 17.0),
        player("Rb One", "RB", 6500, 18.0),
        player("Rb Two", "RB", 5500, 14.0),
        player("Rb Three", "RB", 4500, 11.0),
        player("Rb Four", "RB", 4000, 9.0),
        player("Wr One", "WR", 6800, 19.0),
        player("Wr Two", "WR", 5200, 13.0),
        player("Wr Three", "WR", 4200, 10.0),
        player("Wr Four", "WR", 3800, 8.5),
        player("Te One", "TE", 4800, 12.0),
        player("Te Two", "TE", 3500, 8.0),
        player("Dst One", "DST", 3000, 8.0),
        player("Dst Two", "DST", 2500, 6.5),
    ]


def brute_force_best(slate):
    """The obvious exponential answer, for checking the search against."""
    contest = slate.contest
    best = None
    pools = [slate.for_slot(name) for name in contest.slot_names]
    for combo in itertools.product(*pools):
        if len({p.name for p in combo}) != len(combo):
            continue
        if sum(p.salary for p in combo) > contest.salary_cap:
            continue
        points = sum(p.projected_points for p in combo)
        if best is None or points > best:
            best = points
    return best


def test_finds_best_lineup_under_cap():
    slate = Slate(base_pool())
    result = optimize_lineup(slate)
    lineup = result.lineup
    lineup.validate()
    assert lineup.projected_points == pytest.approx(brute_force_best(slate))
    assert result.score == pytest.approx(lineup.projected_points)
    assert result.nodes_explored > 0
    # Nobody appears twice, and FLEX is a leftover RB/WR/TE.
    names = [p.name for p in lineup.players]
    assert len(set(names)) == 9


def test_cap_forces_a_tradeoff():
    # The pricey QB is the best player, but taking him means punting
    # two other slots. The cheap QB plus upgrades wins on total.
    pool = base_pool() + [player("Pricey Qb", "QB", 11000, 26.0)]
    slate = Slate(pool)
    lineup = best_lineup(slate)
    assert lineup.projected_points == pytest.approx(brute_force_best(slate))
    assert lineup.salary <= CLASSIC.salary_cap


def test_flex_takes_best_leftover():
    pool = [
        player("Wr Three", "WR", 5000, 14.0) if p.name == "Wr Three" else p
        for p in base_pool()
    ] + [player("Wr Five", "WR", 4300, 12.5)]
    lineup = best_lineup(Slate(pool))
    picks = dict(lineup.assignments)
    # Wr Five out-projects Rb Three, so FLEX goes to a receiver here.
    assert picks["FLEX"].name == "Wr Five"


def test_matches_brute_force_on_random_pools():
    rng = random.Random(20261213)
    for trial in range(8):
        pool = []
        for position, count in [("QB", 2), ("RB", 4), ("WR", 5), ("TE", 2), ("DST", 2)]:
            for i in range(count):
                salary = rng.randrange(2500, 9500, 100)
                points = round(salary / 380 + rng.uniform(-4, 4), 1)
                pool.append(player(
                    f"{position} {trial}-{i}", position, salary, max(points, 1.0),
                ))
        slate = Slate(pool)
        expected = brute_force_best(slate)
        if expected is None:
            with pytest.raises(NoFeasibleLineup):
                optimize_lineup(slate)
        else:
            result = optimize_lineup(slate)
            result.lineup.validate()
            assert result.lineup.projected_points == pytest.approx(expected)


def test_no_lineup_under_cap_raises():
    tight = Contest(name="Tight", salary_cap=20_000, slots=CLASSIC.slots)
    with pytest.raises(NoFeasibleLineup, match="cap"):
        optimize_lineup(Slate(base_pool(), contest=tight))


def test_short_slate_is_rejected_before_search():
    pool = [p for p in base_pool() if p.position.value != "DST"]
    with pytest.raises(ValueError, match="cannot fill"):
        optimize_lineup(Slate(pool))


def test_custom_score_changes_the_pick():
    # Penalize salary hard enough and the optimizer goes bargain hunting
    # instead of chasing raw points.
    slate = Slate(base_pool())
    cheap = best_lineup(slate, score=lambda p: p.projected_points - 0.004 * p.salary)
    plain = best_lineup(slate)
    assert cheap.salary < plain.salary


def test_dominated_players_are_pruned_not_needed():
    pool = base_pool() + [
        # Pricier and lower-scoring than three RBs / four WRs, so a
        # better player is always available to swap in.
        player("Rb Dud", "RB", 7000, 10.0),
        player("Wr Dud", "WR", 7000, 8.0),
    ]
    result = optimize_lineup(Slate(pool))
    assert result.players_pruned >= 2
    assert "Rb Dud" not in [p.name for p in result.lineup.players]
    assert result.lineup.projected_points == pytest.approx(
        brute_force_best(Slate(pool))
    )


def test_identical_players_still_fill_slots():
    # Clones dominate each other on paper; enough copies must survive.
    pool = [
        player("Qb A", "QB", 5000, 15.0),
        player("Qb B", "QB", 5000, 15.0),
        player("Rb A", "RB", 5000, 15.0),
        player("Rb B", "RB", 5000, 15.0),
        player("Rb C", "RB", 5000, 15.0),
        player("Rb D", "RB", 5000, 15.0),
        player("Wr A", "WR", 5000, 15.0),
        player("Wr B", "WR", 5000, 15.0),
        player("Wr C", "WR", 5000, 15.0),
        player("Wr D", "WR", 5000, 15.0),
        player("Te A", "TE", 5000, 15.0),
        player("Te B", "TE", 5000, 15.0),
        player("Dst A", "DST", 5000, 15.0),
    ]
    lineup = best_lineup(Slate(pool))
    lineup.validate()
    assert lineup.projected_points == pytest.approx(135.0)


def test_large_pool_stays_fast():
    rng = random.Random(7)
    pool = []
    for position, count in [("QB", 14), ("RB", 36), ("WR", 48), ("TE", 20), ("DST", 16)]:
        for i in range(count):
            salary = rng.randrange(2500, 10500, 100)
            points = round(salary / 360 + rng.uniform(-3.5, 3.5), 1)
            pool.append(player(f"{position} {i}", position, salary, max(points, 1.0)))
    start = time.monotonic()
    result = optimize_lineup(Slate(pool))
    elapsed = time.monotonic() - start
    result.lineup.validate()
    assert elapsed < 5.0
