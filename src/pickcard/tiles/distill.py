from collections import Counter, defaultdict


def events(rows):
    return sorted(rows, key=lambda row: (row["pick"], row["shaft"], row["patch"], row["event"]))


def physical_cells(rows):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row["pick"], row["shaft"], row["patch"]].append(row)
    resolved = []
    for (pick, shaft, patch), batch in sorted(buckets.items()):
        usable = [row for row in batch if row["usable"]]
        values = {row["ink"] for row in usable}
        status = "resolved" if len(values) == 1 else "conflict" if values else "masked"
        resolved.append({"pick": pick, "shaft": shaft, "patch": patch,
                         "ink": next(iter(values)) if status == "resolved" else None, "status": status,
                         "sources": sorted(row["event"] for row in usable), "masked": len(batch) - len(usable)})
    return resolved


def study(rows):
    counts = Counter(row["status"] for row in rows)
    return {"patches": len(rows), "resolved": counts["resolved"], "conflict": counts["conflict"],
            "masked": counts["masked"], "masked_events": sum(row["masked"] for row in rows)}


def ink_ranges(rows):
    group = defaultdict(Counter)
    for row in rows:
        group[row["pick"], row["shaft"]][row["status"]] += 1
    return [{"pick": pick, "shaft": shaft, "total": sum(tally.values()),
             "resolved": tally["resolved"], "conflict": tally["conflict"], "masked": tally["masked"]}
            for (pick, shaft), tally in sorted(group.items())]


def rescans(resolutions):
    work = [row for row in resolutions if row["status"] != "resolved"]
    work.sort(key=lambda row: (row["status"], row["pick"], row["shaft"], row["patch"]))
    return [{"pick": row["pick"], "shaft": row["shaft"], "patch": row["patch"], "cause": row["status"],
             "usable_events": row["sources"], "masked_readings": row["masked"]} for row in work]


def attempt_histogram(rows):
    physical = defaultdict(Counter)
    for row in rows:
        physical[row["pick"], row["shaft"], row["patch"]][row["usable"]] += 1
    histogram = Counter(sum(attempts.values()) for attempts in physical.values())
    return {"patches": len(physical), "revisited": sum(total > 1 for total in map(lambda c: sum(c.values()), physical.values())),
            "read_counts": [{"events": n, "patches": size} for n, size in sorted(histogram.items())],
            "no_usable": sum(not attempts[True] for attempts in physical.values())}


def disagreements(rows):
    grouped = defaultdict(lambda: {0: [], 1: []})
    for row in rows:
        if row["usable"]:
            grouped[row["pick"], row["shaft"], row["patch"]][row["ink"]].append(row["event"])
    result = []
    for (pick, shaft, patch), marks in sorted(grouped.items()):
        if marks[0] and marks[1]:
            result.append({"pick": pick, "shaft": shaft, "patch": patch,
                           "light_events": sorted(marks[0]), "dark_events": sorted(marks[1])})
    return result
