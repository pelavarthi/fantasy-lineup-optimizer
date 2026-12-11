# Fantasy Lineup Optimizer

Builds daily-fantasy lineups that maximize projected points under a
salary cap. The contest model follows DraftKings NFL Classic: 9 slots
(QB, 2 RB, 3 WR, TE, FLEX, DST) and a $50,000 cap, where FLEX takes a
leftover RB, WR, or TE.

## Layout

- `fantasy/contest.py` — positions, slots, and contest rules
- `fantasy/models.py` — `Player`, `Slate` (the available pool), and
  `Lineup`, each validating itself

## Tests

```sh
python -m pytest
```
