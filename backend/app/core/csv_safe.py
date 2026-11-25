"""CSV files that are safe to open in Excel (25 Nov 2026 security review).

Excel treats a cell starting with = + - @ (or a tab or carriage return) as a formula, so text someone typed, such as
a timesheet description "=HYPERLINK(...)", would run when HR opens the export. Such text gets an apostrophe in front:
Excel shows it as plain text. Numbers, including negative ones like -1.5, are left as they are.
"""

import csv
import re
from typing import Any

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
PLAIN_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?$")


def safe_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_START) and not PLAIN_NUMBER.match(value):
        return "'" + value
    return value


class SafeWriter:
    def __init__(self, out, **kwargs):
        self._w = csv.writer(out, **kwargs)

    def writerow(self, row):
        return self._w.writerow([safe_cell(v) for v in row])

    def writerows(self, rows):
        for row in rows:
            self.writerow(row)


def writer(out, **kwargs) -> SafeWriter:
    """Use instead of csv.writer for every file people download."""
    return SafeWriter(out, **kwargs)


__all__ = ["safe_cell", "writer"]
