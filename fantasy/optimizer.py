"""Branch-and-bound search for the best lineup under the salary cap.

Trying every combination of a real player pool is hopeless, so the search
walks slot by slot and abandons a branch as soon as it provably cannot
beat the best lineup found so far. Three things make that pruning bite:

- A greedy pass (plus single-swap improvements) seeds a strong incumbent
  before the search starts, so most branches have a high bar to clear.
- Dominated players are dropped up front: if enough players at the same
  position are both cheaper and higher-scoring, one of them can always
  be swapped in, so the dominated player is in no optimal lineup.
- The upper bound prices salary in. For any price per dollar of salary,
  a remaining slot can add at most the best (score - price * salary)
  among its candidates, plus that price times the cap room left. The
  tightest such bound over a grid of prices is still a true ceiling,
  because every real completion pays for its salary somehow.

Slots with identical eligibility (RB1/RB2, the three WR slots) are
filled in candidate order, so the same pair of running backs is never
tried in both orders.

Extra lineup rules (locked and banned players, a salary floor, a cap
on players from one team, a limit on overlap with lineups already
built, a FLEX restricted to one position) are checked as the walk
goes, so a branch that breaks one is abandoned the moment it breaks
it instead of at the leaf. Dominated-player pruning is skipped when
such a rule is active: swapping in a cheaper, better dominator could
break the rule the original player satisfied, so the swap argument
no longer holds.
"""

from dataclasses import dataclass

from .contest import Position
from .models import Lineup

_EPSILON = 1e-9


class NoFeasibleLineup(ValueError):
    """No lineup fits the contest rules and salary cap."""


@dataclass(frozen=True)
class OptimizationResult:
    lineup: Lineup
    score: float  # objective value of the lineup (projected points by default)
    nodes_explored: int
    players_pruned: int


def optimize_lineup(slate, score=None, *, banned=(), locked=(),
                    min_salary=0, max_per_team=None, previous=(),
                    max_overlap=None, slot_positions=None):
    """Return the highest-scoring valid lineup from a slate.

    ``score`` rates a player; it defaults to projected points. A custom
    score (say, points adjusted for ownership) changes what "best"
    means without changing the search.

    The keyword rules narrow what counts as valid: ``banned`` players
    are never picked, ``locked`` players always are, total salary must
    reach ``min_salary`` (spend most of the cap), at most
    ``max_per_team`` players share a team, the lineup shares at most
    ``max_overlap`` players with each lineup in ``previous``, and
    ``slot_positions`` restricts a slot to fewer positions than the
    contest allows (``{"FLEX": {"RB"}}`` forces a running back FLEX).
    The result is still exact: the best lineup that obeys every rule.
    """
    slate.validate()
    rate = score or (lambda player: player.projected_points)
    contest = slate.contest
    banned = frozenset(banned)
    locked = frozenset(locked)
    _check_rules(slate, banned, locked, min_salary, max_per_team,
                 previous, max_overlap, slot_positions)

    pool = [p for p in slate.players if p.name not in banned]
    # The dominator swap can break a rule (see module docstring), so
    # only prune when nothing but bans and slot restrictions apply.
    constrained = bool(locked or min_salary or max_per_team
                       or max_overlap is not None)
    if constrained:
        pruned = 0
    else:
        pool, pruned = _drop_dominated(pool, contest, rate)
    slots = _search_order(contest, pool, rate, slot_positions)
    if any(not candidates for _, candidates in slots):
        raise NoFeasibleLineup("slate cannot fill every slot")

    search = _Search(contest, slots, rate, locked=locked,
                     min_salary=min_salary, max_per_team=max_per_team,
                     previous=previous, max_overlap=max_overlap)
    best = search.run()
    if best is None:
        raise NoFeasibleLineup(
            "no lineup fits the contest rules, salary cap, "
            "and lineup constraints"
        )
    picks, best_score = best
    lineup = Lineup.build(picks, contest=contest)
    lineup.validate()
    return OptimizationResult(
        lineup=lineup,
        score=best_score,
        nodes_explored=search.nodes,
        players_pruned=pruned,
    )


def best_lineup(slate, score=None, **rules):
    """Just the optimal Lineup, without the search statistics."""
    return optimize_lineup(slate, score=score, **rules).lineup


