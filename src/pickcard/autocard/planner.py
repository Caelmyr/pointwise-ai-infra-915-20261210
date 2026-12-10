"""从扫描小格占空到开口板二值提经卡的精确规划。

规划器只依赖标准库与既有密度报表（``density.service.proportions``）产出的
精确分子/分母。每个 ``(拍, 经片)`` 位置对应若干同坐标、等面积的真实小格：
冲突小格已在 ``tiles.distill.physical_cells`` 中剔出，``weight`` 只按一致
有效小格计分母。规划器把目标比例变成二值打孔指令，并在图稿的双向预算与
``error_limit`` 下做确定性穷举，不做任何浮点近似。
"""

from fractions import Fraction
from itertools import combinations
from math import prod

from ..values import exact

PATTERN = "pattern"   # 优先贴近原纹样（总绝对误差最小）
MOTION = "motion"     # 优先减少相邻拍开口状态切换（手柄磨损）
STRATEGIES = (PATTERN, MOTION)

# 同代价时的确定性签卡规则。排名键中拍行码按图稿登记的经片顺序编号
# （第 j 个经片对应 1 << j），与开口板槽位顺序无关；板上掩码在服务层
# 按实际 frame 槽位重编码。
TIE_BREAK = {
    PATTERN: "总误差相同时，先取相邻拍开口状态切换更少者；仍相同则按图稿经片顺序的拍行位掩码元组字典序最小者签卡",
    MOTION: "切换次数相同时，先取总误差更小者；仍相同则按图稿经片顺序的拍行位掩码元组字典序最小者签卡",
}

# 穷举节点保护：教学网格远小于此；超过后如实报错并保留手工打卡入口。
NODE_CAP = 2_000_000


class PlanningSpaceTooLarge(ValueError):
    """穷举搜索空间超过本机保护上限。"""


def row_code(indices):
    code = 0
    for index in indices:
        code |= 1 << index
    return code


def _fraction(value):
    return Fraction(value["num"], value["den"])


def fraction_label(value):
    """把 Fraction 渲染成 2 或 3/4 这样的可读精确分数。"""
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def build_evidence(book, density_cells):
    """把密度报表整理成按拍、按经片顺序排列的精确目标矩阵与证据状态。"""
    shafts = list(book["shafts"])
    pick_count = len(book["picks"])
    by_coordinate = {(row["pick"], row["shaft"]): row for row in density_cells}
    matrix = []
    evidence_cells = []
    gaps = []
    conflict_patches = 0
    masked_patches = 0
    for pick in range(1, pick_count + 1):
        ratio_row = []
        for shaft_index, shaft in enumerate(shafts):
            row = by_coordinate.get((pick, shaft))
            if row is None or row.get("fraction") is None:
                status = row["status"] if row is not None else "missing"
                gaps.append({"pick": pick, "shaft": shaft, "status": status})
                ratio_row.append(None)
                evidence_cells.append({
                    "pick": pick, "shaft": shaft, "shaft_index": shaft_index,
                    "status": status, "dark": (row or {}).get("dark", 0),
                    "light": (row or {}).get("light", 0), "count": (row or {}).get("count", 0),
                    "conflict_patches": (row or {}).get("conflict", 0),
                    "masked_patches": (row or {}).get("masked", 0),
                    "fraction": None, "forced": None,
                })
                continue
            ratio = _fraction(row["fraction"])
            ratio_row.append(ratio)
            conflict_patches += int(row.get("conflict", 0))
            masked_patches += int(row.get("masked", 0))
            forced = 1 if ratio == 1 else 0 if ratio == 0 else None
            evidence_cells.append({
                "pick": pick, "shaft": shaft, "shaft_index": shaft_index,
                "status": row["status"], "dark": row["dark"], "light": row["light"],
                "count": row["count"], "conflict_patches": row.get("conflict", 0),
                "masked_patches": row.get("masked", 0),
                "fraction": row["fraction"], "forced": forced,
            })
        matrix.append(ratio_row)
    return {
        "complete": not gaps,
        "cells": evidence_cells,
        "gaps": gaps,
        "conflict_patches": conflict_patches,
        "masked_patches": masked_patches,
        "positions": pick_count * len(shafts),
        "measured_positions": pick_count * len(shafts) - len(gaps),
        "matrix": matrix,
    }


def _row_options(width, ratio_row):
    """某一拍允许的经片组合：满足该拍提片数与 0/1 实测硬打孔约束。"""
    options = []
    for combo in combinations(range(len(ratio_row)), width):
        raised = set(combo)
        allowed = True
        for shaft_index, ratio in enumerate(ratio_row):
            if ratio == 0 and shaft_index in raised:
                allowed = False
                break
            if ratio == 1 and shaft_index not in raised:
                allowed = False
                break
        if allowed:
            options.append(tuple(combo))
    return options


def _cell_errors(assignment, matrix):
    errors = []
    total = Fraction(0)
    for pick_index, combo in enumerate(assignment):
        raised = set(combo)
        for shaft_index, ratio in enumerate(matrix[pick_index]):
            bit = 1 if shaft_index in raised else 0
            error = abs(Fraction(bit) - ratio)
            total += error
            errors.append({"pick": pick_index + 1, "shaft_index": shaft_index,
                           "raised": bit, "ratio": exact(ratio), "error": exact(error)})
    return total, errors


