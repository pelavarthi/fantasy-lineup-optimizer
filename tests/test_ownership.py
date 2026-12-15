import pytest

from fantasy import (
    LineupConstraints,
    Player,
    Slate,
    adjusted_points,
    average_ownership,
    build_lineups,
    capped_players,
    contrarian_score,
    exposure_report,
    max_appearances,
    parse_players_csv,
    total_ownership,
)
from fantasy.optimizer import best_lineup
from fantasy.projections import ProjectionError
from tests.test_lineups import big_pool


def player(name, position, salary, points, ownership=0.0, team="KC"):
    return Player(
        name=name, position=position, team=team, salary=salary,
        projected_points=points, projected_ownership=ownership,
    )


def chalk_pool():
    # Only the quarterback spot is a real choice: the chalk projects
    # a point more, but 60% of the field is on him.
    return [
        player("Chalk Qb", "QB", 7000, 24.0, ownership=0.60),
        player("Quiet Qb", "QB", 7000, 23.0, ownership=0.05),
        player("Rb One", "RB", 5000, 15.0, ownership=0.20),
        player("Rb Two", "RB", 5000, 14.0, ownership=0.10),
        player("Rb Three", "RB", 4000, 10.0, ownership=0.05),
        player("Wr One", "WR", 5000, 15.0, ownership=0.25),
        player("Wr Two", "WR", 5000, 14.0, ownership=0.15),
        player("Wr Three", "WR", 5000, 13.0, ownership=0.10),
        player("Te One", "TE", 4000, 11.0, ownership=0.10),
        player("Dst One", "DST", 3000, 8.0, ownership=0.10),
    ]


def test_ownership_defaults_to_zero_and_is_validated():
    assert player("A", "QB", 5000, 20.0).projected_ownership == 0.0
    for bad in (-0.1, 1.5, float("nan")):
        with pytest.raises(ValueError):
            player("A", "QB", 5000, 20.0, ownership=bad)


def test_csv_ownership_spellings_all_mean_the_same_fraction():
    text = (
        "name,position,team,salary,projected_points,ownership\n"
        "A,QB,KC,7000,24,25%\n"
        "B,RB,KC,6000,18,25\n"
        "C,WR,KC,6000,17,0.25\n"
        "D,TE,KC,4000,10,\n"
    )
    players = parse_players_csv(text)
    assert [p.projected_ownership for p in players] == [0.25, 0.25, 0.25, 0.0]


def test_csv_without_ownership_column_still_loads():
    text = "name,position,team,salary,projected_points\nA,QB,KC,7000,24\n"
    assert parse_players_csv(text)[0].projected_ownership == 0.0


def test_csv_bad_ownership_names_its_line():
    text = (
        "name,position,team,salary,projected_points,own%\n"
        "A,QB,KC,7000,24,lots\n"
    )
    with pytest.raises(ProjectionError, match="line 2"):
        parse_players_csv(text)
    text = text.replace("lots", "150%")
    with pytest.raises(ProjectionError, match="line 2"):
        parse_players_csv(text)


def test_adjusted_points_discounts_by_ownership():
    chalk = player("Chalk", "QB", 7000, 24.0, ownership=0.40)
    assert adjusted_points(chalk, weight=0) == pytest.approx(24.0)
    # 40% owned at weight 0.5 keeps 80% of the projection.
    assert adjusted_points(chalk, weight=0.5) == pytest.approx(19.2)
    assert adjusted_points(chalk, weight=1) == pytest.approx(14.4)
    quiet = player("Quiet", "QB", 7000, 24.0, ownership=0.0)
    assert adjusted_points(quiet, weight=1) == pytest.approx(24.0)


def test_bad_weight_is_rejected_before_any_search():
    with pytest.raises(ValueError):
        contrarian_score(weight=1.5)
    with pytest.raises(ValueError):
        adjusted_points(player("A", "QB", 5000, 20.0), weight=-0.1)