def _check_rules(slate, banned, locked, min_salary, max_per_team,
                 previous, max_overlap, slot_positions):
    names = {p.name for p in slate.players}
    unknown = (banned | locked) - names
    if unknown:
        raise ValueError(f"players not on the slate: {sorted(unknown)}")
    if banned & locked:
        raise ValueError(
            f"players both locked and banned: {sorted(banned & locked)}"
        )
    if len(locked) > len(slate.contest.slots):
        raise ValueError("more locked players than lineup slots")
    if isinstance(min_salary, bool) or not isinstance(min_salary, int) \
            or min_salary < 0:
        raise ValueError("min_salary must be a non-negative whole amount")
    if min_salary > slate.contest.salary_cap:
        raise ValueError("min_salary is above the salary cap")
    if max_per_team is not None and (
            isinstance(max_per_team, bool)
            or not isinstance(max_per_team, int) or max_per_team < 1):
        raise ValueError("max_per_team must be a positive whole number")
    if max_overlap is not None:
        if not previous:
            raise ValueError("max_overlap needs previous lineups to limit")
        if isinstance(max_overlap, bool) \
                or not isinstance(max_overlap, int) or max_overlap < 0:
            raise ValueError("max_overlap must be a non-negative whole number")
    for slot_name, positions in (slot_positions or {}).items():
        slot = slate.contest.slot(slot_name)
        wanted = {Position.parse(p) for p in positions}
        if not wanted or not wanted <= slot.eligible:
            raise ValueError(
                f"{slot_name} cannot be restricted to {sorted(positions)}"
            )


def _drop_dominated(players, contest, rate):
    """Remove players who can be swapped out for someone at least as good.

    A player is dominated when at least as many same-position players
    are cheaper-or-equal and score higher-or-equal as there are slots
    that could take his position. At most one fewer of those slots can
    already hold a dominator, so an unused dominator always exists to
    swap in without raising salary or lowering score.
    """
    slots_per_position = {}
    for slot in contest.slots:
        for position in slot.eligible:
            slots_per_position[position] = slots_per_position.get(position, 0) + 1

    kept = []
    for player in players:
        needed = slots_per_position.get(player.position, 0)
        dominators = 0
        for other in players:
            if other is player or other.position is not player.position:
                continue
            if other.salary <= player.salary and rate(other) >= rate(player):
                # Identical players: only the earlier name dominates, so
                # a pool of clones keeps enough copies to fill the slots.
                if (other.salary, rate(other)) != (player.salary, rate(player)) \
                        or other.name < player.name:
                    dominators += 1
        if dominators < needed:
            kept.append(player)
    return kept, len(players) - len(kept)


def _search_order(contest, pool, rate, slot_positions=None):
    """Slots with their candidates, scarcest slot first, FLEX last.

    Candidates are sorted by score so the search tries the promising
    players first and finds good lineups early. A slot restricted by
    ``slot_positions`` only gets candidates at those positions.
    """
    restrictions = {
        name: {Position.parse(p) for p in positions}
        for name, positions in (slot_positions or {}).items()
    }
    slots = []
    for slot in contest.slots:
        allowed = restrictions.get(slot.name, slot.eligible)
        candidates = [p for p in pool if p.position in allowed]
        candidates.sort(key=lambda p: (-rate(p), p.salary, p.name))
        slots.append((slot, candidates))
    # Stable sort: identical slots stay adjacent and in contest order.
    slots.sort(key=lambda pair: len(pair[1]))
    return slots


