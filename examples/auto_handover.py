#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""教学织带工作台：从扫描小格到开口板提经卡的自动交机——本机可重跑示例。

运行（无需第三方包，Python 3.11 标准库）：

    python3 examples/auto_handover.py
    python3 examples/auto_handover.py --ledger /tmp/my-loom.log --fresh

脚本全程调用既有工作台入口 ``python3 -m pickcard work <操作> -``
（与 HTTP ``POST /api/<操作>`` 共用 ``pickcard.station.transact``）。
每个 CLI 调用都是独立进程，即每一步都在“重启后重读账本”的真实持久化边界上运行。

叙事覆盖：
  1. 同一稿录入 A/B 两轮扫描（每位置 8 个独立有效小格，R 为 L 补数）；
  2. 两轮分别在“每拍提一片、L/R 各两次、误差限 4”的双向预算下规划合规卡，
     并解释 B 轮逐拍贪心为何超出 L 总提起次数；
  3. 两种工坊策略（贴纹样 / 减切换）给出不同拍序与确定性同代价规则；
  4. 用 A 轮按选定策略真实签发卡，并经原发卡、工单、工位读卡、传感回件路径运行；
  5. 正确回传 → 重启 → 工单结案，逐拍展示实发掩码与实收掩码；
  6. 同卡第二工单的守恒破坏回件（L+R 同提 + 全不提）被原回件入口拒收、
     工单待验；重启后用新回件号逐拍一致提交才结案，旧拒收仍可读回；
  7. 证据不足与误差限不可行两类护栏，以及手工流程保留；
  8. 逐条 / 微批 / 乱序 / 批量四种接入方式的规划与签卡一致性矩阵。