def test_contrarian_score_fades_the_chalk_quarterback():
    slate = Slate(chalk_pool())
    raw = best_lineup(slate)
    assert "Chalk Qb" in {p.name for p in raw.players}
    faded = best_lineup(slate, score=contrarian_score(0.5))
    assert "Quiet Qb" in {p.name for p in faded.players}
    # The trade costs a projected point and buys a much quieter lineup.
    assert faded.projected_points == pytest.approx(raw.projected_points - 1)
    assert total_ownership(faded) < total_ownership(raw)


def test_total_and_average_ownership():
    lineup = best_lineup(Slate(chalk_pool()))
    expected = sum(p.projected_ownership for p in lineup.players)
    assert total_ownership(lineup) == pytest.approx(expected)
    assert average_ownership(lineup) == pytest.approx(expected / 9)


def test_max_appearances_is_a_share_of_the_finished_set():
    assert max_appearances(0.3, 10) == 3
    assert max_appearances(0.25, 10) == 2
    assert max_appearances(1.0, 10) == 10
    # A tight cap on a small set still allows one appearance.
    assert max_appearances(0.2, 3) == 1
    for bad in (0, -0.1, 1.5):
        with pytest.raises(ValueError):
            max_appearances(bad, 10)


def test_exposure_report_counts_and_sorts():
    slate = Slate(big_pool())
    lineups = build_lineups(slate, 4)
    report = exposure_report(lineups)
    assert report[0].fraction >= report[-1].fraction
    for entry in report:
        assert entry.count == sum(
            entry.name in {p.name for p in lineup.players}
            for lineup in lineups
        )
        assert entry.fraction == pytest.approx(entry.count / 4)
    assert exposure_report(()) == ()


def test_capped_players_uses_the_final_count_not_progress():
    slate = Slate(chalk_pool())
    lineup = best_lineup(slate)
    names = {p.name for p in lineup.players}
    # One appearance is already the whole allowance at 10% of 10.
    assert capped_players([lineup], 10, max_exposure=0.1) == names
    # At 50% of 10 nobody is capped after a single lineup.
    assert capped_players([lineup], 10, max_exposure=0.5) == frozenset()
    assert capped_players([lineup], 10) == frozenset()


def test_build_lineups_respects_max_exposure():
    slate = Slate(big_pool())
    lineups = build_lineups(
        slate, 10, LineupConstraints(max_exposure=0.3)
    )
    assert len(lineups) == 10
    for entry in exposure_report(lineups):
        assert entry.count <= 3


def test_per_player_cap_overrides_the_global_one():
    slate = Slate(big_pool())
    star = best_lineup(slate).players[0].name
    lineups = build_lineups(
        slate, 6,
        LineupConstraints(max_exposure=0.5, exposure_caps={star: 0.17}),
    )
    report = {entry.name: entry for entry in exposure_report(lineups)}
    assert report[star].count <= 1
    assert all(entry.count <= 3 for entry in report.values())


def test_locked_player_needs_a_cap_that_allows_every_lineup():
    slate = Slate(big_pool())
    star = best_lineup(slate).players[0].name
    with pytest.raises(ValueError, match="locked"):
        build_lineups(
            slate, 5,
            LineupConstraints(locked={star}, max_exposure=0.4),
        )
    # A cap of 1.0 is no cap at all, so locking works again.
    lineups = build_lineups(
        slate, 3,
        LineupConstraints(locked={star}, exposure_caps={star: 1.0}),
    )
    assert all(star in {p.name for p in lineup.players} for lineup in lineups)


def test_bad_exposure_rules_fail_fast():
    with pytest.raises(ValueError):
        LineupConstraints(max_exposure=0)
    with pytest.raises(ValueError):
        LineupConstraints(exposure_caps={"Someone": 2.0})
    with pytest.raises(ValueError):
        LineupConstraints(exposure_caps={"  ": 0.5})
