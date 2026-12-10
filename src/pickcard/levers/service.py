from ..draftbook.service import draft
from ..values import Invalid, fields, integer, required, sequence
from .contracts import Frame, frame_key, proposed
from .harness import compatibility, decode, encode, match, mechanical, record, validate_masks


def install(state, raw):
    value = Frame.read(raw)
    data = record(value)
    old = state["frames"].get(value.code)
    if old is not None and old != data:
        raise Invalid("lever frame identifier already describes a different plate", 409)
    state["frames"][value.code] = data
    return data


def frame(state, code):
    return required(state["frames"], code, "frame")


def read(state, raw):
    return frame(state, frame_key(raw))


def fitted(state, raw):
    name, book = proposed(raw)
    return compatibility(frame(state, name), draft(state, book))


def decode_set(state, raw):
    name = frame_key(raw, ("masks",))
    data = frame(state, name)
    codes = sequence(raw.get("masks", []), "masks", 0, 128)
    validate_masks(data, codes)
    lifts = [decode(data["slots"], code) for code in codes]
    return {"frame": name, "picks": lifts, "mechanical": mechanical(data, lifts)}


def frame_index(state, raw):
    fields(raw, (), ("min_open",))
    level = integer(raw.get("min_open", 1), "min_open", 1, 16)
    frames = [row for _, row in sorted(state["frames"].items()) if row["max_open"] >= level]
    return {"frames": frames, "found": len(frames)}


def motion(state, raw):
    from .harness import capacities, transition_map

    name = frame_key(raw, ("masks",))
    plate = frame(state, name)
    masks = sequence(raw.get("masks", []), "masks", 0, 128)
    validate_masks(plate, masks)
    steps = transition_map(plate, masks)
    return {"frame": name, "actions": steps, "over_capacity": capacities(plate, masks),
            "lift_movements": sum(len(row["raised"]) + len(row["lowered"]) for row in steps),
            "closing_movements": masks[-1].bit_count() if masks else 0}


def remap(state, raw):
    from ..values import tag
    from .harness import compare_order

    fields(raw, ("first", "second", "masks"))
    first = frame(state, tag(raw["first"], "first"))
    second = frame(state, tag(raw["second"], "second"))
    masks = sequence(raw["masks"], "masks", 0, 128)
    validate_masks(first, masks)
    rows = [decode(first["slots"], value) for value in masks]
    missing = sorted({shaft for raised in rows for shaft in raised if shaft not in second["slots"]})
    if missing:
        raise Invalid(f"target frame lacks lifted shafts {missing}", 409)
    return {"first": first["frame"], "second": second["frame"], "bits": compare_order(first, second),
            "masks": [encode(second["slots"], raised) for raised in rows]}


def compatible_frames(state, raw):
    from ..draftbook.contracts import key

    book = draft(state, key(raw))
    rows = [compatibility(loom, book) for _, loom in sorted(state["frames"].items())]
    return {"draft": book["draft"], "checked": len(rows), "ready": [row["frame"] for row in rows if row["ready"]],
            "plates": rows}


def repeat_cycle(state, raw):
    from .harness import cycle_motion

    name = frame_key(raw, ("masks", "cycles"))
    plate = frame(state, name)
    masks = sequence(raw.get("masks", []), "masks", 1, 128)
    validate_masks(plate, masks)
    repeat = integer(raw.get("cycles", 1), "cycles", 1, 1000000)
    activity = cycle_motion(plate, masks)
    return {"frame": name, "cycles": repeat, "transition_picks": activity["transition_picks"] * repeat,
            "slot_movements": [dict(row, movements=row["movements"] * repeat) for row in activity["touched_slots"]]}
