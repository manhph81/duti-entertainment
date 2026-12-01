"""Port progress from docs/port/BASELINE-INVENTORY.md (SPEC P-1).

Usage: python tools/parity/check.py <inventory.md> [--strict]
An item counts as done when its "Parity" cell is ✅ and its "Đích" cell names a target.
--strict exits 1 unless every item is done.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

CELL = re.compile(r"(?<!\\)\|")
ROW_ID = re.compile(r"([A-Z]+)-\d{3}")


def rows(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in CELL.split(line.strip())[1:-1]]
        if len(cells) == 4 and ROW_ID.fullmatch(cells[0]):
            out.append({"id": cells[0], "item": cells[1], "target": cells[2], "status": cells[3]})
    return out


def done(row: dict) -> bool:
    return row["status"] == "✅" and bool(row["target"])


def main(argv: list[str]) -> int:
    path, strict = Path(argv[0]), "--strict" in argv[1:]
    items = rows(path.read_text(encoding="utf-8"))
    if not items:
        print(f"no inventory rows in {path}")
        return 1
    total, ok = Counter(), Counter()
    for r in items:
        group = ROW_ID.fullmatch(r["id"]).group(1)
        total[group] += 1
        ok[group] += done(r)
    for group in total:
        print(f"{group:<4} {ok[group]:>4}/{total[group]:<4}")
    n_ok, n = sum(ok.values()), sum(total.values())
    print(f"parity {n_ok}/{n} ({100 * n_ok // n}%)")
    return 1 if strict and n_ok < n else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
