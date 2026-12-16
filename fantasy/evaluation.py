"""Backtest the optimizer against slates that already happened.

A projection is a guess made before the games; the actual points are
what happened. Comparing the two answers two different questions:

- Were the projections any good? Mean absolute error, root mean
  squared error, bias (did we systematically over- or under-project),
  and correlation (did the ranking at least point the right way).
- Was the optimizer any good given those projections? Build lineups
  the normal way, score them with actual points, and compare against
  the hindsight lineup -- the best lineup anyone could have picked
  knowing the results. The gap is regret, and the share of the
  hindsight score the built lineups captured is the capture rate.
  Regret can never reach zero (nobody knows the future), but a
  backtest where regret keeps growing means the projections, not
  the search, need work: the search is exact for whatever score it
  is handed.

A historical slate is the usual player CSV plus an ``actual_points``
column, so a past week loads through the same border validation as a
live one.
"""

import csv
import io
import math
from dataclasses import dataclass
from pathlib import Path

from .lineups import build_lineups
from .optimizer import optimize_lineup
from .projections import ProjectionError, build_slate, parse_players_csv

_ACTUAL_ALIASES = {
    "actual_points",
    "actual points",
    "actual",
    "fantasy_points",
    "fantasy points",
    "points scored",
}


@dataclass(frozen=True)
class HistoricalSlate:
    """One past slate: the pool as projected, plus what actually scored.

    ``actual_points`` maps player name to points scored. It must
    cover exactly the players on the slate -- a missing player would
    silently score as zero in the backtest, and an extra name is
    almost always a typo that should fail loudly instead.
    """

    name: str
    slate: object
    actual_points: object

    def __post_init__(self):
        name = str(self.name).strip()
        if not name:
            raise ValueError("historical slate name must not be empty")
        actuals = _check_actuals(self.slate, self.actual_points)
        object.__setattr__(self, "name", name)
        # Sorted pairs keep the frozen dataclass hashable.
        object.__setattr__(
            self, "actual_points", tuple(sorted(actuals.items()))
        )

    @property
    def actuals(self):
        return dict(self.actual_points)


def _check_actuals(slate, actual_points):
    """Actual points keyed by slate name, or a ValueError saying why not."""
    by_lower = {player.name.lower(): player.name for player in slate.players}
    actuals = {}
    for name, points in dict(actual_points).items():
        canonical = by_lower.get(str(name).strip().lower())
        if canonical is None:
            raise ValueError(f"actual points for unknown player: {name!r}")
        if canonical in actuals:
            raise ValueError(f"duplicate actual points for {canonical}")
        if isinstance(points, bool):
            raise ValueError(f"{canonical}: actual points must be a number")
        value = float(points)
        if not math.isfinite(value):
            raise ValueError(f"{canonical}: actual points must be finite")
        actuals[canonical] = value
    missing = [p.name for p in slate.players if p.name not in actuals]
    if missing:
        raise ValueError(
            "missing actual points for: " + ", ".join(sorted(missing))
        )
    return actuals


@dataclass(frozen=True)
class ProjectionMetrics:
    """How far the projections landed from reality, player by player."""

    players: int
    mae: float  # mean absolute error, in points
    rmse: float  # root mean squared error; punishes big misses harder
    bias: float  # mean actual - projected; negative means over-projected
    correlation: object  # Pearson r, or None when either side is constant


def projection_metrics(slate, actual_points):
    actuals = _check_actuals(slate, actual_points)
    errors = [
        actuals[player.name] - player.projected_points
        for player in slate.players
    ]
    count = len(errors)
    return ProjectionMetrics(
        players=count,
        mae=sum(abs(error) for error in errors) / count,
        rmse=math.sqrt(sum(error * error for error in errors) / count),
        bias=sum(errors) / count,
        correlation=_correlation(
            [player.projected_points for player in slate.players],
            [actuals[player.name] for player in slate.players],
        ),
    )


def _correlation(xs, ys):
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    spread_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    spread_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if spread_x == 0 or spread_y == 0:
        return None
    return sum(
        (x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)
    ) / (spread_x * spread_y)


@dataclass(frozen=True)
class LineupResult:
    """One lineup scored both ways: as projected, and as it played out."""

    lineup: object
    projected_points: float
    actual_points: float


