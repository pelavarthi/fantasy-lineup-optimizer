"""Command line: build lineups from a CSV, or backtest past slates.

    python -m fantasy optimize players.csv --lineups 10
    python -m fantasy backtest week1.csv week2.csv --lineups 10

``optimize`` reads the projection CSV (name, position, team, salary,
projected points, optional ownership) and prints the best lineups
under the cap. ``backtest`` reads the same CSV plus an actual_points
column per file and prints how the projections and the built lineups
did against what really happened, hindsight lineup included.
"""

import argparse
import sys

from .evaluation import backtest, load_historical_csv
from .lineups import LineupConstraints, build_lineups
from .ownership import contrarian_score, total_ownership
from .projections import load_slate_csv


def build_parser():
    parser = argparse.ArgumentParser(
        prog="fantasy",
        description="Build daily-fantasy lineups under a salary cap, "
                    "or backtest them against past slates.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    optimize = commands.add_parser(
        "optimize", help="build the best lineups from a projection CSV"
    )
    optimize.add_argument("csv", help="player pool CSV")
    _lineup_options(optimize)

    backtest_parser = commands.add_parser(
        "backtest",
        help="score built lineups against actual points, one CSV per slate",
    )
    backtest_parser.add_argument(
        "csv", nargs="+", help="historical slate CSV(s) with actual_points"
    )
    _lineup_options(backtest_parser)
    return parser


def _lineup_options(parser):
    parser.add_argument(
        "--lineups", type=int, default=1,
        help="how many diverse lineups to build (default 1)",
    )
    parser.add_argument(
        "--max-overlap", type=int, default=6,
        help="most players any two lineups may share (default 6)",
    )
    parser.add_argument(
        "--ownership-weight", type=float, default=0.0,
        help="discount popular players, 0 to 1 (default 0, raw points)",
    )
    parser.add_argument(
        "--min-salary", type=int, default=0,
        help="salary floor: spend at least this much of the cap",
    )
    parser.add_argument(
        "--max-per-team", type=int, default=None,
        help="most players allowed from one team",
    )
    parser.add_argument(
        "--flex-position", choices=("RB", "WR", "TE"), default=None,
        help="force the FLEX slot to this position",
    )
    parser.add_argument(
        "--max-exposure", type=float, default=None,
        help="largest share of the lineups any one player may appear in",
    )
    parser.add_argument(
        "--lock", action="append", default=[], metavar="NAME",
        help="player in every lineup (repeatable)",
    )
    parser.add_argument(
        "--ban", action="append", default=[], metavar="NAME",
        help="player in no lineup (repeatable)",
    )


def _constraints(args):
    return LineupConstraints(
        max_overlap=args.max_overlap,
        locked=frozenset(args.lock),
        banned=frozenset(args.ban),
        min_salary=args.min_salary,
        max_per_team=args.max_per_team,
        flex_position=args.flex_position,
        max_exposure=args.max_exposure,
    )


def _score(args):
    if args.ownership_weight == 0:
        return None
    return contrarian_score(args.ownership_weight)


def format_lineup(lineup, number=None):
    """One lineup as a small table, totals on the first line."""
    heading = f"Lineup {number}  " if number is not None else ""
    lines = [
        f"{heading}salary ${lineup.salary:,}  "
        f"projected {lineup.projected_points:.2f}  "
        f"ownership {total_ownership(lineup) * 100:.0f}%"
    ]
    for slot_name, player in lineup.assignments:
        lines.append(
            f"  {slot_name:<5} {player.name} ({player.team})  "
            f"${player.salary:,}  {player.projected_points:.2f}"
        )
    return "\n".join(lines)


def _optimize(args):
    slate = load_slate_csv(args.csv)
    lineups = build_lineups(
        slate, args.lineups,
        constraints=_constraints(args), score=_score(args),
    )
    for number, lineup in enumerate(lineups, start=1):
        if number > 1:
            print()
        print(format_lineup(lineup, number))
    return 0


def _backtest(args):
    slates = [load_historical_csv(path) for path in args.csv]
    report = backtest(
        slates, count=args.lineups,
        constraints=_constraints(args), score=_score(args),
    )
    for result in report.results:
        metrics = result.metrics
        correlation = (
            f"{metrics.correlation:.2f}"
            if metrics.correlation is not None else "n/a"
        )
        print(
            f"{result.name}: {metrics.players} players  "
            f"MAE {metrics.mae:.2f}  RMSE {metrics.rmse:.2f}  "
            f"bias {metrics.bias:+.2f}  correlation {correlation}"
        )
        for number, lineup in enumerate(result.lineups, start=1):
            print(
                f"  lineup {number}: projected "
                f"{lineup.projected_points:.2f}  actual "
                f"{lineup.actual_points:.2f}"
            )
        capture = (
            f"{result.capture * 100:.1f}%"
            if result.capture is not None else "n/a"
        )
        print(
            f"  hindsight {result.hindsight.actual_points:.2f}  "
            f"regret {result.regret:.2f}  capture {capture}"
        )
    if report.slates > 1:
        capture = (
            f"{report.mean_capture * 100:.1f}%"
            if report.mean_capture is not None else "n/a"
        )
        print(
            f"average over {report.slates} slates: "
            f"MAE {report.mean_mae:.2f}  bias {report.mean_bias:+.2f}  "
            f"best actual {report.mean_best_actual:.2f}  "
            f"regret {report.mean_regret:.2f}  capture {capture}"
        )
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "optimize":
            return _optimize(args)
        return _backtest(args)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
