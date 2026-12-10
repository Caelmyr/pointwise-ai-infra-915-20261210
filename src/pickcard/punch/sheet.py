from fractions import Fraction
from hashlib import sha256

from ..ledger import canonical
from ..values import Invalid, exact


def ensure_grid(draft, picks):
    sizes = draft["picks"]
    if len(sizes) != len(picks):
        raise Invalid("card needs exactly one entry per draft pick")
    shafts = draft["shafts"]
    sums = dict.fromkeys(shafts, 0)
    for pick, (lifted, count) in enumerate(zip(picks, sizes), 1):
        if len(lifted) != count:
            raise Invalid(f"pick {pick} fails the shed budget")
        for name in lifted:
            if name not in sums:
                raise Invalid(f"shaft {name} is outside this draft")
            sums[name] += 1
    if [sums[name] for name in shafts] != draft["lifts"]:
        raise Invalid("card fails the shaft lift budget")
    return [[shaft for shaft in shafts if shaft in raised] for raised in picks]


def distance(pattern, cells):
    total = Fraction(0)
    known = 0
    hard_mismatches = []
    for row in cells:
        measured = row["fraction"]
        if measured is None:
            continue
        number, shaft = row["pick"], row["shaft"]
        raised = shaft in pattern[number - 1]
        ratio = Fraction(measured["num"], measured["den"])
        difference = abs(raised - ratio)
        total += difference
        known += 1
        if ratio in (0, 1) and difference:
            hard_mismatches.append({"pick": number, "shaft": shaft, "expected": int(ratio)})
    return {"abs_error": exact(total), "measured_cells": known, "unknown_cells": len(cells) - known,
            "fixed_disagreements": hard_mismatches}


def signature(sheet):
    return sha256(canonical(sheet)).hexdigest()


def rows(card):
    return [{"pick": index, "lift": lifted, "mask": mask}
            for index, (lifted, mask) in enumerate(zip(card["pattern"], card["mechanical"]["masks"]), 1)]


def open_spans(pattern, shafts):
    spans = []
    for shaft in shafts:
        start = None
        for pick, row in enumerate(pattern + [[]], 1):
            if shaft in row:
                if start is None:
                    start = pick
            elif start is not None:
                spans.append({"shaft": shaft, "first": start, "last": pick - 1, "length": pick - start})
                start = None
    return spans


def each_pick_quality(pattern, cells):
    grouped = [[] for _ in pattern]
    for row in cells:
        lift = row["shaft"] in pattern[row["pick"] - 1]
        fraction = row["fraction"]
        error = None if fraction is None else exact(abs(lift - Fraction(fraction["num"], fraction["den"])))
        grouped[row["pick"] - 1].append({"shaft": row["shaft"], "raised": lift,
                                        "observed": fraction, "error": error})
    return [{"pick": index, "cells": data, "unknown": sum(row["error"] is None for row in data)}
            for index, data in enumerate(grouped, 1)]
