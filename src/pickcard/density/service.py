from ..draftbook.service import draft
from ..tiles.service import evidence
from ..values import Invalid
from .contracts import Ask, bounds, runs
from .weight import exported, marginal, occupancy


def proportions(state, book, run):
    row = draft(state, book)
    return exported(row, evidence(state, book, run))


def report(state, raw):
    ask = Ask.read(raw)
    rows = proportions(state, ask.draft, ask.run)
    output = {"draft": ask.draft, "run": ask.run, "overview": occupancy(rows),
              "per_pick": marginal(rows, "pick"), "per_shaft": marginal(rows, "shaft")}
    if ask.detail:
        output["cells"] = rows
    return output


def window(state, raw):
    ask, start, stop = bounds(raw)
    book = draft(state, ask.draft)
    if stop > len(book["picks"]):
        raise Invalid("window extends past the final pick")
    rows = [row for row in proportions(state, ask.draft, ask.run) if start <= row["pick"] <= stop]
    return {"draft": ask.draft, "run": ask.run, "first_pick": start, "last_pick": stop,
            "overview": occupancy(rows), "per_shaft": marginal(rows, "shaft"), "cells": rows}


def compare(state, raw):
    book, source_runs = runs(raw)
    draft(state, book)
    return {"draft": book, "runs": [report(state, {"draft": book, "run": name}) for name in source_runs]}


def shortages(state, raw):
    ask = Ask.read(raw)
    rows = proportions(state, ask.draft, ask.run)
    gaps = [row for row in rows if row["fraction"] is None]
    ambiguous = [row for row in rows if row["conflict"]]
    return {"draft": ask.draft, "run": ask.run, "unmeasured": gaps, "conflicted": ambiguous,
            "supported": len(rows) - len(gaps), "grid_size": len(rows)}


def compare_cells(state, raw):
    from ..values import fields, tag
    from .weight import cell_delta

    fields(raw, ("draft", "before", "after"))
    book = tag(raw["draft"], "draft")
    before = tag(raw["before"], "before")
    after = tag(raw["after"], "after")
    pairs = list(cell_delta(proportions(state, book, before), proportions(state, book, after)))
    return {"draft": book, "before": before, "after": after, "cells": pairs,
            "changed": sum(row["delta"] is not None and row["delta"]["num"] != 0 for row in pairs)}


def coverage_map(state, raw):
    from .weight import measured_spans

    ask = Ask.read(raw)
    rows = proportions(state, ask.draft, ask.run)
    columns = draft(state, ask.draft)["shafts"]
    return {"draft": ask.draft, "run": ask.run, "by_shaft": measured_spans(rows, columns)}


def extremes(state, raw):
    from .weight import supported_limits

    ask = Ask.read(raw)
    points = proportions(state, ask.draft, ask.run)
    return {"draft": ask.draft, "run": ask.run, **supported_limits(points)}
