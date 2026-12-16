"""Fantasy lineup optimizer."""

from .contest import CLASSIC, FLEX_POSITIONS, Contest, Position, Slot
from .evaluation import (
    BacktestReport,
    HistoricalSlate,
    LineupResult,
    ProjectionMetrics,
    SlateResult,
    backtest,
    evaluate_lineup,
    evaluate_slate,
    load_historical_csv,
    parse_historical_csv,
    projection_metrics,
)
from .lineups import LineupConstraints, build_lineups, shared_players
from .models import Lineup, Player, Slate
from .ownership import (
    Exposure,
    adjusted_points,
    average_ownership,
    capped_players,
    contrarian_score,
    exposure_report,
    max_appearances,
    total_ownership,
)
from .optimizer import (
    NoFeasibleLineup,
    OptimizationResult,
    best_lineup,
    optimize_lineup,
)
from .projections import (
    ProjectionError,
    build_slate,
    load_players_csv,
    load_slate_csv,
    parse_players_csv,
)

__all__ = [
    "CLASSIC",
    "FLEX_POSITIONS",
    "BacktestReport",
    "Contest",
    "Exposure",
    "HistoricalSlate",
    "Lineup",
    "LineupConstraints",
    "LineupResult",
    "NoFeasibleLineup",
    "OptimizationResult",
    "Player",
    "Position",
    "ProjectionError",
    "ProjectionMetrics",
    "Slate",
    "SlateResult",
    "Slot",
    "adjusted_points",
    "average_ownership",
    "backtest",
    "best_lineup",
    "build_lineups",
    "build_slate",
    "capped_players",
    "contrarian_score",
    "evaluate_lineup",
    "evaluate_slate",
    "exposure_report",
    "load_historical_csv",
    "load_players_csv",
    "load_slate_csv",
    "max_appearances",
    "optimize_lineup",
    "parse_historical_csv",
    "parse_players_csv",
    "projection_metrics",
    "shared_players",
    "total_ownership",
]
