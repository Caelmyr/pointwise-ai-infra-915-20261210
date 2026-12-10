from ..punch.service import card, punched_rows
from ..values import Invalid, fields, required, tag
from .board import brief, collect_by_frame, complete, issue
from .contracts import JobOrder, dispatch_filter, job_key


def start(state, raw):
    order = JobOrder.read(raw)
    earlier = state["jobs"].get(order.job)
    if earlier is not None:
        if any(earlier.get(key) != value for key, value in order.export().items()):
            raise Invalid("job identifier already refers to another dispatch", 409)
        return earlier
    stored = issue(order, card(state, order.card))
    state["jobs"][order.job] = stored
    return stored


def job(state, code):
    return required(state["jobs"], code, "job")


def view(state, raw):
    return job(state, job_key(raw))


def handoff(state, raw):
    code = job_key(raw, ("from_pick", "rows"))
    current = job(state, code)
    controls = {key: value for key, value in raw.items() if key != "job"}
    sheet = punched_rows(state, {"card": current["card"], **controls})
    return {"job": brief(current), "punches": sheet["picks"], "pick_count": current["pick_count"]}


def queue(state, raw):
    frame, technician, phase = dispatch_filter(raw)
    if phase and phase not in ("waiting", "complete"):
        raise Invalid("phase must be waiting or complete")
    jobs = [row for _, row in sorted(state["jobs"].items()) if (frame is None or frame == row["frame"])
            and (technician is None or technician == row["technician"]) and (phase is None or phase == row["phase"])]
    return {"jobs": len(jobs), "by_frame": collect_by_frame(jobs)}


def card_jobs(state, raw):
    fields(raw, ("card",))
    code = tag(raw["card"], "card")
    card(state, code)
    return {"card": code, "jobs": [brief(job) for _, job in sorted(state["jobs"].items()) if job["card"] == code]}


def verify_link(state, raw):
    from .board import audit_chain

    record = view(state, raw)
    source = state["cards"].get(record["card"])
    receipt = state["swatches"].get(record["receipt"]) if record["receipt"] else None
    return audit_chain(record, source, receipt)


def shift_sheet(state, raw):
    from .board import allocate_queue

    fields(raw, (), ("frame",))
    name = tag(raw["frame"], "frame") if "frame" in raw else None
    jobs = [row for _, row in sorted(state["jobs"].items()) if name is None or row["frame"] == name]
    codes = {row["card"] for row in jobs if row["phase"] == "waiting"}
    changes = {code: card(state, code)["mechanical"]["switches"] for code in codes}
    sheet = allocate_queue(jobs, changes)
    return {"frame": name, "people": sheet, "waiting_picks": sum(row["waiting_picks"] for row in sheet)}


def draft_jobs(state, raw):
    from ..draftbook.service import draft
    from .board import workgroups

    fields(raw, (), ("draft",))
    code = tag(raw["draft"], "draft") if "draft" in raw else None
    if code is not None:
        draft(state, code)
    jobs = [row for row in state["jobs"].values() if code is None or row["draft"] == code]
    return {"drafts": workgroups(jobs), "job_count": len(jobs)}


def crew_map(state, raw):
    from .board import group_floor

    name, person, phase = dispatch_filter(raw)
    if phase is not None and phase not in ("waiting", "complete"):
        raise Invalid("phase must be waiting or complete")
    rows = [row for _, row in sorted(state["jobs"].items()) if (name is None or row["frame"] == name)
            and (person is None or row["technician"] == person) and (phase is None or row["phase"] == phase)]
    return {"floor": group_floor(rows, state["cards"]), "jobs": len(rows)}
