# Fantasy Lineup Optimizer

Builds daily-fantasy lineups that maximize projected points under a
salary cap. The contest model follows DraftKings NFL Classic: 9 slots
(QB, 2 RB, 3 WR, TE, FLEX, DST) and a $50,000 cap, where FLEX takes a
leftover RB, WR, or TE.

## Layout

- `fantasy/contest.py` — positions, slots, and contest rules
- `fantasy/models.py` — `Player`, `Slate` (the available pool), and
  `Lineup`, each validating itself
- `fantasy/projections.py` — CSV loader for the player pool (name,
  position, team, salary, projected points) and the slate builder;
  bad rows are reported with their line number
- `fantasy/optimizer.py` — branch-and-bound search for the
  highest-projected lineup under the cap, with dominated players
  pruned up front and a salary-priced upper bound cutting branches
  that cannot beat the best lineup found; also enforces locked and
  banned players, a salary floor, a per-team cap, an overlap limit
  against earlier lineups, and a FLEX restricted to one position
- `fantasy/lineups.py` — builds many diverse lineups instead of one:
  each new lineup is the best one that shares at most a set number
  of players with every lineup already built, and no player appears
  in more than his exposure cap share of the set
- `fantasy/ownership.py` — projected ownership (an optional CSV
  column) turned into a contrarian score that discounts popular
  players, plus total/average lineup ownership and an exposure
  report across a set of lineups
- `fantasy/evaluation.py` — backtests against past slates (the same
  CSV plus an `actual_points` column): projection error (MAE, RMSE,
  bias, correlation) and lineup quality as regret and capture rate
  against the hindsight lineup
- `fantasy/cli.py` — command line over the library

## Usage

```sh
python -m fantasy optimize players.csv --lineups 10
python -m fantasy optimize players.csv --ownership-weight 0.5 --lock "Some Qb"
python -m fantasy backtest week1.csv week2.csv --lineups 10
```

## Tests

```sh
python -m pytest
```