class _Search:
    def __init__(self, contest, slots, rate, locked=(), min_salary=0,
                 max_per_team=None, previous=(), max_overlap=None):
        self.contest = contest
        self.slots = slots
        self.rate = rate
        self.locked = frozenset(locked)
        self.min_salary = min_salary
        self.max_per_team = max_per_team
        self.previous = [frozenset(names) for names in previous]
        self.max_overlap = max_overlap
        self.nodes = 0
        self.best_picks = None
        self.best_score = float("-inf")

        # Cheapest and priciest possible fills for the slots from i on.
        self.min_salary_from = [0] * (len(slots) + 1)
        self.max_salary_from = [0] * (len(slots) + 1)
        for i in range(len(slots) - 1, -1, -1):
            salaries = [p.salary for p in slots[i][1]]
            self.min_salary_from[i] = self.min_salary_from[i + 1] + min(salaries)
            self.max_salary_from[i] = self.max_salary_from[i + 1] + max(salaries)

        # Best score the slots from i onward could add, ignoring reuse.
        self.max_score_from = [0.0] * (len(slots) + 1)
        for i in range(len(slots) - 1, -1, -1):
            self.max_score_from[i] = self.max_score_from[i + 1] + max(
                rate(p) for p in slots[i][1]
            )

        self._build_price_bounds()

    def _build_price_bounds(self):
        """Suffix bounds for a grid of salary prices (see module docstring)."""
        ratios = [
            self.rate(p) / p.salary for _, candidates in self.slots for p in candidates
        ]
        top = max(ratios) if ratios else 0.0
        self.prices = [top * step / 24 for step in range(25)]
        # adjusted_from[i][k]: best total (score - price * salary) the
        # slots from i onward could add at price k, ignoring reuse.
        self.adjusted_from = [[0.0] * len(self.prices) for _ in self.slots]
        self.adjusted_from.append([0.0] * len(self.prices))
        for i in range(len(self.slots) - 1, -1, -1):
            for k, price in enumerate(self.prices):
                best_here = max(
                    self.rate(p) - price * p.salary for p in self.slots[i][1]
                )
                self.adjusted_from[i][k] = self.adjusted_from[i + 1][k] + best_here

    def run(self):
        # A greedy seed might break a rule; with rules active the walk
        # finds its first incumbent on its own, best candidates first.
        if not (self.locked or self.min_salary or self.max_per_team
                or self.max_overlap is not None):
            self._seed_with_greedy()
        overlaps = tuple(0 for _ in self.previous)
        self._walk(0, {}, set(), 0, 0.0, -1, overlaps, {})
        if self.best_picks is None:
            return None
        return self.best_picks, self.best_score

    def _upper_bound(self, index, salary, score):
        cap_room = self.contest.salary_cap - salary
        bound = score + self.max_score_from[index]
        for k, price in enumerate(self.prices):
            priced = score + self.adjusted_from[index][k] + price * cap_room
            if priced < bound:
                bound = priced
        return bound

    def _locked_still_placeable(self, index, used):
        """Every locked player not yet picked fits some remaining slot."""
        for name in self.locked - used:
            placeable = any(
                any(p.name == name for p in candidates)
                for _, candidates in self.slots[index:]
            )
            if not placeable:
                return False
        return True

    def _walk(self, index, picks, used, salary, score, prev_candidate,
              overlaps, team_counts):
        self.nodes += 1
        if index == len(self.slots):
            if self.locked <= used and salary >= self.min_salary \
                    and score > self.best_score:
                self.best_score = score
                self.best_picks = dict(picks)
            return
        if salary + self.min_salary_from[index] > self.contest.salary_cap:
            return
        # Even the priciest fill cannot reach the salary floor.
        if salary + self.max_salary_from[index] < self.min_salary:
            return
        if self.locked and not self._locked_still_placeable(index, used):
            return
        if self._upper_bound(index, salary, score) <= self.best_score + _EPSILON:
            return

        slot, candidates = self.slots[index]
        # Identical slots fill in candidate order, killing permutations.
        start = 0
        if index and self.slots[index - 1][0].eligible == slot.eligible \
                and self.slots[index - 1][1] == candidates:
            start = prev_candidate + 1
        for i in range(start, len(candidates)):
            player = candidates[i]
            if player.name in used:
                continue
            # Candidates are score-sorted: once one cannot beat the
            # incumbent even with perfect help, none after it can either.
            ceiling = score + self.rate(player) + self.max_score_from[index + 1]
            if ceiling <= self.best_score + _EPSILON:
                break
            new_salary = salary + player.salary
            if new_salary + self.min_salary_from[index + 1] > self.contest.salary_cap:
                continue
            if self.max_per_team is not None and \
                    team_counts.get(player.team, 0) >= self.max_per_team:
                continue
            new_overlaps = overlaps
            if self.max_overlap is not None:
                new_overlaps = tuple(
                    count + (player.name in names)
                    for count, names in zip(overlaps, self.previous)
                )
                if any(count > self.max_overlap for count in new_overlaps):
                    continue
            picks[slot.name] = player
            used.add(player.name)
            team_counts[player.team] = team_counts.get(player.team, 0) + 1
            self._walk(
                index + 1, picks, used, new_salary,
                score + self.rate(player), i, new_overlaps, team_counts,
            )
            team_counts[player.team] -= 1
            used.discard(player.name)
            del picks[slot.name]

    def _seed_with_greedy(self):
        """Build a few greedy lineups and keep the best as the incumbent."""
        keys = [
            lambda p: self.rate(p),
            lambda p: self.rate(p) / p.salary,
            lambda p: self.rate(p) - 0.002 * p.salary,
        ]
        for key in keys:
            picks = self._greedy(key)
            if picks is None:
                continue
            picks = self._improve_by_swaps(picks)
            score = sum(self.rate(p) for p in picks.values())
            if score > self.best_score:
                self.best_score = score
                self.best_picks = picks

    def _greedy(self, key):
        picks, used, salary = {}, set(), 0
        for index, (slot, candidates) in enumerate(self.slots):
            choices = [
                p for p in candidates
                if p.name not in used
                and salary + p.salary + self.min_salary_from[index + 1]
                <= self.contest.salary_cap
            ]
            if not choices:
                return None
            player = max(choices, key=lambda p: (key(p), -p.salary))
            picks[slot.name] = player
            used.add(player.name)
            salary += player.salary
        return picks

    def _improve_by_swaps(self, picks):
        """Swap one player at a time while any swap raises the score."""
        picks = dict(picks)
        improved = True
        while improved:
            improved = False
            salary = sum(p.salary for p in picks.values())
            used = {p.name for p in picks.values()}
            for slot, candidates in self.slots:
                current = picks[slot.name]
                for player in candidates:
                    if player.name in used:
                        continue
                    if salary - current.salary + player.salary \
                            > self.contest.salary_cap:
                        continue
                    if self.rate(player) > self.rate(current) + _EPSILON:
                        picks[slot.name] = player
                        improved = True
                        break
                if improved:
                    break
        return picks
