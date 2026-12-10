from collections import Counter

from ..values import Invalid


def record(frame):
    return {"frame": frame.code, "label": frame.label, "slots": list(frame.slots), "max_open": frame.max_open}


def encode(slots, lifted):
    by_name = set(lifted)
    return sum(1 << index for index, name in enumerate(slots) if name in by_name)


def decode(slots, mask):
    return [name for index, name in enumerate(slots) if mask & (1 << index)]


def compatibility(frame, draft):
    absent = [shaft for shaft in draft["shafts"] if shaft not in frame["slots"]]
    maximum = max(draft["picks"])
    return {"frame": frame["frame"], "draft": draft["draft"], "missing_shafts": absent,
            "extra_shafts": [slot for slot in frame["slots"] if slot not in draft["shafts"]],
            "requested_open": maximum, "frame_max_open": frame["max_open"],
            "ready": not absent and maximum <= frame["max_open"]}


def match(frame, draft):
    if not compatibility(frame, draft)["ready"]:
        raise Invalid("frame cannot meet the shaft or shed budget", 409)


def mechanical(frame, states):
    slots = frame["slots"]
    codes = [encode(slots, lifted) for lifted in states]
    tally = Counter(name for lifted in states for name in lifted)
    uses = {slot: tally[slot] for slot in slots}
    changes = [index for index in range(1, len(codes)) if codes[index - 1] != codes[index]]
    return {"masks": codes, "uses": uses, "switches": len(changes),
            "switch_picks": [index + 1 for index in changes], "peak_open": max(map(len, states), default=0)}


def validate_masks(frame, values):
    maximum = (1 << len(frame["slots"])) - 1
    for value in values:
        if type(value) is not int or not 0 <= value <= maximum:
            raise Invalid("mask touches a slot outside the recorded frame")


def transition_map(frame, sequence):
    slots = frame["slots"]
    steps = []
    prior = 0
    for number, mask in enumerate(sequence, 1):
        raised = mask & ~prior
        lowered = prior & ~mask
        if raised or lowered:
            steps.append({"pick": number, "from_mask": prior, "to_mask": mask,
                          "raised": decode(slots, raised), "lowered": decode(slots, lowered)})
        prior = mask
    return steps


def capacities(frame, masks):
    expected = frame["max_open"]
    hits = []
    for position, mask in enumerate(masks, 1):
        active = mask.bit_count()
        if active > expected:
            hits.append({"pick": position, "raised": decode(frame["slots"], mask), "excess": active - expected})
    return hits


def compare_order(first, second):
    old = {slot: index for index, slot in enumerate(first["slots"])}
    new = {slot: index for index, slot in enumerate(second["slots"])}
    return [{"shaft": name, "from_bit": old.get(name), "to_bit": new.get(name)}
            for name in sorted(old.keys() | new.keys())]


def cycle_motion(plate, masks):
    previous = masks[-1] if masks else 0
    loads = Counter()
    nonzero = 0
    for current in masks:
        changed = current ^ previous
        nonzero += changed != 0
        loads.update(decode(plate["slots"], changed))
        previous = current
    return {"transition_picks": nonzero, "touched_slots": [{"shaft": name, "movements": loads[name]}
                                                          for name in plate["slots"]]}
