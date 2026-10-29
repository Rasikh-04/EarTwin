"""Read the `patients` table out of a phpMyAdmin / mysqldump SQL file.

    from dump_reader import read_patients
    rows = read_patients(Path("~/eartwin-private/audimed.sql").expanduser())

Why this exists rather than loading the dump into MariaDB: the file is a one-off
export and a daemon is a lot of ceremony for 80 rows. Why it is a tokenizer rather
than a regex per line: rows contain free text with embedded newlines and quotes, so
a row spans many lines and `\\'` and `''` both occur inside strings.

Only the `patients` table is read. The `users` table in the same file holds password
hashes and nothing here has a reason to look at it, so the reader skips every INSERT
that is not into `patients`.
"""

from __future__ import annotations

import re
from pathlib import Path

TABLE = "patients"

_INSERT = re.compile(r"INSERT INTO `(?P<table>\w+)` \((?P<columns>[^)]*)\) VALUES\s*", re.S)
_STRING = re.compile(r"'((?:[^'\\]|\\.|'')*)'", re.S)
_BARE = re.compile(r"[^,()\s]+")
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "Z": "\x1a", "b": "\b"}


def _unescape(raw: str) -> str:
    out, i = [], 0
    while i < len(raw):
        char = raw[i]
        if char == "\\" and i + 1 < len(raw):
            out.append(_ESCAPES.get(raw[i + 1], raw[i + 1]))
            i += 2
        elif char == "'" and raw[i + 1:i + 2] == "'":
            out.append("'")
            i += 2
        else:
            out.append(char)
            i += 1
    return "".join(out)


def _bare(token: str):
    if token.upper() == "NULL":
        return None
    try:
        return int(token)
    except ValueError:
        try:
            return float(token)
        except ValueError:
            return token


def _parse_tuples(text: str, start: int) -> tuple[list[list], int]:
    """Parse `(v, v), (v, v);` beginning at `start`. Returns the rows and the end offset."""
    rows: list[list] = []
    i = start
    while i < len(text):
        while i < len(text) and text[i] in " \t\r\n,":
            i += 1
        if text[i] == ";":
            return rows, i + 1
        if text[i] != "(":
            raise ValueError(f"expected '(' at offset {i}, found {text[i:i + 20]!r}")
        i += 1
        row: list = []
        while True:
            while text[i] in " \t\r\n":
                i += 1
            if text[i] == "'":
                match = _STRING.match(text, i)
                if match is None:
                    raise ValueError(f"unterminated string at offset {i}")
                row.append(_unescape(match.group(1)))
                i = match.end()
            else:
                match = _BARE.match(text, i)
                row.append(_bare(match.group(0)))
                i = match.end()
            while text[i] in " \t\r\n":
                i += 1
            if text[i] == ",":
                i += 1
            elif text[i] == ")":
                i += 1
                break
            else:
                raise ValueError(f"unexpected {text[i]!r} at offset {i}")
        rows.append(row)
    raise ValueError("INSERT statement never terminated")


def parse_inserts(text: str, table: str = TABLE) -> list[dict]:
    """Every row inserted into `table`, as column-name dicts, in file order."""
    rows: list[dict] = []
    position = 0
    while (match := _INSERT.search(text, position)) is not None:
        values, position = _parse_tuples(text, match.end())
        if match.group("table") != table:
            continue
        columns = [name.strip().strip("`") for name in match.group("columns").split(",")]
        for values_row in values:
            if len(values_row) != len(columns):
                raise ValueError(
                    f"row has {len(values_row)} values for {len(columns)} columns"
                )
            rows.append(dict(zip(columns, values_row)))
    return rows


def read_patients(path: Path) -> list[dict]:
    return parse_inserts(path.expanduser().read_text(encoding="utf-8"))
