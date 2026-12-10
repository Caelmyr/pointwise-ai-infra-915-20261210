from ..draftbook.service import draft, groove
from ..values import Invalid, integer
from .contracts import scan_key, selectors, shipment
from .distill import events, ink_ranges, physical_cells, study


def identity(book, run):
    return f"{book}/{run}"


def register(state, raw):
    book, run, incoming = shipment(raw)
    table = draft(state, book)
    key = identity(book, run)
    row = state["tiles"].get(key, {"events": {}})
    distinct = row["events"].copy()
    added = replayed = blank = 0
    for tile in incoming:
        if tile is None:
            blank += 1
            continue
        groove(table, tile.pick, tile.shaft)
        candidate = tile.export()
        previous = distinct.get(tile.event)
        if previous is None:
            distinct[tile.event] = candidate
            added += 1
        elif previous == candidate:
            replayed += 1
        else:
            raise Invalid(f"event {tile.event} conflicts with its first copy", 409)
    if added:
        state["tiles"][key] = {"events": distinct}
    return {"draft": book, "run": run, "accepted_events": added, "replayed_events": replayed, "padding": blank}


def raw_rows(state, book, run):
    return state["tiles"].get(identity(book, run), {"events": {}})["events"].values()


def evidence(state, book, run):
    return physical_cells(raw_rows(state, book, run))


def trace(state, raw):
    code, run = scan_key(raw, ("pick", "shaft", "limit"))
    pick, shaft = selectors(raw, draft(state, code))
    limit = integer(raw.get("limit", 100), "limit", 1, 12000)
    found = events(row for row in raw_rows(state, code, run) if (pick is None or row["pick"] == pick)
                   and (shaft is None or row["shaft"] == shaft))
    return {"draft": code, "run": run, "events": found[:limit], "matching": len(found)}


def inventory(state, raw):
    code, run = scan_key(raw)
    draft(state, code)
    rows = evidence(state, code, run)
    return {"draft": code, "run": run, "counts": study(rows), "by_cell": ink_ranges(rows)}


def inspection(state, raw):
    code, run = scan_key(raw, ("pick", "shaft"))
    pick, shaft = selectors(raw, draft(state, code))
    rows = [row for row in evidence(state, code, run) if (pick is None or row["pick"] == pick)
            and (shaft is None or row["shaft"] == shaft)]
    return {"draft": code, "run": run, "patches": rows, "counts": study(rows)}


def rescan_sheet(state, raw):
    from .distill import rescans

    code, run = scan_key(raw, ("limit",))
    draft(state, code)
    limit = integer(raw.get("limit", 100), "limit", 1, 12000)
    pending = rescans(evidence(state, code, run))
    return {"draft": code, "run": run, "outstanding": len(pending), "retakes": pending[:limit]}


def scan_work(state, raw):
    from .distill import attempt_histogram

    code, run = scan_key(raw)
    draft(state, code)
    return {"draft": code, "run": run, **attempt_histogram(raw_rows(state, code, run))}


def ingestion_runs(state, raw):
    from ..draftbook.contracts import key

    code = key(raw)
    draft(state, code)
    prefix = code + "/"
    batches = [{"run": key[len(prefix):], "received_events": len(source["events"])}
               for key, source in sorted(state["tiles"].items()) if key.startswith(prefix)]
    return {"draft": code, "batches": batches}


def dispute(state, raw):
    from .distill import disagreements

    code, run = scan_key(raw, ("pick", "shaft"))
    pick, shaft = selectors(raw, draft(state, code))
    selected = (row for row in raw_rows(state, code, run) if (pick is None or pick == row["pick"])
                and (shaft is None or shaft == row["shaft"]))
    cases = disagreements(selected)
    return {"draft": code, "run": run, "conflicts": cases, "count": len(cases)}
