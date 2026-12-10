from collections import Counter
from itertools import zip_longest

from ..levers.service import decode, mechanical


def controller_view(frame, raw):
    trace = [decode(frame["slots"], code) for code in raw]
    return {"lifts": trace, "open_counts": [len(lift) for lift in trace], "mechanical": mechanical(frame, trace)}


def inspection(card, actual):
    expected = card["mechanical"]
    observed = actual["mechanical"]
    mismatches = []
    for pick, (planned, read) in enumerate(zip_longest(expected["masks"], observed["masks"]), 1):
        if planned != read:
            mismatches.append({"pick": pick, "planned_mask": planned, "actual_mask": read})
    return {"shaft_totals_match": expected["uses"] == observed["uses"],
            "pick_count_match": len(expected["masks"]) == len(observed["masks"]),
            "mismatched_picks": mismatches}


def archive(rows):
    counts = Counter(row["status"] for row in rows)
    return {"receipts": len(rows), "counts": dict(sorted(counts.items())),
            "observed_picks": sum(len(row["masks"]) for row in rows)}


def weave_excerpt(row, columns):
    return ["".join("#" if shaft in lifted else "." for shaft in columns) for lifted in row["actual"]["lifts"]]


def sensor_anomalies(row):
    trace = row["actual"]["lifts"]
    no_open = [pick for pick, raised in enumerate(trace, 1) if not raised]
    double = [{"pick": pick, "shafts": raised} for pick, raised in enumerate(trace, 1) if len(raised) > 1]
    diagnostic = row["inspection"]
    return {"empty_shed_picks": no_open, "wide_shed_picks": double,
            "mismatched_picks": diagnostic["mismatched_picks"],
            "marginals_agree": diagnostic["shaft_totals_match"]}


def compare_receipts(first, last):
    output = []
    for index, (prior, current) in enumerate(zip_longest(first["masks"], last["masks"]), 1):
        if prior == current:
            continue
        output.append({"pick": index, "before": prior, "after": current})
    return output


def open_profile(trace):
    groups = Counter(len(row) for row in trace)
    return [{"open_shafts": count, "picks": groups[count]} for count in sorted(groups)]


def shaft_usage(receipts, columns):
    usage = Counter()
    widths = Counter()
    for trace in receipts:
        for raised in trace["actual"]["lifts"]:
            widths[len(raised)] += 1
            usage.update(raised)
    return {"shafts": [{"shaft": shaft, "lifts": usage[shaft]} for shaft in columns],
            "apertures": [{"width": width, "count": count} for width, count in sorted(widths.items())]}


def stopped_spans(trace):
    result = []
    for pick, opened in enumerate(trace, 1):
        if opened:
            continue
        if result and pick == result[-1]["last_pick"] + 1:
            result[-1]["last_pick"] = pick
        else:
            result.append({"first_pick": pick, "last_pick": pick})
    return result


def _mask_phrase(slots, mask):
    if mask is None:
        return "缺拍"
    if mask == 0:
        return "全不提"
    names = decode(slots, mask)
    phrase = "、".join(names)
    return phrase + ("同提" if len(names) > 1 else "")


def rejection_note(slots, planned_masks, actual_masks, check):
    """把逐拍掩码差异翻译成可读的中文拒收说明。"""
    parts = []
    for item in check["mismatched_picks"]:
        pick = item["pick"]
        planned = item["planned_mask"]
        actual = item["actual_mask"]
        clauses = []
        if actual == 0:
            clauses.append("实物空抬")
        if actual is not None and actual.bit_count() > 1:
            clauses.append("多片同提形成错误梭口")
        if planned == 0:
            clauses.append("卡面本应全不提")
        tail = "，".join(clauses)
        parts.append(f"第 {pick} 拍卡发 {_mask_phrase(slots, planned)}（掩码 {planned}），"
                     f"实收 {_mask_phrase(slots, actual)}（掩码 {actual}）"
                     + (f"：{tail}" if tail else ""))
    if not check["pick_count_match"]:
        parts.append("回件拍数与卡不一致")
    if not check["shaft_totals_match"]:
        parts.append("经片总提起次数不一致")
    return "；".join(parts) + "。"
