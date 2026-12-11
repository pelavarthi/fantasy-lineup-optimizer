import pytest

from fantasy import Lineup, Player, Position, Slate


def player(name, position, salary=5000, points=10.0, team="KC"):
    return Player(
        name=name, position=position, team=team,
        salary=salary, projected_points=points,
    )


def full_pool():
    return [
        player("Qb One", "QB", 7000, 22.0),
        player("Rb One", "RB", 6500, 18.0),
        player("Rb Two", "RB", 5500, 14.0),
        player("Rb Three", "RB", 4500, 11.0),
        player("Wr One", "WR", 6800, 19.0),
        player("Wr Two", "WR", 5200, 13.0),
        player("Wr Three", "WR", 4200, 10.0),
        player("Te One", "TE", 4800, 12.0),
        player("Dst One", "DST", 3000, 8.0),
    ]


def test_player_normalizes_fields():
    p = player("  Patrick Mahomes ", "qb", team=" kc ")
    assert p.name == "Patrick Mahomes"
    assert p.position is Position.QB
    assert p.team == "KC"
    assert p.value == pytest.approx(2.0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": " "},
        {"team": ""},
        {"salary": 0},
        {"salary": -100},
        {"salary": 5000.5},
        {"points": -1.0},
        {"points": float("nan")},
    ],
)
def test_player_rejects_bad_fields(kwargs):
    base = {"name": "A", "position": "QB", "salary": 5000, "points": 10.0}
    base.update(kwargs)
    with pytest.raises(ValueError):
        player(**base)


def test_slate_groups_and_flex_pool():
    slate = Slate(full_pool())
    assert len(slate) == 9
    assert len(slate.by_position("RB")) == 3
    # FLEX pool is every RB, WR, and TE.
    assert len(slate.for_slot("FLEX")) == 7
    slate.validate()


def test_slate_rejects_duplicates_and_short_pool():
    with pytest.raises(ValueError, match="duplicate"):
        Slate([player("Same", "QB"), player("same", "RB")])
    short = Slate([p for p in full_pool() if p.position is not Position.DST])
    assert any("DST" in problem for problem in short.problems())
    with pytest.raises(ValueError):
        short.validate()


def valid_lineup():
    pool = {p.name: p for p in full_pool()}
    return Lineup.build({
        "QB": pool["Qb One"],
        "RB1": pool["Rb One"],
        "RB2": pool["Rb Two"],
        "WR1": pool["Wr One"],
        "WR2": pool["Wr Two"],
        "WR3": pool["Wr Three"],
        "TE": pool["Te One"],
        "FLEX": pool["Rb Three"],
        "DST": pool["Dst One"],
    })


def test_valid_lineup_totals():
    lineup = valid_lineup()
    lineup.validate()
    assert lineup.salary == 47_500
    assert lineup.remaining_salary == 2_500
    assert lineup.projected_points == pytest.approx(127.0)
    assert [name for name, _ in lineup.assignments][0] == "QB"


def test_lineup_flags_over_cap_wrong_slot_and_repeat():
    pool = full_pool()
    picks = {name: p for name, p in valid_lineup().assignments}
    picks["QB"] = player("Pricey Qb", "QB", 20_000, 30.0)
    assert any("over the" in p for p in Lineup.build(picks).problems())

    picks = {name: p for name, p in valid_lineup().assignments}
    picks["FLEX"] = pool[0]  # a QB cannot flex, and he is already in
    problems = Lineup.build(picks).problems()
    assert any("cannot fill FLEX" in p for p in problems)
    assert any("more than once" in p for p in problems)


def test_lineup_flags_empty_slot():
    picks = {name: p for name, p in valid_lineup().assignments}
    del picks["TE"]
    lineup = Lineup.build(picks)
    assert not lineup.is_valid()
    assert "TE slot is empty" in lineup.problems()
    with pytest.raises(ValueError):
        Lineup.build({"K": pool_player()})


def pool_player():
    return player("Kicker", "DST")
