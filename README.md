# Fantasy Lineup Optimizer

Builds daily-fantasy lineups that maximize projected points under a
salary cap. The contest model follows DraftKings NFL Classic: 9 slots
(QB, 2 RB, 3 WR, TE, FLEX, DST) and a $50,000 cap, where FLEX takes a
leftover RB, WR, or TE.

The optimizer is exact, not a heuristic: branch-and-bound search finds
the provably best lineup for the projections it is given, then builds
a portfolio of diverse lineups around it — each one the best lineup
that shares at most a set number of players with the ones already
built, with popular players discounted and no player used in more
than his exposure cap share of the set. Pure Python, standard library
only, no API key: projections come from a CSV you supply.

## Quickstart

```sh
python examples/demo.py
python -m fantasy optimize examples/sample_slate.csv --lineups 5
python -m pytest
```

The demo loads the fictional 31-player sample slate in
`examples/sample_slate.csv`, prints the best lineup on raw projections
(151.70 points at exactly $50,000), builds five diverse tournament
lineups, and checks its own guarantees: every lineup valid and under
the cap, no pair sharing more than 6 players, nobody in more than
60% of the set.

## Input format

One CSV row per player:

```csv
name,position,team,salary,projected_points,ownership
Aaron Ace,QB,KC,7800,26.5,32%
Ryan Rush,RB,SF,8200,24.2,38%
```

`ownership` (projected share of the field rostering him) is optional;
`32%`, `32`, and `0.32` all mean the same thing. The loader accepts
the common header spellings from real exports (`player`, `pos`,
`projection`, `own%`, ...), salaries like `"$7,000"`, `D/ST`/`DEF` for
the defense, and extra columns it ignores. Bad rows are reported with
their line number instead of failing later inside the optimizer.

For backtesting, add an `actual_points` column with what each player
really scored.

## Command line

```sh
# Best lineup, then diverse alternatives
python -m fantasy optimize players.csv --lineups 10

# Tournament build: fade popular players, cap exposure at 30%
python -m fantasy optimize players.csv --lineups 20 \
    --ownership-weight 0.5 --max-exposure 0.3

# Lock a core, ban a player, force the FLEX to a running back
python -m fantasy optimize players.csv --lock "Aaron Ace" \
    --ban "Ryan Rush" --flex-position RB --min-salary 49000

# How did last week's projections and lineups actually do?
python -m fantasy backtest week1.csv week2.csv --lineups 10
```

Options: `--lineups`, `--max-overlap` (most players any two lineups
may share, default 6), `--ownership-weight` (0 = raw projections,
0.5 = a 40%-owned player keeps 80% of his projection),
`--min-salary` (spend at least this much of the cap),
`--max-per-team`, `--flex-position`, `--max-exposure`, and repeatable
`--lock` / `--ban`. The same options apply to `backtest`.

## Library

```python
from fantasy import (
    LineupConstraints, build_lineups, contrarian_score, load_slate_csv,
)

slate = load_slate_csv("players.csv")
lineups = build_lineups(
    slate, 20,
    constraints=LineupConstraints(max_overlap=6, max_exposure=0.3),
    score=contrarian_score(0.5),
)
for lineup in lineups:
    print(lineup.salary, lineup.projected_points)
```

## How it works

Picking 9 players from a few hundred under a cap is a knapsack with
position constraints, and brute force is hopeless. The search stays
exact by pruning hard:

- A greedy pass plus single-swap improvements seeds a strong
  incumbent, so most branches have a high bar to beat.
- Dominated players — pricier and lower-scoring than enough
  same-position alternatives — are dropped before the search starts.
- The upper bound prices salary in: at any dollars-per-point rate, a
  remaining slot can add at most its best player's score plus the
  value of the money he leaves unspent. Branches whose ceiling cannot
  beat the incumbent are cut.

Diversity is a constraint inside the search, not a penalty after it:
lineup *n* is the exact optimum among lineups sharing at most
`max_overlap` players with every earlier lineup, and players who hit
their exposure cap are banned from the rest of the build. Scores step
down gently instead of collapsing.

Ownership adjusts the score, not the search: a player's adjusted
score is `projected * (1 - weight * ownership)`, so in a tournament
the chalk quarterback's 30 points — which half the field also got —
count for less than a quiet player's 30.

Backtesting grades the forecast and the decision separately:
projection quality as MAE, RMSE, bias, and correlation, and lineup
quality as regret and capture rate against the hindsight lineup (the
best lineup knowable only after the games).

## Layout

- `fantasy/contest.py` — positions, slots, and contest rules
- `fantasy/models.py` — `Player`, `Slate` (the available pool), and
  `Lineup`, each validating itself
- `fantasy/projections.py` — CSV loader and slate builder
- `fantasy/optimizer.py` — branch-and-bound search with locked/banned
  players, salary floor, per-team cap, overlap limit, and FLEX rules
- `fantasy/lineups.py` — builds many diverse lineups instead of one
- `fantasy/ownership.py` — contrarian scoring and exposure caps
- `fantasy/evaluation.py` — backtest: projection error, regret,
  capture rate
- `fantasy/cli.py` — command line over the library
- `examples/` — sample slate and a self-checking demo

## Limits

The optimizer is only as good as the projections fed to it; it finds
the best lineup *for those numbers*, and the backtest exists to check
whether the numbers deserved that trust. Exact search is fast on
realistic pools (a few hundred players), but a pool with thousands of
near-identical cheap players will slow it down — prune the pool to
players you would actually roster.
