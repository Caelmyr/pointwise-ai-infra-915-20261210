from ..dispatch.contracts import job_key
from ..dispatch.service import complete, job
from ..levers.service import frame, validate_masks
from ..punch.service import card
from ..values import Invalid, fields, required, tag
from .contracts import Return, receipt_key
from .trace import archive, controller_view, inspection, weave_excerpt


def receive(state, raw):
    report = Return.read(raw)
    content = report.export()
    prior = state["swatches"].get(report.receipt)
    if prior is not None:
        if any(prior.get(key) != value for key, value in content.items()):
            raise Invalid("swatch identifier already has a different trace", 409)
        return prior
    current = job(state, report.job)
    if current["phase"] != "waiting":
        raise Invalid("this job is already complete", 409)
    if report.frame != current["frame"]:
        raise Invalid("trace belongs to a different lever plate", 409)
    hardware = frame(state, current["frame"])
    validate_masks(hardware, report.masks)
    actual = controller_view(hardware, report.masks)
    check = inspection(card(state, current["card"]), actual)
    status = "accepted" if check["shaft_totals_match"] and check["pick_count_match"] else "totals_mismatch"
    outcome = dict(content, actual=actual, inspection=check, status=status, card_sha256=current["card_sha256"])
    state["swatches"][report.receipt] = outcome
    if status == "accepted":
        complete(state, current, report.receipt)
    return outcome


def lookup(state, raw):
    return required(state["swatches"], receipt_key(raw), "swatch")


def by_job(state, raw):
    code = job_key(raw)
    work = job(state, code)
    rows = [row for _, row in sorted(state["swatches"].items()) if row["job"] == code]
    return {"job": code, "phase": work["phase"], "archive": archive(rows), "receipts": rows}


def render_trace(state, raw):
    row = lookup(state, raw)
    loom = frame(state, row["frame"])
    return {"receipt": row["receipt"], "columns": loom["slots"], "rows": weave_excerpt(row, loom["slots"])}


def register_view(state, raw):
    fields(raw, (), ("frame", "operator"))
    loom = tag(raw["frame"], "frame") if "frame" in raw else None
    operator = tag(raw["operator"], "operator") if "operator" in raw else None
    rows = [row for _, row in sorted(state["swatches"].items()) if (loom is None or loom == row["frame"])
            and (operator is None or operator == row["operator"])]
    return {"archive": archive(rows), "receipts": [row["receipt"] for row in rows]}


def troubleshooting(state, raw):
    from .trace import open_profile, sensor_anomalies

    trace = lookup(state, raw)
    return {"receipt": trace["receipt"], "job": trace["job"], "status": trace["status"],
            "shed_profile": open_profile(trace["actual"]["lifts"]), **sensor_anomalies(trace)}


def compare(state, raw):
    from .trace import compare_receipts

    fields(raw, ("before", "after"))
    first = lookup(state, {"receipt": raw["before"]})
    last = lookup(state, {"receipt": raw["after"]})
    if first["job"] != last["job"]:
        raise Invalid("receipts must refer to the same job")
    return {"job": first["job"], "first": first["receipt"], "last": last["receipt"],
            "changes": compare_receipts(first, last), "statuses": [first["status"], last["status"]]}


def plate_records(state, raw):
    from .trace import shaft_usage

    fields(raw, ("frame",), ("accepted_only",))
    from ..values import boolean
    loom = frame(state, tag(raw["frame"], "frame"))
    accepted = boolean(raw.get("accepted_only", False), "accepted_only")
    rows = [row for row in state["swatches"].values() if row["frame"] == loom["frame"]
            and (not accepted or row["status"] == "accepted")]
    return {"frame": loom["frame"], "archive": archive(rows), "actual_use": shaft_usage(rows, loom["slots"])}


def stops(state, raw):
    from .trace import stopped_spans

    found = lookup(state, raw)
    intervals = stopped_spans(found["actual"]["lifts"])
    return {"receipt": found["receipt"], "intervals": intervals,
            "no_open_picks": sum(span["last_pick"] - span["first_pick"] + 1 for span in intervals)}