def evaluate_lineup(lineup, actual_points):
    by_lower = {
        str(name).strip().lower(): float(points)
        for name, points in dict(actual_points).items()
    }
    total = 0.0
    for player in lineup.players:
        if player.name.lower() not in by_lower:
            raise ValueError(f"missing actual points for: {player.name}")
        total += by_lower[player.name.lower()]
    return LineupResult(
        lineup=lineup,
        projected_points=lineup.projected_points,
        actual_points=total,
    )


@dataclass(frozen=True)
class SlateResult:
    """One backtested slate: projection quality and lineup quality."""

    name: str
    metrics: ProjectionMetrics
    lineups: tuple  # LineupResult for each built lineup, best first
    hindsight: LineupResult  # best lineup knowing the results

    @property
    def best_actual(self):
        return max(result.actual_points for result in self.lineups)

    @property
    def average_actual(self):
        return sum(r.actual_points for r in self.lineups) / len(self.lineups)

    @property
    def average_projected(self):
        return (
            sum(r.projected_points for r in self.lineups) / len(self.lineups)
        )

    @property
    def regret(self):
        """Points left on the table vs the hindsight lineup (>= 0)."""
        return self.hindsight.actual_points - self.best_actual

    @property
    def capture(self):
        """Share of the hindsight score the best built lineup reached."""
        if self.hindsight.actual_points <= 0:
            return None
        return self.best_actual / self.hindsight.actual_points


@dataclass(frozen=True)
class BacktestReport:
    """Slate results plus the averages across them."""

    results: tuple

    @property
    def slates(self):
        return len(self.results)

    @property
    def mean_mae(self):
        return _mean(result.metrics.mae for result in self.results)

    @property
    def mean_bias(self):
        return _mean(result.metrics.bias for result in self.results)

    @property
    def mean_best_actual(self):
        return _mean(result.best_actual for result in self.results)

    @property
    def mean_average_actual(self):
        return _mean(result.average_actual for result in self.results)

    @property
    def mean_regret(self):
        return _mean(result.regret for result in self.results)

    @property
    def mean_capture(self):
        captures = [
            result.capture for result in self.results
            if result.capture is not None
        ]
        return _mean(captures) if captures else None


def _mean(values):
    values = list(values)
    return sum(values) / len(values)


def evaluate_slate(historical, count=1, constraints=None, score=None):
    """Build lineups for one historical slate and score them for real.

    The built lineups obey ``constraints`` and ``score`` exactly as a
    live build would. The hindsight lineup obeys neither -- it is the
    ceiling, the best score the cap and slots allowed that week.
    """
    actuals = historical.actuals
    built = build_lineups(
        historical.slate, count, constraints=constraints, score=score
    )
    hindsight = optimize_lineup(
        historical.slate, score=lambda player: actuals[player.name]
    ).lineup
    return SlateResult(
        name=historical.name,
        metrics=projection_metrics(historical.slate, actuals),
        lineups=tuple(evaluate_lineup(lineup, actuals) for lineup in built),
        hindsight=evaluate_lineup(hindsight, actuals),
    )


def backtest(historical_slates, count=1, constraints=None, score=None):
    """Backtest a list of historical slates into one report."""
    slates = tuple(historical_slates)
    if not slates:
        raise ValueError("backtest needs at least one historical slate")
    return BacktestReport(results=tuple(
        evaluate_slate(slate, count=count, constraints=constraints,
                       score=score)
        for slate in slates
    ))


def parse_historical_csv(text, name="slate"):
    """Parse a player CSV with an actual_points column into a slate."""
    players = parse_players_csv(text)
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    headers = {
        (header or "").strip().lower(): header
        for header in reader.fieldnames or []
    }
    actual_header = next(
        (headers[alias] for alias in _ACTUAL_ALIASES if alias in headers),
        None,
    )
    if actual_header is None:
        raise ProjectionError("missing required column(s): actual_points")
    name_header = next(
        (headers[alias] for alias in ("name", "player", "player name")
         if alias in headers),
        None,
    )
    actuals = {}
    for row in reader:
        player_name = (row[name_header] or "").strip()
        if not player_name:
            continue
        line = reader.line_num
        raw = (row[actual_header] or "").strip()
        try:
            actuals[player_name] = float(raw)
        except ValueError:
            raise ProjectionError(
                f"line {line}: bad actual points {raw!r}"
            ) from None
    return HistoricalSlate(
        name=name, slate=build_slate(players), actual_points=actuals
    )


def load_historical_csv(path, name=None):
    """Load one historical slate CSV; the file stem names it by default."""
    path = Path(path)
    return parse_historical_csv(
        path.read_text(encoding="utf-8-sig"), name=name or path.stem
    )
