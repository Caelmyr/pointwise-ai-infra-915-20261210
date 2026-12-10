from ..density.service import proportions
from ..draftbook.service import draft
from ..levers.service import frame, match, mechanical
from ..values import Invalid, fields, integer, required, tag
from .contracts import PunchOrder, card_key
from .sheet import distance, ensure_grid, open_spans, rows, signature


def prepare(state, raw):
    order = PunchOrder.read(raw)
    book = draft(state, order.draft)
    machine = frame(state, order.frame)
    match(machine, book)
    pattern = ensure_grid(book, order.picks)
    fit = distance(pattern, proportions(state, order.draft, order.run))
    return {"card": order.card, "draft": order.draft, "run": order.run, "frame": order.frame,
            "maker": order.maker, "pattern": pattern, "mechanical": mechanical(machine, pattern), "fit": fit}


def preview(state, raw):
    return prepare(state, raw)


def file(state, raw):
    data = prepare(state, raw)
    card = data["card"]
    result = dict(data, card_sha256=signature({k: v for k, v in data.items() if k != "fit"}))
    prior = state["cards"].get(card)
    if prior is not None:
        if prior["card_sha256"] != result["card_sha256"]:
            raise Invalid("card identity already describes another punch", 409)
        return prior
    state["cards"][card] = result
    return result


def card(state, key):
    return required(state["cards"], key, "card")


def view(state, raw):
    return card(state, card_key(raw))


def punched_rows(state, raw):
    code = card_key(raw, ("from_pick", "rows"))
    punch = card(state, code)
    start = integer(raw.get("from_pick", 1), "from_pick", 1, len(punch["pattern"]))
    count = integer(raw.get("rows", len(punch["pattern"])), "rows", 1, 128)
    return {"card": code, "frame": punch["frame"], "card_sha256": punch["card_sha256"],
            "picks": rows(punch)[start - 1:start - 1 + count]}


def dwell(state, raw):
    punch = view(state, raw)
    row = draft(state, punch["draft"])
    spans = open_spans(punch["pattern"], row["shafts"])
    return {"card": punch["card"], "longest_hold": max((span["length"] for span in spans), default=0), "holds": spans}


def index(state, raw):
    fields(raw, (), ("draft", "frame"))
    book = tag(raw["draft"], "draft") if "draft" in raw else None
    loom = tag(raw["frame"], "frame") if "frame" in raw else None
    cards = [entry for _, entry in sorted(state["cards"].items()) if (not book or entry["draft"] == book)
             and (not loom or entry["frame"] == loom)]
    return {"cards": [{key: entry[key] for key in ("card", "draft", "run", "maker", "fit", "card_sha256")}
                      for entry in cards]}


def card_difference(state, raw):
    fields(raw, ("before", "after"))
    before = card(state, tag(raw["before"], "before"))
    after = card(state, tag(raw["after"], "after"))
    if before["draft"] != after["draft"]:
        raise Invalid("cards have different draft grids")
    compared = [{"pick": i, "before": one, "after": two} for i, (one, two) in
                enumerate(zip(before["pattern"], after["pattern"]), 1) if one != two]
    return {"before": before["card"], "after": after["card"], "different_picks": compared,
            "switch_delta": after["mechanical"]["switches"] - before["mechanical"]["switches"]}


def scan_review(state, raw):
    from .sheet import each_pick_quality

    code = card_key(raw, ("run",))
    source = card(state, code)
    comparison = tag(raw.get("run", source["run"]), "run")
    cells = proportions(state, source["draft"], comparison)
    pattern = source["pattern"]
    return {"card": code, "run": comparison, "difference": distance(pattern, cells),
            "details": each_pick_quality(pattern, cells)}
