import pytest

from fantasy import (
    HistoricalSlate,
    LineupConstraints,
    Player,
    Slate,
    backtest,
    evaluate_lineup,
    evaluate_slate,
    parse_historical_csv,
    projection_metrics,
)
from fantasy.projections import ProjectionError


def player(name, position, salary, points, team="KC"):
    return Player(
        name=name, position=position, team=team, salary=salary,
        projected_points=points,
    )


def pool():
    # Only the quarterback spot is a real choice, and the projection
    # gets it wrong: the quieter quarterback outscores the chalk.
    return [
        player("Chalk Qb", "QB", 7000, 24.0),
        player("Quiet Qb", "QB", 7000, 23.0),
        player("Rb One", "RB", 5000, 15.0),
        player("Rb Two", "RB", 5000, 14.0),
        player("Rb Three", "RB", 4000, 10.0),
        player("Wr One", "WR", 5000, 15.0),
        player("Wr Two", "WR", 5000, 14.0),
        player("Wr Three", "WR", 5000, 13.0),
        player("Te One", "TE", 4000, 11.0),
        player("Dst One", "DST", 3000, 8.0),
    ]


def actuals():
    return {
        "Chalk Qb": 18.0,
        "Quiet Qb": 30.0,
        "Rb One": 15.0,
        "Rb Two": 14.0,
        "Rb Three": 10.0,
        "Wr One": 15.0,
        "Wr Two": 14.0,
        "Wr Three": 13.0,
        "Te One": 11.0,
        "Dst One": 8.0,
    }


def historical(name="week1"):
    return HistoricalSlate(
        name=name, slate=Slate(pool()), actual_points=actuals()
    )


def test_projection_metrics_measure_error_and_bias():
    slate = Slate([
        player("A", "QB", 5000, 20.0),
        player("B", "RB", 5000, 10.0),
        player("C", "WR", 5000, 10.0),
    ])
    metrics = projection_metrics(slate, {"A": 24.0, "B": 8.0, "C": 10.0})
    assert metrics.players == 3
    assert metrics.mae == pytest.approx(2.0)
    assert metrics.rmse == pytest.approx((20 / 3) ** 0.5)
    assert metrics.bias == pytest.approx(2 / 3)


def test_correlation_is_one_when_ranking_is_perfect():
    slate = Slate([
        player("A", "QB", 5000, 20.0),
        player("B", "RB", 5000, 10.0),
        player("C", "WR", 5000, 5.0),
    ])
    metrics = projection_metrics(slate, {"A": 30.0, "B": 15.0, "C": 7.5})
    assert metrics.correlation == pytest.approx(1.0)


def test_correlation_is_none_when_actuals_are_constant():
    slate = Slate([
        player("A", "QB", 5000, 20.0),
        player("B", "RB", 5000, 10.0),
    ])
    metrics = projection_metrics(slate, {"A": 10.0, "B": 10.0})
    assert metrics.correlation is None


def test_actual_points_must_cover_exactly_the_slate():
    with pytest.raises(ValueError, match="missing actual points"):
        HistoricalSlate(
            name="week1", slate=Slate(pool()),
            actual_points={"Chalk Qb": 18.0},
        )
    extra = dict(actuals(), Nobody=5.0)
    with pytest.raises(ValueError, match="unknown player"):
        HistoricalSlate(
            name="week1", slate=Slate(pool()), actual_points=extra
        )


def test_negative_actual_points_are_allowed():
    points = dict(actuals(), **{"Dst One": -4.0})
    slate = HistoricalSlate(
        name="week1", slate=Slate(pool()), actual_points=points
    )
    assert slate.actuals["Dst One"] == -4.0


def test_backtest_scores_built_lineup_against_hindsight():
    result = evaluate_slate(historical())
    built = result.lineups[0]
    # The optimizer trusts the projection and rosters the chalk...
    assert "Chalk Qb" in {p.name for p in built.lineup.players}
    assert built.projected_points == pytest.approx(124.0)
    assert built.actual_points == pytest.approx(118.0)
    # ...but hindsight knows the quiet quarterback went off.
    assert "Quiet Qb" in {p.name for p in result.hindsight.lineup.players}
    assert result.hindsight.actual_points == pytest.approx(130.0)
    assert result.regret == pytest.approx(12.0)
    assert result.capture == pytest.approx(118 / 130)


def test_backtest_with_many_lineups_uses_the_best_of_the_set():
    result = evaluate_slate(
        historical(), count=2,
        constraints=LineupConstraints(max_overlap=8),
    )
    assert len(result.lineups) == 2
    assert result.best_actual >= result.lineups[0].actual_points
    assert result.average_actual == pytest.approx(
        sum(r.actual_points for r in result.lineups) / 2
    )
    assert result.regret >= 0


def test_backtest_averages_across_slates():
    report = backtest([historical("week1"), historical("week2")])
    assert report.slates == 2
    assert report.mean_regret == pytest.approx(12.0)
    assert report.mean_capture == pytest.approx(118 / 130)
    assert report.mean_best_actual == pytest.approx(118.0)


def test_backtest_needs_at_least_one_slate():
    with pytest.raises(ValueError, match="at least one"):
        backtest([])


def test_evaluate_lineup_rejects_missing_actuals():
    result = evaluate_slate(historical())
    with pytest.raises(ValueError, match="missing actual points"):
        evaluate_lineup(result.lineups[0].lineup, {"Chalk Qb": 18.0})


HISTORICAL_CSV = """name,position,team,salary,projected_points,actual_points
Chalk Qb,QB,KC,7000,24,18
Quiet Qb,QB,KC,7000,23,30
Rb One,RB,KC,5000,15,15
Rb Two,RB,KC,5000,14,14
Rb Three,RB,KC,4000,10,10
Wr One,WR,KC,5000,15,15
Wr Two,WR,KC,5000,14,14
Wr Three,WR,KC,5000,13,13
Te One,TE,KC,4000,11,11
Dst One,DST,KC,3000,8,8
"""


def test_historical_csv_loads_projections_and_actuals():
    slate = parse_historical_csv(HISTORICAL_CSV, name="week1")
    assert slate.name == "week1"
    assert slate.actuals["Quiet Qb"] == 30.0
    assert evaluate_slate(slate).regret == pytest.approx(12.0)


def test_historical_csv_needs_an_actual_points_column():
    text = HISTORICAL_CSV.replace(",actual_points", "").replace(",18", "")
    with pytest.raises(ProjectionError, match="actual_points"):
        parse_historical_csv(text)


def test_historical_csv_bad_actual_names_its_line():
    text = HISTORICAL_CSV.replace("24,18", "24,lots")
    with pytest.raises(ProjectionError, match="line 2"):
        parse_historical_csv(text)
