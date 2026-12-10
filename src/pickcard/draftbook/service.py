from ..values import Invalid, fields, integer, required
from .contracts import Draft, key
from .profile import cells, document, groove, load_blocks, mirrored_profile, work_summary


def save(state, raw):
    requested = Draft.read(raw)
    row = document(requested)
    previous = state["drafts"].get(requested.code)
    if previous is not None and previous != row:
        raise Invalid("draft already has a different budget", 409)
    state["drafts"][requested.code] = row
    return row


def draft(state, code):
    return required(state["drafts"], code, "draft")


def view(state, raw):
    return draft(state, key(raw))


def index(state, raw):
    fields(raw, (), ("limit",))
    limit = integer(raw.get("limit", 100), "limit", 1, 500)
    names = sorted(state["drafts"])
    return {"count": len(names), "drafts": [work_summary(draft(state, name)) for name in names[:limit]]}


def targets(state, raw):
    return work_summary(view(state, raw))


def grid(state, raw):
    row = draft(state, key(raw, ("first_pick", "last_pick")))
    high = len(row["picks"])
    first = integer(raw.get("first_pick", 1), "first_pick", 1, high)
    last = integer(raw.get("last_pick", high), "last_pick", first, high)
    return {"draft": row["draft"], "cells": [{"pick": pick, "shaft": shaft} for pick, shaft in cells(row)
                                             if first <= pick <= last], "first_pick": first, "last_pick": last}


def weave_map(state, raw):
    row = view(state, raw)
    return {"draft": row["draft"], "blocks": load_blocks(row), "mirror": mirrored_profile(row)}


def bounded_shafts(state, raw):
    from .profile import shaft_windows

    table = view(state, raw)
    return {"draft": table["draft"], "shaft_windows": shaft_windows(table, table["shafts"])}


def difference(state, raw):
    from ..values import tag
    from .profile import changes

    fields(raw, ("before", "after"))
    a = draft(state, tag(raw["before"], "before"))
    b = draft(state, tag(raw["after"], "after"))
    return {"before": a["draft"], "after": b["draft"], **changes(a, b)}


def workload(state, raw):
    row = draft(state, key(raw, ("capacity",)))
    limit = integer(raw.get("capacity", 1), "capacity", 1, len(row["shafts"]))
    width = row["picks"]
    too_wide = [{"pick": pick, "lifts": value, "excess": value - limit} for pick, value in
                enumerate(width, 1) if value > limit]
    return {"draft": row["draft"], "capacity": limit, "exceeds": too_wide,
            "rest_picks": [number for number, value in enumerate(width, 1) if value == 0]}


def load_intervals(state, raw):
    from .profile import shed_intervals

    row = draft(state, key(raw, ("capacity",)))
    capacity = integer(raw.get("capacity", 1), "capacity", 0, len(row["shafts"]))
    spans = shed_intervals(row, capacity)
    return {"draft": row["draft"], "capacity": capacity, "intervals": spans,
            "picks_above": sum(span["stop"] - span["start"] + 1 for span in spans)}
