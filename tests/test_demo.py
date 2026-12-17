"""The demo and its sample slate keep the promises the README makes."""

import subprocess
import sys
from itertools import combinations
from pathlib import Path

from fantasy import (
    LineupConstraints,
    best_lineup,
    build_lineups,
    contrarian_score,
    exposure_report,
    load_slate_csv,
    shared_players,
)

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "examples" / "sample_slate.csv"


def test_sample_slate_loads_and_fills_a_lineup():
    slate = load_slate_csv(SAMPLE)
    assert len(slate) == 31
    assert slate.problems() == []
    for position in ("QB", "RB", "WR", "TE", "DST"):
        assert slate.by_position(position)


def test_demo_lineups_obey_every_guarantee():
    slate = load_slate_csv(SAMPLE)
    optimal = best_lineup(slate)
    lineups = build_lineups(
        slate, 5,
        constraints=LineupConstraints(max_overlap=6, max_exposure=0.6),
        score=contrarian_score(0.4),
    )
    assert len(lineups) == 5
    for lineup in [optimal, *lineups]:
        assert lineup.is_valid()
        assert lineup.salary <= slate.contest.salary_cap
    assert optimal.projected_points >= max(
        lineup.projected_points for lineup in lineups
    )
    for first, second in combinations(lineups, 2):
        assert shared_players(first, second) <= 6
    assert all(entry.fraction <= 0.6 for entry in exposure_report(lineups))


def test_demo_script_runs_clean():
    result = subprocess.run(
        [sys.executable, str(ROOT / "examples" / "demo.py")],
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "best lineup on raw projections" in result.stdout
    assert "Lineup 5" in result.stdout
    assert "all checks passed" in result.stdout
