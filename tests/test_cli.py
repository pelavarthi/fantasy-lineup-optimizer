from fantasy.cli import main
from tests.test_evaluation import HISTORICAL_CSV

PLAYERS_CSV = """name,position,team,salary,projected_points,ownership
Chalk Qb,QB,KC,7000,24,60%
Quiet Qb,QB,KC,7000,23,5%
Rb One,RB,KC,5000,15,20%
Rb Two,RB,KC,5000,14,10%
Rb Three,RB,KC,4000,10,5%
Wr One,WR,KC,5000,15,25%
Wr Two,WR,KC,5000,14,15%
Wr Three,WR,KC,5000,13,10%
Te One,TE,KC,4000,11,10%
Dst One,DST,KC,3000,8,10%
"""


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return str(path)


def test_optimize_prints_the_best_lineup(tmp_path, capsys):
    csv_path = write(tmp_path, "players.csv", PLAYERS_CSV)
    assert main(["optimize", csv_path]) == 0
    out = capsys.readouterr().out
    assert "Lineup 1" in out
    assert "Chalk Qb" in out
    assert "salary $43,000" in out
    assert "projected 124.00" in out


def test_optimize_ownership_weight_fades_the_chalk(tmp_path, capsys):
    csv_path = write(tmp_path, "players.csv", PLAYERS_CSV)
    assert main(["optimize", csv_path, "--ownership-weight", "0.5"]) == 0
    out = capsys.readouterr().out
    assert "Quiet Qb" in out
    assert "Chalk Qb" not in out


def test_optimize_builds_many_lineups(tmp_path, capsys):
    csv_path = write(tmp_path, "players.csv", PLAYERS_CSV)
    args = ["optimize", csv_path, "--lineups", "2", "--max-overlap", "8"]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "Lineup 2" in out
    assert "Quiet Qb" in out  # the second lineup swaps the quarterback


def test_optimize_honors_locks(tmp_path, capsys):
    csv_path = write(tmp_path, "players.csv", PLAYERS_CSV)
    assert main(["optimize", csv_path, "--lock", "Quiet Qb"]) == 0
    out = capsys.readouterr().out
    assert "Quiet Qb" in out
    assert "Chalk Qb" not in out


def test_backtest_prints_regret_and_capture(tmp_path, capsys):
    csv_path = write(tmp_path, "week1.csv", HISTORICAL_CSV)
    assert main(["backtest", csv_path]) == 0
    out = capsys.readouterr().out
    assert "week1:" in out
    assert "MAE" in out
    assert "actual 118.00" in out
    assert "hindsight 130.00" in out
    assert "regret 12.00" in out
    assert "capture 90.8%" in out


def test_backtest_averages_multiple_slates(tmp_path, capsys):
    first = write(tmp_path, "week1.csv", HISTORICAL_CSV)
    second = write(tmp_path, "week2.csv", HISTORICAL_CSV)
    assert main(["backtest", first, second]) == 0
    out = capsys.readouterr().out
    assert "average over 2 slates" in out


def test_missing_file_is_an_error_not_a_traceback(tmp_path, capsys):
    assert main(["optimize", str(tmp_path / "nope.csv")]) == 2
    assert "error:" in capsys.readouterr().err


def test_bad_csv_is_an_error_not_a_traceback(tmp_path, capsys):
    csv_path = write(tmp_path, "bad.csv", "name,position\nA,QB\n")
    assert main(["optimize", csv_path]) == 2
    assert "error:" in capsys.readouterr().err
