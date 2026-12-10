from collections import Counter, defaultdict

from ..values import Invalid


def brief(job):
    return {key: job[key] for key in ("job", "card", "frame", "card_sha256", "technician", "phase", "receipt")}


def issue(order, card):
    submission = order.export()
    return {**submission, "frame": card["frame"], "draft": card["draft"], "card_sha256": card["card_sha256"],
            "pick_count": len(card["pattern"]), "phase": "waiting", "receipt": None}


def complete(state, job, receipt):
    if job["phase"] != "waiting":
        raise Invalid("this job is already complete", 409)
    result = {**job, "phase": "complete", "receipt": receipt}
    state["jobs"][job["job"]] = result
    return result


def collect_by_frame(jobs):
    machines = defaultdict(list)
    for job in jobs:
        machines[job["frame"]].append(job)
    boards = []
    for name, rows in sorted(machines.items()):
        phases = Counter(job["phase"] for job in rows)
        boards.append({"frame": name, "waiting": phases["waiting"], "complete": phases["complete"],
                       "waiting_picks": sum(job["pick_count"] for job in rows if job["phase"] == "waiting"),
                       "jobs": [brief(job) for job in rows]})
    return boards


def audit_chain(job, card, swatch):
    comparison = {"card_available": card is not None, "card_identity_matches": False,
                  "receipt_expected": job["phase"] == "complete", "linked_receipt": swatch is not None,
                  "receipt_belongs_to_job": False, "receipt_is_accepted": False}
    if card is not None:
        comparison["card_identity_matches"] = card["card_sha256"] == job["card_sha256"]
    if swatch is not None:
        comparison["receipt_belongs_to_job"] = swatch["job"] == job["job"] and swatch["frame"] == job["frame"]
        comparison["receipt_is_accepted"] = swatch["status"] == "accepted"
    complete = comparison["receipt_expected"]
    okay = comparison["card_identity_matches"] and (
        comparison["receipt_belongs_to_job"] and comparison["receipt_is_accepted"] if complete else swatch is None)
    return {"job": job["job"], "phase": job["phase"], "consistent": okay, **comparison}


def allocate_queue(rows, shaft_moves):
    by_person = defaultdict(lambda: {"jobs": [], "waiting_picks": 0, "lever_changes": 0})
    for entry in rows:
        if entry["phase"] != "waiting":
            continue
        slot = by_person[entry["technician"]]
        slot["jobs"].append(entry["job"])
        slot["waiting_picks"] += entry["pick_count"]
        slot["lever_changes"] += shaft_moves[entry["card"]]
    return [{"technician": name, **values} for name, values in sorted(by_person.items())]


def workgroups(jobs):
    grouped = defaultdict(list)
    for job in jobs:
        grouped[job["draft"]].append(job)
    return [{"draft": code, "signed_jobs": len(rows), "pending": sum(row["phase"] == "waiting" for row in rows),
             "finished_picks": sum(row["pick_count"] for row in rows if row["phase"] == "complete"),
             "pending_picks": sum(row["pick_count"] for row in rows if row["phase"] == "waiting"),
             "plates": sorted({row["frame"] for row in rows})} for code, rows in sorted(grouped.items())]


def group_floor(jobs, cards):
    table = defaultdict(lambda: {"waiting": [], "finished": [], "shed_changes_left": 0, "has_cards": True})
    for job in jobs:
        status = table[job["frame"], job["technician"]]
        name = job["job"]
        card = cards.get(job["card"])
        if card is None:
            status["has_cards"] = False
        if job["phase"] == "waiting":
            status["waiting"].append(name)
            if card is not None:
                status["shed_changes_left"] += card["mechanical"]["switches"]
        else:
            status["finished"].append(name)
    return [{"frame": frame, "technician": crew, **data} for (frame, crew), data in sorted(table.items())]
