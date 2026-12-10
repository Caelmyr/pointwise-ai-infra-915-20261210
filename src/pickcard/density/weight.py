from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from ..values import exact


@dataclass
class InkCount:
    dark: int = 0
    light: int = 0
    masked: int = 0
    conflict: int = 0

    def absorb(self, row):
        status = row["status"]
        if status == "conflict":
            self.conflict += 1
        elif status == "masked":
            self.masked += 1
        elif row["ink"] == 0:
            self.light += 1
        else:
            self.dark += 1

    def announce(self):
        count = self.dark + self.light
        return {"dark": self.dark, "light": self.light, "count": count, "masked": self.masked,
                "conflict": self.conflict, "fraction": exact(self.dark, count) if count else None}


def collect(rows):
    per_cell = defaultdict(InkCount)
    for row in rows:
        per_cell[row["pick"], row["shaft"]].absorb(row)
    return per_cell


def status(count):
    if count.dark + count.light:
        return "measured"
    if count.conflict or count.masked:
        return "unresolved"
    return "missing"


def exported(book, rows):
    per_cell = collect(rows)
    return [{"pick": pick, "shaft": shaft, "status": status(per_cell[pick, shaft]),
             **per_cell[pick, shaft].announce()} for pick in range(1, len(book["picks"]) + 1)
            for shaft in book["shafts"]]


def occupancy(cells):
    observed = [Fraction(row["fraction"]["num"], row["fraction"]["den"])
                for row in cells if row["fraction"] is not None]
    total_dark = sum(row["dark"] for row in cells)
    total_count = sum(row["count"] for row in cells)
    return {"observed_cells": len(observed), "empty_cells": len(cells) - len(observed),
            "patch_occupancy": exact(total_dark, total_count) if total_count else None,
            "cell_occupancy": exact(sum(observed, Fraction())) if observed else None,
            "patches_seen": total_count, "dark_patches": total_dark}


def marginal(cells, dimension):
    grouped = defaultdict(list)
    for row in cells:
        grouped[row[dimension]].append(row)
    return [{dimension: dimension_key, **occupancy(entries)} for dimension_key, entries in grouped.items()]


def cell_delta(left, right):
    for a, b in zip(left, right):
        first, second = a["fraction"], b["fraction"]
        if first is None or second is None:
            value = None
        else:
            value = exact(Fraction(second["num"], second["den"]) - Fraction(first["num"], first["den"]))
        yield {"pick": a["pick"], "shaft": a["shaft"], "before": first, "after": second, "delta": value}


def measured_spans(cells, shafts):
    spans = {shaft: [] for shaft in shafts}
    for row in cells:
        column = spans[row["shaft"]]
        value = row["status"]
        if column and column[-1]["status"] == value:
            column[-1]["last_pick"] = row["pick"]
        else:
            column.append({"status": value, "first_pick": row["pick"], "last_pick": row["pick"]})
    return [{"shaft": shaft, "spans": rows} for shaft, rows in spans.items()]


def supported_limits(cells):
    limited = [row for row in cells if row["count"]]
    if not limited:
        return {"lowest": None, "highest": None}
    ratios = [(Fraction(row["dark"], row["count"]), row) for row in limited]
    extremes = []
    for extreme in (min, max):
        score = extreme(value for value, _ in ratios)
        points = [{"pick": row["pick"], "shaft": row["shaft"]} for value, row in ratios if value == score]
        extremes.append({"occupancy": exact(score), "cells": points})
    return {"lowest": extremes[0], "highest": extremes[1]}
