"""自动交机工作台入口：规划预览与自动签卡。

``auto-plan`` 是只读规划；``auto-card`` 选定策略后把二值拍序交给既有的
``punch.service.file`` 原发卡路径落账，因此自动卡与手工卡拥有完全相同的
卡记录、指纹、掩码、工单与回件链路。自动规划的策略与证据快照另存
``autocards`` 表，便于按卡号读回工艺决策。
"""

import hashlib

from ..ledger import canonical
from ..draftbook.service import draft
from ..density.service import proportions
from ..levers.service import frame, match
from ..levers.harness import encode
from ..punch.service import file as punch_file
from ..values import Invalid, fields, tag
from .planner import PATTERN, STRATEGIES, analyze


def _jsonable_candidate(candidate, book, board):
    shafts = list(book["shafts"])
    pattern = [[shafts[index] for index in combo] for combo in candidate["assignment"]]
    masks = [encode(board["slots"], lifted) if board is not None
            else encode(shafts, lifted) for lifted in pattern]
    return {
        "pattern": pattern,
        "masks": masks,
        "draft_codes": list(candidate["codes"]),
        "abs_error": {"num": candidate["error"].numerator, "den": candidate["error"].denominator},
        "switches": candidate["switches"],
        "within_limit": candidate["within_limit"],
        "cell_errors": candidate["cell_errors"],
    }


def _present(result, book, board):
    output = {key: value for key, value in result.items() if key not in ("candidates", "selected")}
    output["candidates"] = [_jsonable_candidate(item, book, board) for item in result["candidates"]]
    selected = result.get("selected")
    output["selected"] = _jsonable_candidate(selected, book, board) if selected else None
    if output.get("min_error") is not None and not isinstance(output["min_error"], dict):
        output["min_error"] = {"num": output["min_error"].numerator, "den": output["min_error"].denominator}
    return output


def _read_plan(raw):
    fields(raw, ("draft", "run"), ("strategy", "frame"))
    code = tag(raw["draft"], "draft")
    run = tag(raw["run"], "run")
    strategy = raw.get("strategy", PATTERN)
    if strategy not in STRATEGIES:
        raise Invalid(f"strategy must be one of {list(STRATEGIES)}", 400)
    board_code = tag(raw["frame"], "frame") if "frame" in raw else None
    return code, run, strategy, board_code


def plan_view(state, raw):
    code, run, strategy, board_code = _read_plan(raw)
    book = draft(state, code)
    board = frame(state, board_code) if board_code else None
    if board is not None:
        match(board, book)
    cells = proportions(state, code, run)
    result = analyze(book, cells, strategy)
    return _present(result, book, board)


def evidence_fingerprint(cells):
    body = canonical([{key: row[key] for key in ("pick", "shaft", "status", "dark", "light",
                                                 "count", "masked", "conflict", "fraction")}
                      for row in cells])
    return hashlib.sha256(body).hexdigest()


def issue(state, raw):
    fields(raw, ("card", "draft", "run", "frame", "maker", "strategy"), ("note",))
    card_id = tag(raw["card"], "card")
    code = tag(raw["draft"], "draft")
    run = tag(raw["run"], "run")
    frame_code = tag(raw["frame"], "frame")
    maker = tag(raw["maker"], "maker")
    strategy = raw["strategy"]
    if strategy not in STRATEGIES:
        raise Invalid(f"strategy must be one of {list(STRATEGIES)}", 400)
    note = raw.get("note")
    if note is not None and (not isinstance(note, str) or len(note) > 240):
        raise Invalid("note must be a string of at most 240 characters")

    book = draft(state, code)
    board = frame(state, frame_code)
    match(board, book)
    cells = proportions(state, code, run)
    result = analyze(book, cells, strategy)
    if not result["evidence"]["complete"]:
        gaps = "; ".join(f"p{g['pick']}/{g['shaft']}({g['status']})" for g in result["evidence"]["gaps"])
        raise Invalid(f"auto-card refused: 扫描证据不足，位置 {gaps} 没有可用小格；"
                      "缺测不能当作实测零自动签卡", 409)
    if not result["feasible"]:
        raise Invalid(f"auto-card refused: {result['reason']}", 409)

    chosen = result["selected"]
    pattern = [[list(book["shafts"])[index] for index in combo] for combo in chosen["assignment"]]
    card_row = punch_file(state, {
        "card": card_id, "draft": code, "run": run, "frame": frame_code,
        "maker": maker, "pattern": pattern,
    })

    provenance = {
        "card": card_id, "draft": code, "run": run, "frame": frame_code, "maker": maker,
        "strategy": strategy, "tie_break": result["tie_break"],
        "note": note,
        "evidence_fingerprint": evidence_fingerprint(cells),
        "evidence": result["evidence"],
        "budget": result["budget"],
        "selected": _jsonable_candidate(chosen, book, board),
        "min_error": result["min_error"],
        "search": result["search"],
        "candidate_count": len(result["candidates"]),
        "feasible_count": sum(item["within_limit"] for item in result["candidates"]),
        "card_sha256": card_row["card_sha256"],
        "planner": "pickcard.autocard.planner",
    }
    state["autocards"][card_id] = provenance
    return {"card": card_row, "auto": provenance}


def view(state, raw):
    fields(raw, ("card",))
    card_id = tag(raw["card"], "card")
    provenance = state["autocards"].get(card_id)
    if provenance is None:
        raise Invalid(f"card {card_id} has no auto-card provenance (it may be a manual card)", 404)
    return provenance


def index(state, raw):
    fields(raw, (), ("draft", "strategy"))
    code = tag(raw["draft"], "draft") if "draft" in raw else None
    strategy = raw.get("strategy")
    if strategy is not None and strategy not in STRATEGIES:
        raise Invalid(f"strategy must be one of {list(STRATEGIES)}", 400)
    rows = [row for _, row in sorted(state["autocards"].items())
            if (code is None or row["draft"] == code) and (strategy is None or row["strategy"] == strategy)]
    return {"autocards": [{key: row[key] for key in ("card", "draft", "run", "frame", "maker",
                                                     "strategy", "card_sha256")} for row in rows],
            "count": len(rows)}
