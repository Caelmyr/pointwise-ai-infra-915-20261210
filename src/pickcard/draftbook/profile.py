from collections import Counter

from ..values import Invalid, exact


def document(draft):
    return {"draft": draft.code, "title": draft.title, "shafts": list(draft.shafts),
            "picks": list(draft.picks), "lifts": list(draft.lifts),
            "error_limit": exact(draft.error_limit)}


def cells(draft):
    for pick in range(1, len(draft["picks"]) + 1):
        for shaft in draft["shafts"]:
            yield pick, shaft


def groove(draft, pick, shaft):
    if not 1 <= pick <= len(draft["picks"]):
        raise Invalid(f"pick {pick} is outside this draft")
    if shaft not in draft["shafts"]:
        raise Invalid(f"shaft {shaft} is outside this draft")


def work_summary(draft):
    lengths = Counter(draft["picks"])
    count = len(draft["picks"])
    shafts = draft["shafts"]
    return {"draft": draft["draft"], "positions": len(shafts) * count, "total_lifts": sum(draft["lifts"]),
            "picks": count, "shaft_use": [{"shaft": name, "lifts": planned, "idle": count - planned}
                                           for name, planned in zip(shafts, draft["lifts"])],
            "sheds": [{"lifts": width, "picks": freq} for width, freq in sorted(lengths.items())]}


def load_blocks(draft):
    blocks = []
    for pick, count in enumerate(draft["picks"], 1):
        if blocks and blocks[-1]["lifts"] == count:
            blocks[-1]["last_pick"] = pick
        else:
            blocks.append({"first_pick": pick, "last_pick": pick, "lifts": count})
    return blocks


def mirrored_profile(draft):
    columns = list(zip(draft["shafts"], draft["lifts"]))
    return [{"shaft": left[0], "opposite": right[0], "budget_delta": left[1] - right[1]}
            for left, right in zip(columns, reversed(columns))]


def shaft_windows(picks, names):
    windows = []
    for shaft, quota in zip(names, picks["lifts"]):
        forced = [i for i, size in enumerate(picks["picks"], 1) if size == len(names)]
        can_open = [i for i, size in enumerate(picks["picks"], 1) if 0 < size < len(names)]
        windows.append({"shaft": shaft, "quota": quota, "full_shed_picks": forced,
                        "possible_picks": can_open, "discretionary_lifts": quota - len(forced),
                        "range_possible": len(forced) <= quota <= len(forced) + len(can_open)})
    return windows


def changes(left, right):
    bands = []
    for index in range(max(len(left["picks"]), len(right["picks"]))):
        low = left["picks"][index] if index < len(left["picks"]) else None
        high = right["picks"][index] if index < len(right["picks"]) else None
        if low != high:
            bands.append({"pick": index + 1, "before": low, "after": high})
    old = dict(zip(left["shafts"], left["lifts"]))
    new = dict(zip(right["shafts"], right["lifts"]))
    shafts = [{"shaft": shaft, "before": old.get(shaft), "after": new.get(shaft)}
              for shaft in sorted(old.keys() | new.keys()) if old.get(shaft) != new.get(shaft)]
    return {"pick_changes": bands, "shaft_changes": shafts,
            "error_limit_changed": left["error_limit"] != right["error_limit"]}


def shed_intervals(row, maximum):
    before = 0
    runs = []
    for number, width in enumerate(row["picks"], 1):
        if width > maximum:
            if before == 0:
                before = number
        elif before:
            runs.append({"start": before, "stop": number - 1})
            before = 0
    if before:
        runs.append({"start": before, "stop": len(row["picks"])})
    return runs
