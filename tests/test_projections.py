import pytest

from fantasy import Position
from fantasy.projections import (
    ProjectionError,
    build_slate,
    load_slate_csv,
    parse_players_csv,
)

HEADER = "name,position,team,salary,projected_points"

POOL = f"""{HEADER}
Qb One,QB,KC,7000,22.5
Rb One,RB,KC,6500,18.0
Rb Two,RB,BUF,5500,14.0
Rb Three,RB,BUF,4500,11.0
Wr One,WR,MIA,6800,19.0
Wr Two,WR,MIA,5200,13.0
Wr Three,WR,NYJ,4200,10.0
Te One,TE,KC,4800,12.0
Dst One,DST,SF,3000,8.0
"""


def test_parses_pool_in_order():
    players = parse_players_csv(POOL)
    assert len(players) == 9
    assert players[0].name == "Qb One"
    assert players[0].position is Position.QB
    assert players[0].salary == 7000
    assert players[0].projected_points == pytest.approx(22.5)


def test_build_slate_from_pool_validates():
    slate = build_slate(parse_players_csv(POOL))
    assert len(slate) == 9
    assert len(slate.for_slot("FLEX")) == 7


def test_accepts_export_spellings_and_extra_columns():
    text = (
        "Player,Pos,Team,Salary,Projection,Opponent\n"
        '"Mahomes, Patrick",qb,kc,"$7,500",24.1,BUF\n'
        "Chiefs,D/ST,KC,3200,9.0,BUF\n"
    )
    players = parse_players_csv(text)
    assert players[0].name == "Mahomes, Patrick"
    assert players[0].team == "KC"
    assert players[0].salary == 7500
    assert players[1].position is Position.DST


def test_blank_lines_are_skipped():
    players = parse_players_csv(f"{HEADER}\n\nQb One,QB,KC,7000,22.0\n\n")
    assert len(players) == 1


def test_missing_column_names_the_field():
    with pytest.raises(ProjectionError, match="salary"):
        parse_players_csv("name,position,team,projected_points\nA,QB,KC,10\n")


def test_duplicate_column_is_rejected():
    with pytest.raises(ProjectionError, match="duplicate column"):
        parse_players_csv(f"{HEADER},points\nA,QB,KC,7000,10,10\n")


@pytest.mark.parametrize(
    "row,match",
    [
        ("A,FLEX,KC,7000,10", "unknown position"),
        ("A,K,KC,7000,10", "unknown position"),
        ("A,QB,KC,cheap,10", "bad salary"),
        ("A,QB,KC,7000.50,10", "whole dollar"),
        ("A,QB,KC,-7000,10", "salary must be positive"),
        ("A,QB,KC,7000,many", "bad projected points"),
        ("A,QB,KC,7000,-3", "projected points"),
        (",QB,KC,7000,10", "name must not be empty"),
        ("A,QB,,7000,10", "team must not be empty"),
    ],
)
def test_bad_rows_report_their_line(row, match):
    with pytest.raises(ProjectionError, match=f"line 2:.*{match}"):
        parse_players_csv(f"{HEADER}\n{row}\n")


def test_duplicate_player_names_both_lines():
    text = f"{HEADER}\nSame Name,QB,KC,7000,10\nsame name,RB,BUF,5000,9\n"
    with pytest.raises(ProjectionError, match="line 3: duplicate.*line 2"):
        parse_players_csv(text)


def test_empty_csv_is_rejected():
    with pytest.raises(ProjectionError, match="missing header"):
        parse_players_csv("")
    with pytest.raises(ProjectionError, match="no player rows"):
        parse_players_csv(f"{HEADER}\n")


def test_short_pool_fails_slate_validation():
    players = parse_players_csv(f"{HEADER}\nQb One,QB,KC,7000,22.0\n")
    with pytest.raises(ValueError, match="cannot fill a lineup"):
        build_slate(players)
    # Opting out still gives a slate to inspect.
    assert len(build_slate(players, validate=False)) == 1


def test_load_slate_csv_from_file(tmp_path):
    path = tmp_path / "pool.csv"
    path.write_text(POOL, encoding="utf-8")
    slate = load_slate_csv(path)
    assert len(slate.by_position("WR")) == 3
