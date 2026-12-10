from ..dispatch.contracts import job_key
from ..dispatch.service import complete, job
from ..levers.service import frame, validate_masks
from ..punch.service import card
from ..values import Invalid, fields, required, tag
from .contracts import Return, receipt_key
from .trace import (archive, controller_view, inspection, rejection_note,
                     sensor_anomalies, weave_excerpt)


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
    punched = card(state, current["card"])
    actual = controller_view(hardware, report.masks)
    check = inspection(punched, actual)
    # 签收必须逐拍与签卡一致：仅左右总数与拍数相同不足以发现空抬、
    # 同提或错梭口（边际守恒的实物破坏）。
    if not check["shaft_totals_match"] or not check["pick_count_match"]:
        status = "totals_mismatch"
    elif check["mismatched_picks"]:
        status = "beat_mismatch"
    else:
        status = "accepted"
    outcome = dict(content, actual=actual, inspection=check, status=status,
                   card_sha256=current["card_sha256"])
    anomalies = sensor_anomalies(outcome)
    if status != "accepted":
        outcome["rejection"] = {
            "code": status,
            "message": rejection_note(hardware["slots"], punched["mechanical"]["masks"],
                                      report.masks, check),
            "mismatched_picks": check["mismatched_picks"],
            "empty_shed_picks": anomalies["empty_shed_picks"],
            "wide_shed_picks": anomalies["wide_shed_picks"],
            "marginals_agree": check["shaft_totals_match"],
            "pick_count_match": check["pick_count_match"],
            "action": "拒收并保留实际迹；工单保持待验，需用新回件号提交与卡逐拍一致的读数",
        }
    state["swatches"][report.receipt] = outcome
    if status == "accepted":
        finished = complete(state, current, report.receipt)
        state["jobs"][report.job] = {**finished, "last_receipt": report.receipt,
                                     "review": {"state": "accepted", "receipt": report.receipt,
                                                "receipt_status": "accepted"}}
    else:
        # 拒收只追加回件与待验标记，不结案；同一动作仍落在同一条账本记录。
        state["jobs"][report.job] = {**current, "phase": "waiting", "last_receipt": report.receipt,
                                     "review": {"state": "pending_verification",
                                                "receipt": report.receipt,
                                                "receipt_status": status,
                                                "mismatched_picks": [m["pick"] for m in check["mismatched_picks"]],
                                                "empty_shed_picks": anomalies["empty_shed_picks"],
                                                "wide_shed_picks": anomalies["wide_shed_picks"]}}
    return outcome


def beats(state, raw):
    """逐拍对照签卡实发掩码与回件实收掩码（含片名解码）。"""
    code = job_key(raw, ("receipt",))
    work = job(state, code)
    punched = card(state, work["card"])
    loom = frame(state, work["frame"])
    receipt_id = raw.get("receipt") or work.get("receipt") or work.get("last_receipt")
    receipt = state["swatches"].get(receipt_id) if receipt_id else None
    planned_masks = punched["mechanical"]["masks"]
    actual_masks = list(receipt["masks"]) if receipt else []
    actual_lifts = receipt["actual"]["lifts"] if receipt else []
    beats_out = []
    for index, planned_mask in enumerate(planned_masks):
        actual_mask = actual_masks[index] if index < len(actual_masks) else None
        beats_out.append({
            "pick": index + 1,
            "planned_lift": punched["pattern"][index],
            "planned_mask": planned_mask,
            "actual_mask": actual_mask,
            "actual_lift": actual_lifts[index] if index < len(actual_lifts) else None,
            "match": actual_mask == planned_mask,
        })
    all_match = (receipt is not None and len(actual_masks) == len(planned_masks)
                 and all(row["match"] for row in beats_out))
    return {"job": code, "phase": work["phase"], "review": work.get("review"),
            "card": work["card"], "card_sha256": work["card_sha256"], "frame": work["frame"],
            "frame_slots": loom["slots"], "receipt": receipt_id,
            "receipt_status": receipt["status"] if receipt else None,
            "all_beats_match": all_match, "beats": beats_out}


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
