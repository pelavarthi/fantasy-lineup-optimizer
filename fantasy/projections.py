"""Load a player pool from CSV and build a slate from it.

Projection sources all end up as the same five columns -- name, position,
team, salary, projected points -- so the optimizer never cares where the
numbers came from. Real exports are messy, so the loader accepts the common
header spellings, salaries like "$7,000", and extra columns it ignores.
Projected ownership is an optional sixth column ("25%", "25", and "0.25"
all mean a quarter of the field); without it ownership stays 0. Every bad
row is reported with its line number instead of failing later inside the
optimizer.
"""

import csv
import io
from pathlib import Path

from .contest import CLASSIC, Position
from .models import Player, Slate


class ProjectionError(ValueError):
    """A CSV row or header that cannot become a player."""


# Header spellings seen in real exports, mapped to the field they fill.
_HEADER_ALIASES = {
    "name": "name",
    "player": "name",
    "player name": "name",
    "position": "position",
    "pos": "position",
    "team": "team",
    "salary": "salary",
    "projected_points": "projected_points",
    "projected points": "projected_points",
    "projection": "projected_points",
    "proj_points": "projected_points",
    "proj points": "projected_points",
    "points": "projected_points",
    "ownership": "projected_ownership",
    "projected ownership": "projected_ownership",
    "proj ownership": "projected_ownership",
    "proj_ownership": "projected_ownership",
    "own%": "projected_ownership",
    "ownership %": "projected_ownership",
}

_REQUIRED = ("name", "position", "team", "salary", "projected_points")

# Defenses are spelled a few ways; FLEX is deliberately absent because it
# is a slot, not a position a player can have.
_POSITION_ALIASES = {"D/ST": Position.DST, "DEF": Position.DST, "DST": Position.DST}


def parse_players_csv(text):
    """Parse CSV text into a list of Players, in file order."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    fields = _map_headers(reader.fieldnames)
    players = []
    seen = {}  # lowercased name -> line it first appeared on
    for row in reader:
        if _is_blank(row):
            continue
        line = reader.line_num
        player = _parse_row(row, fields, line)
        key = player.name.lower()
        if key in seen:
            raise ProjectionError(
                f"line {line}: duplicate player {player.name!r} "
                f"(first seen on line {seen[key]})"
            )
        seen[key] = line
        players.append(player)
    if not players:
        raise ProjectionError("no player rows found")
    return players


def load_players_csv(path):
    """Read a CSV file into a list of Players."""
    return parse_players_csv(Path(path).read_text(encoding="utf-8-sig"))


def build_slate(players, contest=CLASSIC, validate=True):
    """Build a Slate from players, checking it can fill a lineup."""
    slate = Slate(players, contest=contest)
    if validate:
        slate.validate()
    return slate


def load_slate_csv(path, contest=CLASSIC, validate=True):
    """Load a CSV file straight into a validated Slate."""
    return build_slate(load_players_csv(path), contest=contest, validate=validate)


def _map_headers(fieldnames):
    if not fieldnames:
        raise ProjectionError("missing header row")
    fields = {}
    for header in fieldnames:
        field = _HEADER_ALIASES.get((header or "").strip().lower())
        if field is None:
            continue  # extra columns (opponent, game time, ...) are fine
        if field in fields:
            raise ProjectionError(f"duplicate column for {field}: {header!r}")
        fields[field] = header
    missing = [field for field in _REQUIRED if field not in fields]
    if missing:
        raise ProjectionError(
            "missing required column(s): " + ", ".join(missing)
        )
    return fields


def _is_blank(row):
    return all(value is None or not str(value).strip() for value in row.values())


def _parse_row(row, fields, line):
    values = {field: (row[header] or "").strip() for field, header in fields.items()}
    try:
        return Player(
            name=values["name"],
            position=_parse_position(values["position"], line),
            team=values["team"],
            salary=_parse_salary(values["salary"], line),
            projected_points=_parse_points(values["projected_points"], line),
            projected_ownership=_parse_ownership(
                values.get("projected_ownership", ""), line
            ),
        )
    except ProjectionError:
        raise
    except ValueError as error:
        raise ProjectionError(f"line {line}: {error}") from None


def _parse_position(value, line):
    alias = _POSITION_ALIASES.get(value.strip().upper())
    if alias is not None:
        return alias
    try:
        return Position.parse(value)
    except ValueError:
        raise ProjectionError(
            f"line {line}: unknown position {value!r} "
            f"(expected QB, RB, WR, TE, or DST)"
        ) from None


def _parse_salary(value, line):
    cleaned = value.replace("$", "").replace(",", "").strip()
    try:
        salary = float(cleaned)
    except ValueError:
        raise ProjectionError(f"line {line}: bad salary {value!r}") from None
    if salary != int(salary):
        raise ProjectionError(
            f"line {line}: salary must be a whole dollar amount, got {value!r}"
        )
    return int(salary)


def _parse_points(value, line):
    try:
        return float(value)
    except ValueError:
        raise ProjectionError(
            f"line {line}: bad projected points {value!r}"
        ) from None


def _parse_ownership(value, line):
    # Exports spell ownership three ways: "25%", "25", and "0.25".
    # A bare number above 1 can only be a percent, so all three land
    # on the same fraction. A blank cell means no estimate, not 0%
    # of the field being certain -- either way the player is unowned
    # as far as the optimizer can tell, so it reads as 0.
    cleaned = value.strip()
    if not cleaned:
        return 0.0
    percent = cleaned.endswith("%")
    if percent:
        cleaned = cleaned[:-1].strip()
    try:
        ownership = float(cleaned)
    except ValueError:
        raise ProjectionError(
            f"line {line}: bad projected ownership {value!r}"
        ) from None
    if percent or ownership > 1:
        ownership /= 100
    return ownership