def enumerate_cards(book, evidence):
    """穷举所有同时满足每拍提片数、每片总次数与极值硬约束的二值卡。

    返回候选内部结构列表（误差为 Fraction，拍行码按图稿经片顺序）。
    """
    matrix = evidence["matrix"]
    shafts = book["shafts"]
    pick_count = len(book["picks"])
    quotas = tuple(book["lifts"])
    options_by_pick = [_row_options(width, matrix[i]) for i, width in enumerate(book["picks"])]
    raw_space = prod(len(options) for options in options_by_pick)

    candidates = []
    nodes = 0

    def visit(pick_index, used, assignment, cost, switches, codes):
        nonlocal nodes
        nodes += 1
        if nodes > NODE_CAP:
            raise PlanningSpaceTooLarge(
                f"auto-card search exceeded {NODE_CAP} nodes for {pick_count} picks x {len(shafts)} shafts; "
                "use the manual punch entry for this grid")
        if pick_index == pick_count:
            if tuple(used) == quotas:
                total, cell_errors = _cell_errors(assignment, matrix)
                candidates.append({
                    "assignment": tuple(assignment),
                    "codes": codes,
                    "error": total,
                    "switches": switches,
                    "cell_errors": cell_errors,
                })
            return
        remaining_after = pick_count - pick_index - 1
        for combo in options_by_pick[pick_index]:
            next_used = tuple(used[j] + (1 if j in combo else 0) for j in range(len(shafts)))
            if any(next_used[j] > quotas[j] for j in range(len(shafts))):
                continue
            # 剩余拍数不足以补足/容纳该经片的配额。
            if any(quotas[j] - next_used[j] > remaining_after for j in range(len(shafts))):
                continue
            code = row_code(combo)
            added_error = sum(
                abs(Fraction(1 if j in combo else 0) - matrix[pick_index][j])
                for j in range(len(shafts)))
            added_switches = 0 if pick_index == 0 else int(code != codes[-1])
            visit(pick_index + 1, next_used, assignment + [combo],
                  cost + added_error, switches + added_switches, codes + (code,))

    visit(0, (0,) * len(shafts), [], Fraction(0), 0, ())
    return candidates, {"raw_row_choices": raw_space, "visited_nodes": nodes,
                        "budget_cards": len(candidates)}


def rank_key(candidate, strategy):
    if strategy == PATTERN:
        return (candidate["error"], candidate["switches"], candidate["codes"])
    return (candidate["switches"], candidate["error"], candidate["codes"])


def analyze(book, density_cells, strategy=PATTERN):
    """生成完整规划结论（内部含 Fraction，由服务层序列化）。"""
    if strategy not in STRATEGIES:
        from ..values import Invalid

        raise Invalid(f"unknown auto-card strategy {strategy!r}", 400)
    limit = Fraction(book["error_limit"]["num"], book["error_limit"]["den"])
    evidence = build_evidence(book, density_cells)
    base = {
        "draft": book["draft"],
        "strategy": strategy,
        "tie_break": TIE_BREAK[strategy],
        "budget": {"picks": list(book["picks"]), "shafts": list(book["shafts"]),
                   "lifts": list(book["lifts"]), "error_limit": book["error_limit"]},
        "evidence": {key: value for key, value in evidence.items() if key != "matrix"},
    }
    if not evidence["complete"]:
        base.update({"feasible": False, "blocker": "evidence",
                     "reason": "存在位置没有可用扫描小格，证据不足；不得把缺测当作实测零自动签卡",
                     "candidates": [], "selected": None, "min_error": None, "search": None})
        return base

    candidates, search = enumerate_cards(book, evidence)
    for candidate in candidates:
        candidate["within_limit"] = candidate["error"] <= limit

    min_error_card = min(candidates, key=lambda item: (item["error"], item["switches"], item["codes"]),
                         default=None)
    ranked = sorted(candidates, key=lambda item: rank_key(item, strategy))
    within = [item for item in ranked if item["within_limit"]]

    if not candidates:
        reason = ("没有任何二值卡同时满足每拍提片数、每经片总提起次数与占空正好 0/1 格的实测打孔值；"
                  "请核对扫描与图稿预算，或改用手工打卡")
        base.update({"feasible": False, "blocker": "budget_or_forced_conflict", "reason": reason,
                     "candidates": ranked, "selected": None,
                     "min_error": None, "search": search})
        return base

    if not within:
        minimum = min_error_card["error"]
        base.update({"feasible": False, "blocker": "error_limit_exceeded",
                     "reason": f"数据完整但所有双向预算合规卡的最小总误差为 "
                               f"{fraction_label(minimum)}，超过图稿指定 error_limit "
                               f"{fraction_label(limit)}；候选卡与逐格误差可查，仍可使用手工流程",
                     "candidates": ranked, "selected": None,
                     "min_error": exact(minimum), "search": search})
        return base

    base.update({"feasible": True, "blocker": None, "reason": None,
                "candidates": ranked, "selected": within[0],
                "min_error": exact(min_error_card["error"]), "search": search})
    return base