"""

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # 仅第 8 节的进程内一致性矩阵使用同一 transact 入口

DRAFT = "sample-band"
TIGHT_DRAFT = "sample-tight"
FRAME = "sample-board"
CARD_PATTERN = "sample-a-pattern"
CARD_WEAR = "sample-a-wear"
JOB_OK = "job-a-correct"
JOB_TAMPER = "job-a-tamper"
OPERATOR = "min"

A_COUNTS = [6, 2, 6, 2]   # A 轮各拍 L 的提经小格（深读）数
B_COUNTS = [5, 5, 5, 1]   # B 轮
CELLS_PER_POSITION = 8

DRAFT_SPEC = {
    "draft": DRAFT, "title": "教学小样：四拍单片提经", "shafts": ["L", "R"],
    "picks": [1, 1, 1, 1], "lifts": [2, 2], "error_limit": {"num": 4, "den": 1},
}
FRAME_SPEC = {"frame": FRAME, "label": "教学开口板（L/R 槽位，最多同开 2）",
              "slots": ["L", "R"], "max_open": 2}


class DemoFailure(RuntimeError):
    pass


CHECKS = []


def check(condition, label, detail=""):
    CHECKS.append({"ok": bool(condition), "label": label, "detail": str(detail)})
    mark = "✅" if condition else "❌"
    print(f"  {mark} {label}" + (f" —— {detail}" if detail and not condition else ""))
    if not condition:
        print(f"     详情: {detail}")
    return condition


def section(title):
    print("\n" + "=" * 78)
    print(f"■ {title}")
    print("=" * 78)


def fraction_text(value):
    if value is None:
        return "null"
    if value["den"] == 1:
        return str(value["num"])
    return f'{value["num"]}/{value["den"]}'


def pattern_text(pattern):
    return "-".join("+".join(row) if row else "∅" for row in pattern)


def build_round(counts_l, run, *, extras=True, shuffle_seed=None):
    """生成一轮扫描事件。

    每个 (拍, 片) 恰有 8 个 patch（真实小格身份），ink=1 为深读（提经），
    ink=0 为浅读；R 的深读数 = 8 - L 的深读数。每个位置另加：
      - 第 0 个小格的一条同墨色、不同事件身份的一致复读（只贡献一次）；
      - 第 7 个小格的一条 usable=false 读数（忽略，不计分母/冲突）。
    """
    rows = []
    for pick in range(1, 5):
        for shaft, dark in (("L", counts_l[pick - 1]),
                            ("R", CELLS_PER_POSITION - counts_l[pick - 1])):
            for index in range(CELLS_PER_POSITION):
                ink = 1 if index < dark else 0
                patch = f"cell-{pick}-{shaft}-{index}"
                event = f"evt-{run}-{pick}-{shaft}-{index}"
                rows.append({"pick": pick, "shaft": shaft, "patch": patch,
                             "event": event, "ink": ink})
                if extras and index == 0:
                    rows.append({"pick": pick, "shaft": shaft, "patch": patch,
                                 "event": event + "-reread", "ink": ink})
                if extras and index == 7:
                    rows.append({"pick": pick, "shaft": shaft, "patch": patch,
                                 "event": event + "-unusable",
                                 "ink": 1 - ink, "usable": False})
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(rows)
    return rows


class CLI:
    """每个 call 都是一次独立 python -m pickcard 进程（真实重启边界）。"""

    def __init__(self, ledger):
        self.ledger = Path(ledger)
        self.transcript = []
        self.env = {**os.environ,
                    "PYTHONPATH": str(ROOT / "src"),
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONUNBUFFERED": "1"}

    def call(self, op, payload):
        proc = subprocess.run(
            [sys.executable, "-m", "pickcard", "--ledger", str(self.ledger),
             "work", op, "-"],
            input=json.dumps(payload, ensure_ascii=False), cwd=str(ROOT), env=self.env,
            text=True, encoding="utf-8", capture_output=True, timeout=180)
        record = {"op": op, "request": payload}
        if proc.returncode == 0:
            try:
                data = json.loads(proc.stdout)
            except json.JSONDecodeError as error:
                raise DemoFailure(f"{op} 输出无法解析: {proc.stdout[:500]} {error}")
            record["response"] = data
            self.transcript.append(record)
            return data
        try:
            error = json.loads(proc.stderr.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            error = {"error": proc.stderr.strip() or proc.stdout.strip()}
        record["error"] = error
        self.transcript.append(record)
        raise DemoFailure(f"{op} 被工作台拒绝: {error.get('error')}")

    def expect_rejection(self, op, payload, fragment):
        try:
            self.call(op, payload)
        except DemoFailure as failure:
            message = str(failure)
            check(fragment in message, f"{op} 的拒绝原因包含 {fragment!r}", message)
            return message
        raise DemoFailure(f"{op} 本应被拒绝（包含 {fragment!r}）但成功了")


def print_candidates(plan, limit=8):
    print(f"  策略={plan['strategy']}  同代价规则：{plan['tie_break']}")
    print("  候选卡（按本策略排名）：")
    print("    rank 拍序(L/R)              总误差  切换  板掩码        合规")
    for rank, candidate in enumerate(plan["candidates"][:limit], 1):
        order = pattern_text(candidate["pattern"]).ljust(15)
        error = fraction_text(candidate["abs_error"]).rjust(3)
        masks = str(candidate["masks"]).ljust(15)
        ok = "是" if candidate["within_limit"] else "否(超 error_limit)"
        star = " ★选定" if plan["selected"] is not None and candidate == plan["selected"] else ""
        print(f"    {rank:>2}   {order}  {error:>5}  {candidate['switches']:>2}   {masks}  {ok}{star}")
    if len(plan["candidates"]) > limit:
        print(f"    … 其余 {len(plan['candidates']) - limit} 张从略（完整列表在 transcript.json）")


def print_beats(title, beats_doc):
    print(f"  {title}（回件号 {beats_doc['receipt']}，状态 {beats_doc['receipt_status']}，"
          f"工单 {beats_doc['phase']}）")
    print("    拍  实发片名      实发掩码  实收片名        实收掩码  逐拍一致")
    for beat in beats_doc["beats"]:
        planned = "+".join(beat["planned_lift"]) or "全不提"
        actual = "+".join(beat["actual_lift"] or []) or "全不提"
        print(f"    {beat['pick']:>2}  {planned:<10} {beat['planned_mask']:>6}  "
              f"{actual:<12} {str(beat['actual_mask']):>6}  {'✓' if beat['match'] else '✗'}")
    check(beats_doc["all_beats_match"], f"{title} 与卡逐拍一致")


def run_equivalence_matrix(workdir):
    """用同一 station.transact 入口做四种接入方式一致性矩阵（独立账本）。"""
    section("第 8 节  逐条 / 微批 / 乱序 / 批量接入一致性（进程内同一 transact 入口）")
    from pickcard.ledger import Ledger
    from pickcard.station import transact

    eq_ledger = workdir / "equivalence.log"
    ledger = Ledger(eq_ledger)

    def t(op, **body):
        return transact(ledger, op, body)

    t("draft-save", **DRAFT_SPEC)
    t("frame-install", **FRAME_SPEC)
    rows = build_round(A_COUNTS, "eq")

    t("scan-add", draft=DRAFT, run="batch", rows=rows)                 # 批量
    for row in rows:                                                  # 逐条
        t("scan-add", draft=DRAFT, run="tick", rows=[row])
    for start in range(0, len(rows), 11):                             # 微批 + null
        t("scan-add", draft=DRAFT, run="micro", rows=[None] + rows[start:start + 11] + [None])
    shuffled = rows[:]
    random.Random(20261210).shuffle(shuffled)
    t("scan-add", draft=DRAFT, run="shuffled", rows=shuffled)         # 乱序批量
    for chunk in (rows[0:20], rows[20:40], rows[40:60], rows[60:80]):  # 按拍分块
        t("scan-add", draft=DRAFT, run="pickchunks", rows=[None] + chunk)

    signatures = {}
    for run in ("tick", "micro", "pickchunks", "shuffled", "batch"):
        plan = t("auto-plan", draft=DRAFT, run=run, strategy="pattern", frame=FRAME)
        signed = t("auto-card", card=f"eq-card-{run}", draft=DRAFT, run=run,
                   frame=FRAME, maker="matrix", strategy="pattern")
        signatures[run] = {
            "selected": plan["selected"]["pattern"],
            "error": plan["selected"]["abs_error"],
            "switches": plan["selected"]["switches"],
            "candidate_errors": [c["abs_error"] for c in plan["candidates"]],
            "card_pattern": signed["card"]["pattern"],
            "card_masks": signed["card"]["mechanical"]["masks"],
            "card_error": signed["card"]["fit"]["abs_error"],
        }
    baseline = signatures["batch"]
    for run, summary in signatures.items():
        check(summary == baseline, f"接入方式 {run} 的分数/可行性/签卡与批量一致",
              json.dumps(summary, ensure_ascii=False))
    print(f"  矩阵账本: {eq_ledger}")
    print(f"  共同签出: {pattern_text(baseline['card_pattern'])} "
          f"误差 {fraction_text(baseline['card_error'])} 切换 {baseline['switches']} "
          f"掩码 {baseline['card_masks']}")
    return signatures


def main():
    parser = argparse.ArgumentParser(description="扫描小格到开口板提经卡自动交机示例")
    parser.add_argument("--ledger", type=Path, default=None, help="持久账本路径（默认新建临时运行目录）")
    parser.add_argument("--fresh", action="store_true", help="使用 --ledger 时先删除旧账本")
    parser.add_argument("--skip-matrix", action="store_true", help="跳过第 8 节进程内一致性矩阵")
    args = parser.parse_args()

    if args.ledger:
        ledger = args.ledger
        if args.fresh and ledger.exists():
            ledger.unlink()
        workdir = ledger.parent
    else:
        workdir = Path(tempfile.mkdtemp(prefix="pickcard-handover-"))
        ledger = workdir / "loom.log"
    workdir.mkdir(parents=True, exist_ok=True)
    transcript_path = workdir / "auto-handover-transcript.json"

    print("教学织带工作台 · 扫描小格 → 开口板提经卡 · 自动交机示例")
    print(f"仓库根目录: {ROOT}")
    print(f"本次账本:   {ledger}")
    print("说明: 下面每次工作台调用都启动独立 Python 进程，账本逐条追加、"
          "文件锁与校验和保证重启后可核对。")

    cli = CLI(ledger)
    matrix_summary = None
    try:
        # ── 第 1 节：图稿与开口板 ──────────────────────────────────────
        section("第 1 节  登记图稿双向预算与开口板（保留既有 draft-save / frame-install）")
        cli.call("draft-save", DRAFT_SPEC)
        cli.call("frame-install", FRAME_SPEC)
        # 紧误差限稿用于第 7 节的“完整数据但无可行卡”护栏。
        cli.call("draft-save", {"draft": TIGHT_DRAFT, "title": "零误差限对照稿",
                                "shafts": ["L", "R"], "picks": [1, 1, 1, 1],
                                "lifts": [2, 2], "error_limit": {"num": 0, "den": 1}})
        book = cli.call("draft", {"draft": DRAFT})
        print(f"  图稿 {book['draft']}《{book['title']}》: 经片 {book['shafts']}，"
              f"每拍提片数 {book['picks']}，每片总提起 {book['lifts']}，"
              f"error_limit={fraction_text(book['error_limit'])}")
        frame = cli.call("frame", {"frame": FRAME})
        print(f"  开口板 {frame['frame']}《{frame['label']}》槽位（低位起）: {frame['slots']}，"
              f"max_open={frame['max_open']}")

        # ── 第 2 节：两轮扫描录入与总量核对 ────────────────────────────
        section("第 2 节  录入 A/B 两轮扫描：同坐标等面积小格，深=1 浅=0")
        rows_a = build_round(A_COUNTS, "A")
        rows_b = build_round(B_COUNTS, "B", shuffle_seed=11)
        print("  各位置 L 的提经小格数（每位置 8 个独立有效小格，R 为补数）：")
        for name, counts in (("A", A_COUNTS), ("B", B_COUNTS)):
            row_totals = [counts[p] + (8 - counts[p]) for p in range(4)]
            col_l = sum(counts)
            col_r = sum(8 - c for c in counts)
            print(f"    轮 {name}: L={counts}  R={[8 - c for c in counts]}")
            print(f"           每拍深读总量(行)={row_totals}  L列={col_l} R列={col_r} "
                  f"全图深读={col_l + col_r}")
        check(all([sum(A_COUNTS) == sum(B_COUNTS) == 16,
                   all(A_COUNTS[p] + (8 - A_COUNTS[p]) == 8 for p in range(4)),
                   all(B_COUNTS[p] + (8 - B_COUNTS[p]) == 8 for p in range(4))]),
              "两轮行、列、全图总量相同（各 32 个深读 / 64 个有效小格）")

        # A 轮：两个微批（第二批乱序）+ null 补齐 + 事件重放。
        first_batch = [None] + rows_a[:40]
        tail = rows_a[40:]
        random.Random(3).shuffle(tail)
        cli.call("scan-add", {"draft": DRAFT, "run": "A", "rows": first_batch})
        cli.call("scan-add", {"draft": DRAFT, "run": "A", "rows": tail + [None]})
        replay = cli.call("scan-add",
                          {"draft": DRAFT, "run": "A", "rows": [rows_a[0], rows_a[10]]})
        print(f"  A 轮微批录入完成；重放结果: {replay}")
        check(replay["replayed_events"] == 2 and replay["accepted_events"] == 0,
              "相同事件身份重放只计重放、不重复入账", json.dumps(replay, ensure_ascii=False))
        # B 轮：单批量（乱序构造）+ 一条 null 补齐。
        b_ingest = cli.call("scan-add",
                            {"draft": DRAFT, "run": "B", "rows": [None] + rows_b})
        print(f"  B 轮批量录入: 新增事件 {b_ingest['accepted_events']}，"
              f"null 补齐 {b_ingest['padding']}")
        runs = cli.call("scan-runs", {"draft": DRAFT})
        print("  已录轮次:", [(b["run"], b["received_events"]) for b in runs["batches"]])
        disputes_a = cli.call("scan-disputes", {"draft": DRAFT, "run": "A"})
        check(disputes_a["count"] == 0, "A 轮无同小格读数冲突", f"conflicts={disputes_a['count']}")

        density_a = cli.call("density", {"draft": DRAFT, "run": "A", "detail": True})
        density_b = cli.call("density", {"draft": DRAFT, "run": "B", "detail": True})
        # 直接使用既有 density 报告的精确分数与证据状态打印。
        print("  A 轮占空看板（精确分数与证据状态）：")
        for cell in density_a["cells"]:
            print(f"    拍{cell['pick']} {cell['shaft']}: {cell['dark']}/{cell['count']} "
                  f"= {fraction_text(cell['fraction'])}  status={cell['status']} "
                  f"conflict={cell['conflict']} masked={cell['masked']}")
        print("  B 轮占空看板：")
        for cell in density_b["cells"]:
            print(f"    拍{cell['pick']} {cell['shaft']}: {cell['dark']}/{cell['count']} "
                  f"= {fraction_text(cell['fraction'])}  status={cell['status']}")
        check(density_a["overview"]["patch_occupancy"] == {"num": 1, "den": 2}
              and density_b["overview"]["patch_occupancy"] == {"num": 1, "den": 2},
              "两轮全图小格占空均为 1/2（准确分数保留在既有 density 报告）")
        check([m["dark_patches"] for m in density_a["per_pick"]] == [8, 8, 8, 8]
              and [m["dark_patches"] for m in density_b["per_pick"]] == [8, 8, 8, 8],
              "两轮每拍深读总量均为 8")
        check([m["dark_patches"] for m in density_a["per_shaft"]] == [16, 16]
              and [m["dark_patches"] for m in density_b["per_shaft"]] == [16, 16],
              "两轮 L/R 列总量均为 16/16")

        # ── 第 3 节：两轮规划与两种策略 ───────────────────────────────
        section("第 3 节  自动规划：双向预算 + 精确误差限 + 两种工坊策略")
        plan_a_pattern = cli.call("auto-plan", {"draft": DRAFT, "run": "A",
                                               "strategy": "pattern", "frame": FRAME})
        print("  【A 轮 · 优先贴近纹样】")
        print_candidates(plan_a_pattern)
        sel = plan_a_pattern["selected"]
        check(plan_a_pattern["feasible"] and sel["pattern"] == [["L"], ["R"], ["L"], ["R"]],
              "A 轮贴纹样最优卡为 L-R-L-R", pattern_text(sel["pattern"]))
        check(sel["abs_error"] == {"num": 2, "den": 1} and sel["switches"] == 3
              and sel["masks"] == [1, 2, 1, 2],
              "A 轮选定卡总误差 2/1、切换 3 次、板掩码 [1,2,1,2]")
        check(sum(c["within_limit"] for c in plan_a_pattern["candidates"]) == 5,
              "A 轮 6 张预算卡中 5 张满足误差限 4（R-L-R-L 误差 6 被排除）")

        plan_a_motion = cli.call("auto-plan", {"draft": DRAFT, "run": "A",
                                              "strategy": "motion", "frame": FRAME})
        print("\n  【A 轮 · 优先减少相邻拍切换（减轻手柄磨损）】")
        print_candidates(plan_a_motion)
        wear = plan_a_motion["selected"]
        check(wear["pattern"] == [["L"], ["L"], ["R"], ["R"]] and wear["switches"] == 1
              and wear["abs_error"] == {"num": 4, "den": 1}
              and wear["masks"] == [1, 1, 2, 2],
              "A 轮减切换策略按字典序同代价规则签 L-L-R-R（切换 1、误差 4）")

        plan_b_pattern = cli.call("auto-plan", {"draft": DRAFT, "run": "B",
                                                "strategy": "pattern", "frame": FRAME})
        print("\n  【B 轮 · 规划】")
        print_candidates(plan_b_pattern)
        greedy = ["L" if B_COUNTS[p] > 8 - B_COUNTS[p] else "R" for p in range(4)]
        greedy_lifts = greedy.count("L")
        print(f"  B 轮若每拍独立取占空较高者，拍序为 {greedy}，L 总提起 {greedy_lifts} 次"
              f"（预算 2）——直接违反经片总次数预算，故不能逐拍贪心签卡。")
        check(greedy == ["L", "L", "L", "R"] and greedy_lifts == 3,
              "复现 B 轮逐拍贪心超出 L 总提起次数")
        b_sel = plan_b_pattern["selected"]
        check(plan_b_pattern["feasible"]
              and sum(c["within_limit"] for c in plan_b_pattern["candidates"]) == 3
              and b_sel["pattern"] == [["L"], ["L"], ["R"], ["R"]]
              and b_sel["abs_error"] == {"num": 3, "den": 1},
              "B 轮在双向预算内有 3 张误差 3 的合规卡，确定性选定 L-L-R-R")
        plan_b_motion = cli.call("auto-plan", {"draft": DRAFT, "run": "B",
                                               "strategy": "motion", "frame": FRAME})
        check(plan_b_motion["selected"]["pattern"] == [["L"], ["L"], ["R"], ["R"]],
              "B 轮减切换策略同样选定 L-L-R-R（该卡切换最少且误差并列最小）")

        # ── 第 4 节：A 轮真实签发（选定贴纹样策略）────────────────────
        section("第 4 节  用 A 轮按选定策略真实签发合规卡（沿原 punch-file 发卡路径落账）")
        signed = cli.call("auto-card", {
            "card": CARD_PATTERN, "draft": DRAFT, "run": "A", "frame": FRAME,
            "maker": "weave-teacher", "strategy": "pattern",
            "note": "工坊选定：优先贴近纹样；同代价按(误差,切换,经片序拍行码)字典序签卡"})
        card = signed["card"]
        prov = signed["auto"]
        print(f"  卡号 {card['card']}  指纹 {card['card_sha256']}")
        print(f"  每拍提片: {[pattern_text([row]) for row in card['pattern']]}")
        print(f"  拍序: {pattern_text(card['pattern'])}")
        print(f"  开口板位掩码（槽位 {card['frame']} 按登记顺序低位起）: "
              f"{card['mechanical']['masks']}")
        print(f"  总误差 {fraction_text(card['fit']['abs_error'])} "
              f"（限 {fraction_text(DRAFT_SPEC['error_limit'])}）；"
              f"相邻拍切换 {card['mechanical']['switches']} 次，切换拍 "
              f"{card['mechanical']['switch_picks']}（首拍/收尾不计）")
        print(f"  策略={prov['strategy']}；同代价规则：{prov['tie_break']}")
        print(f"  证据指纹={prov['evidence_fingerprint']}；候选 {prov['candidate_count']} 张，"
              f"合规 {prov['feasible_count']} 张")
        check(card["fit"]["abs_error"] == {"num": 2, "den": 1}
              and card["mechanical"]["switches"] == 3
              and card["mechanical"]["masks"] == [1, 2, 1, 2],
              "卡记录持久化总误差、切换次数与板掩码")
        # 另一策略的卡也真实落账，证明两种选择改变交付拍序。
        wear_card = cli.call("auto-card", {
            "card": CARD_WEAR, "draft": DRAFT, "run": "A", "frame": FRAME,
            "maker": "weave-teacher", "strategy": "motion"})["card"]
        check(wear_card["pattern"] == [["L"], ["L"], ["R"], ["R"]],
              "减磨损策略交付另一拍序 L-L-R-R 并持久化为独立卡")
        index = cli.call("card-index", {"draft": DRAFT})
        print("  稿下已签卡（card-index 摘要）:")
        for entry in index["cards"]:
            full = cli.call("card", {"card": entry["card"]})
            print(f"    - {entry['card']}: 拍序 {pattern_text(full['pattern'])} "
                  f"误差 {fraction_text(entry['fit']['abs_error'])} "
                  f"切换 {full['mechanical']['switches']} "
                  f"掩码 {full['mechanical']['masks']} 指纹 {entry['card_sha256'][:12]}…")
        reread_card = cli.call("card", {"card": CARD_PATTERN})
        check(reread_card["card_sha256"] == card["card_sha256"], "重启式重读卡号内容与指纹一致")
        provenance = cli.call("auto-card-view", {"card": CARD_PATTERN})
        check(provenance["strategy"] == "pattern" and provenance["card_sha256"] == card["card_sha256"],
              "自动工艺决策可按卡号读回")

        # ── 第 5 节：工单一正确回传，重启结案 ─────────────────────────
        section("第 5 节  正常工位入口读 A 卡 → 按卡正确回传四拍 → 重启后结案")
        cli.call("weave-issue", {"job": JOB_OK, "card": CARD_PATTERN, "technician": OPERATOR})
        handoff = cli.call("job-card", {"job": JOB_OK})
        print("  工位读卡（正常 job-card 入口）逐拍实发指令：")
        for punch in handoff["punches"]:
            print(f"    拍{punch['pick']}: 提 {('+'.join(punch['lift']) or '全不提')}  "
                  f"位掩码 {punch['mask']}")
        returned = cli.call("swatch-return", {
            "receipt": "recv-a-ok", "job": JOB_OK, "frame": FRAME,
            "operator": OPERATOR, "masks": [1, 2, 1, 2]})
        print(f"  回件 recv-a-ok 验收状态: {returned['status']}；"
              f"逐拍差异: {returned['inspection']['mismatched_picks']}")
        check(returned["status"] == "accepted", "按卡逐拍回传被签收")

        print("\n  ── 进程重启核对：以下均为新 CLI 进程从账本重读 ──")
        job_ok = cli.call("job", {"job": JOB_OK})
        check(job_ok["phase"] == "complete" and job_ok["receipt"] == "recv-a-ok",
              "重启后工单结案并绑定回件号", json.dumps(job_ok, ensure_ascii=False))
        beats_ok = cli.call("job-beats", {"job": JOB_OK})
        print_beats("工单一 实发 vs 实收", beats_ok)
        grid = cli.call("swatch-grid", {"receipt": "recv-a-ok"})
        print(f"  可读图样（# 为开口）: {grid['rows']}")
        link = cli.call("job-check", {"job": JOB_OK})
        check(link["consistent"], "工单-卡指纹-回件链路校验一致", json.dumps(link, ensure_ascii=False))

        # ── 第 6 节：工单二守恒破坏 → 拒收待验 → 新回件结案 ───────────
        section("第 6 节  同卡另起工单：边际守恒的空抬/错梭口必须被拒收")
        cli.call("weave-issue", {"job": JOB_TAMPER, "card": CARD_PATTERN, "technician": OPERATOR})
        handoff2 = cli.call("job-card", {"job": JOB_TAMPER})
        check(handoff2["job"]["card_sha256"] == card["card_sha256"],
              "工单二绑定同一张 A 轮卡（指纹一致）")
        print("  选相邻且原提不同经片的第 2 拍（卡发 R，掩码 2）与第 3 拍（卡发 L，掩码 1）：")
        print("  破坏回件：第 2 拍报 L 与 R 同提（掩码 3），第 3 拍报全不提（掩码 0），"
              "其余拍不变 → [1,3,0,2]")
        print("  守恒核对：破坏后 L 共 2 次（拍1、拍2）、R 共 2 次（拍2、拍4），拍数仍为 4；"
              "但拍3 空抬、拍2 错误梭口。")
        bad = cli.call("swatch-return", {
            "receipt": "recv-a-bad", "job": JOB_TAMPER, "frame": FRAME,
            "operator": OPERATOR, "masks": [1, 3, 0, 2]})
        print(f"  原回件入口返回状态: {bad['status']}")
        print(f"  可读拒收: {bad['rejection']['message']}")
        print(f"  结构化异常: 空抬拍={bad['rejection']['empty_shed_picks']}，"
              f"宽梭口={bad['rejection']['wide_shed_picks']}，"
              f"边际总数一致={bad['rejection']['marginals_agree']}")
        check(bad["status"] == "beat_mismatch", "逐拍不一致回件被标记 beat_mismatch 拒收")
        check(bad["rejection"]["empty_shed_picks"] == [3]
              and bad["rejection"]["wide_shed_picks"] == [{"pick": 2, "shafts": ["L", "R"]}],
              "拒收记录留下空抬与错误梭口实际迹")
        job_tamper = cli.call("job", {"job": JOB_TAMPER})
        check(job_tamper["phase"] == "waiting"
              and job_tamper["review"]["state"] == "pending_verification",
              "工单保留待验（phase=waiting, review=pending_verification）")
        check_doc = cli.call("swatch-check", {"receipt": "recv-a-bad"})
        check(check_doc["empty_shed_picks"] == [3] and check_doc["marginals_agree"] is True,
              "swatch-check 仍可读回异常诊断")

        print("\n  ── 再次进程重启：旧拒收可读，工单仍待验 ──")
        history = cli.call("job-swatches", {"job": JOB_TAMPER})
        check(history["phase"] == "waiting"
              and [r["receipt"] for r in history["receipts"]] == ["recv-a-bad"],
              "重启后工单仍待验且旧拒收回件在册")
        old_receipt = cli.call("swatch", {"receipt": "recv-a-bad"})
        check(old_receipt["status"] == "beat_mismatch"
              and old_receipt["masks"] == [1, 3, 0, 2],
              "旧拒收及其实际掩码可原样读回")

        print("\n  ── 使用新回件号提交与卡逐拍一致的实际信息 ──")
        good = cli.call("swatch-return", {
            "receipt": "recv-a-good", "job": JOB_TAMPER, "frame": FRAME,
            "operator": OPERATOR, "masks": [1, 2, 1, 2]})
        check(good["status"] == "accepted", "新回件逐拍一致后签收")
        print("\n  ── 第三次进程重启核对 ──")
        final_beats = cli.call("job-beats", {"job": JOB_TAMPER})
        print_beats("工单二 最终实收（新回件 recv-a-good）", final_beats)
        history2 = cli.call("job-swatches", {"job": JOB_TAMPER})
        statuses = [(r["receipt"], r["status"]) for r in history2["receipts"]]
        print(f"  回件历史: {statuses}")
        check(statuses == [("recv-a-bad", "beat_mismatch"), ("recv-a-good", "accepted")],
              "旧拒收与新签收回件同时保留")
        check(cli.call("swatch", {"receipt": "recv-a-bad"})["status"] == "beat_mismatch",
              "旧拒收在结案后仍能读回")
        diff = cli.call("swatch-diff", {"before": "recv-a-bad", "after": "recv-a-good"})
        check([change["pick"] for change in diff["changes"]] == [2, 3],
              "两份回件差异定位到第 2、3 拍", json.dumps(diff["changes"], ensure_ascii=False))
        final_job = cli.call("job", {"job": JOB_TAMPER})
        check(final_job["phase"] == "complete", "工单二结案")
        check(cli.call("job-check", {"job": JOB_TAMPER})["consistent"],
              "工单二链路校验一致")

        # ── 第 7 节：证据与可行性护栏 + 手工流程保留 ───────────────────
        section("第 7 节  证据不足 / 完整但不可行：可查原因，手工流程仍在")
        cli.call("scan-add", {"draft": DRAFT, "run": "sparse", "rows": [
            {"pick": 1, "shaft": "L", "patch": "only-cell", "event": "sparse-1", "ink": 1}]})
        sparse_plan = cli.call("auto-plan", {"draft": DRAFT, "run": "sparse"})
        print(f"  sparse 轮证据完整={sparse_plan['evidence']['complete']}，"
              f"缺口 {len(sparse_plan['evidence']['gaps'])} 处，blocker={sparse_plan['blocker']}")
        check(sparse_plan["feasible"] is False and sparse_plan["blocker"] == "evidence"
              and len(sparse_plan["evidence"]["gaps"]) == 7,
              "缺测位置被标记证据不足而非实测零")
        cli.expect_rejection("auto-card", {
            "card": "forbidden-sparse", "draft": DRAFT, "run": "sparse",
            "frame": FRAME, "maker": "teacher", "strategy": "pattern"}, "证据不足")
        manual_sparse = cli.call("punch-file", {
            "card": "manual-sparse", "draft": DRAFT, "run": "sparse", "frame": FRAME,
            "maker": "teacher", "pattern": [["L"], ["R"], ["L"], ["R"]]})
        check(manual_sparse["fit"]["unknown_cells"] == 7,
              "证据不足时既有手工打卡入口仍可保存卡（未知格不计误差）")

        cli.call("scan-add", {"draft": TIGHT_DRAFT, "run": "A", "rows": rows_a})
        tight_plan = cli.call("auto-plan", {"draft": TIGHT_DRAFT, "run": "A",
                                            "strategy": "pattern", "frame": FRAME})
        print(f"  零误差限稿 A 轮: feasible={tight_plan['feasible']} "
              f"blocker={tight_plan['blocker']} 最小误差={fraction_text(tight_plan['min_error'])}")
        print(f"  可查原因: {tight_plan['reason']}")
        check(tight_plan["blocker"] == "error_limit_exceeded"
              and tight_plan["min_error"] == {"num": 2, "den": 1},
              "完整数据但无卡满足 error_limit=0 时给出最小误差与原因")
        cli.expect_rejection("auto-card", {
            "card": "tight-auto", "draft": TIGHT_DRAFT, "run": "A", "frame": FRAME,
            "maker": "teacher", "strategy": "pattern"}, "error_limit")
        manual_tight = cli.call("punch-file", {
            "card": "manual-tight-a", "draft": TIGHT_DRAFT, "run": "A", "frame": FRAME,
            "maker": "teacher", "pattern": [["L"], ["R"], ["L"], ["R"]]})
        check(manual_tight["fit"]["abs_error"] == {"num": 2, "den": 1},
              "不可行情形下手工卡仍可签发并如实记录误差 2/1")

        # ── 第 8 节：接入方式一致性矩阵 ───────────────────────────────
        if not args.skip_matrix:
            matrix_summary = run_equivalence_matrix(workdir)

    except Exception as failure:
        print(f"\n❌ 示例中断: {type(failure).__name__}: {failure}", file=sys.stderr)
        (transcript_path).write_text(json.dumps(
            {"ledger": str(ledger), "fatal": f"{type(failure).__name__}: {failure}",
             "transcript": cli.transcript},
            ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  已保存中断前记录: {transcript_path}", file=sys.stderr)
        return 1

    passed = sum(1 for item in CHECKS if item["ok"])
    failed = [item for item in CHECKS if not item["ok"]]
    transcript_path.write_text(json.dumps(
        {"ledger": str(ledger), "checks": CHECKS,
         "equivalence": matrix_summary, "transcript": cli.transcript},
        ensure_ascii=False, indent=2), encoding="utf-8")

    section("示例结论")
    print(f"  检查项 {passed}/{len(CHECKS)} 通过；完整请求/响应 transcript: {transcript_path}")
    print(f"  持久账本（可继续用 CLI/HTTP 打开核对）: {ledger}")
    if failed:
        print("  失败项:")
        for item in failed:
            print(f"    - {item['label']}: {item['detail']}")
        print("AUTO_HANDOVER_EXAMPLE_FAILED")
        return 1
    print("  每拍提片、板位掩码、实发/实收、拒收与结案均已在真实账本中留痕。")
    print("AUTO_HANDOVER_EXAMPLE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
