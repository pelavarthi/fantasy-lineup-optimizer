import pytest

from fantasy import CLASSIC, Position


def test_classic_shape():
    assert CLASSIC.salary_cap == 50_000
    assert CLASSIC.slot_names == (
        "QB", "RB1", "RB2", "WR1", "WR2", "WR3", "TE", "FLEX", "DST",
    )


def test_flex_accepts_rb_wr_te_only():
    flex = CLASSIC.slot("FLEX")
    assert flex.accepts(Position.RB)
    assert flex.accepts("wr")
    assert flex.accepts(Position.TE)
    assert not flex.accepts(Position.QB)
    assert not flex.accepts(Position.DST)


def test_required_counts_ignore_flex():
    counts = CLASSIC.required_counts()
    assert counts[Position.QB] == 1
    assert counts[Position.RB] == 2
    assert counts[Position.WR] == 3
    assert counts[Position.TE] == 1
    assert counts[Position.DST] == 1


def test_unknown_slot_and_position_raise():
    with pytest.raises(ValueError):
        CLASSIC.slot("K")
    with pytest.raises(ValueError):
        Position.parse("K")
