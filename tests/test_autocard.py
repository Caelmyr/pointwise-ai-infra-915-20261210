import random

from pickcard.values import Invalid
from support import LoomCase, tile

SAMPLE_DRAFT = dict(draft="sample-band", title="教学织带小样", shafts=["L", "R"],
                    picks=[1, 1, 1, 1], lifts=[2, 2], error_limit={"num": 4, "den": 1})
A_COUNTS = [6, 2, 6, 2]   # A 轮各拍 L 的提经（深读）小格数，每位置 8 个有效小格
B_COUNTS = [5, 5, 5, 1]   # B 轮


def sample_rows(counts_l, run, *, extras=True):
    """构造一轮扫描：每个 (拍, 片) 恰有 8 个独立有效小格。

    额外加入同一小格的一致复读事件（只贡献一次）与不可用读数（忽略），
    以覆盖事件身份去重与证据过滤；R 始终是 L 的补数。
    """
    rows = []
    for pick in range(1, 5):
        for shaft, dark in (("L", counts_l[pick - 1]), ("R", 8 - counts_l[pick - 1])):
            for index in range(8):
                ink = 1 if index < dark else 0
                patch = f"cell-{pick}-{shaft}-{index}"
                event = f"evt-{run}-{pick}-{shaft}-{index}"
                rows.append({"pick": pick, "shaft": shaft, "patch": patch,
                             "event": event, "ink": ink})
                if extras and index == 0:
                    # 同一物理小格的第二次有效读数，且与首次一致。
                    rows.append({"pick": pick, "shaft": shaft, "patch": patch,
                                 "event": event + "-reread", "ink": ink})
                if extras and index == 7:
                    # 不可用读数，即使墨迹不同也不得进入分母或引发冲突。
                    rows.append({"pick": pick, "shaft": shaft, "patch": patch,
                                 "event": event + "-unusable", "ink": 1 - ink, "usable": False})
    return rows


class TestAutoCardScenario(LoomCase):
    def setUp(self):
        super().setUp()
        self.work("draft-save", **SAMPLE_DRAFT)
        self.work("frame-install", frame="board", label="教学开口板",
                  slots=["L", "R"], max_open=2)

    def plan(self, run, strategy="pattern", frame="board"):
        return self.work("auto-plan", draft="sample-band", run=run,
                         strategy=strategy, frame=frame)

    def ingest_a(self, run="A"):
        self.work("scan-add", draft="sample-band", run=run, rows=sample_rows(A_COUNTS, run))

    def test_round_a_pattern_card_is_unique_error_optimum(self):
        self.ingest_a()
        plan = self.plan("A", "pattern")
        self.assertTrue(plan["feasible"])
        selected = plan["selected"]
        self.assertEqual(selected["pattern"], [["L"], ["R"], ["L"], ["R"]])
        self.assertEqual(selected["masks"], [1, 2, 1, 2])
        self.assertEqual(selected["abs_error"], {"num": 2, "den": 1})
        self.assertEqual(selected["switches"], 3)
        # 六个双向预算卡全部枚举；仅 R,L,R,L（误差 6）超出误差限 4。
        self.assertEqual(len(plan["candidates"]), 6)
        within = [c for c in plan["candidates"] if c["within_limit"]]
        self.assertEqual(len(within), 5)
        worst = plan["candidates"][-1]
        self.assertEqual(worst["pattern"], [["R"], ["L"], ["R"], ["L"]])
        self.assertEqual(worst["abs_error"], {"num": 6, "den": 1})
        self.assertFalse(worst["within_limit"])
        # 各格绝对差之和恰好等于总误差（精确分数）。
        summed = sum((item["error"]["num"] / item["error"]["den"]
                      for item in selected["cell_errors"]), 0.0)
        self.assertAlmostEqual(summed, 2.0)
        self.assertEqual(len(selected["cell_errors"]), 8)

    def test_round_a_motion_strategy_uses_deterministic_tie_break(self):
        self.ingest_a()
        motion = self.plan("A", "motion")
        self.assertEqual(motion["selected"]["pattern"], [["L"], ["L"], ["R"], ["R"]])
        self.assertEqual(motion["selected"]["masks"], [1, 1, 2, 2])
        self.assertEqual(motion["selected"]["switches"], 1)
        self.assertEqual(motion["selected"]["abs_error"], {"num": 4, "den": 1})
        tied = [c["pattern"] for c in motion["candidates"]
                if c["switches"] == 1 and c["within_limit"]]
        self.assertIn([["R"], ["R"], ["L"], ["L"]], tied)
        self.assertIn("字典序最小", motion["tie_break"])

    def test_round_b_budget_trap_and_three_equal_error_cards(self):
        self.ingest_a()
        self.work("scan-add", draft="sample-band", run="B", rows=sample_rows(B_COUNTS, "B"))
        plan = self.plan("B", "pattern")
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["selected"]["pattern"], [["L"], ["L"], ["R"], ["R"]])
        self.assertEqual(plan["selected"]["abs_error"], {"num": 3, "den": 1})
        self.assertEqual(plan["selected"]["switches"], 1)
        within = [c for c in plan["candidates"] if c["within_limit"]]
        self.assertEqual(len(within), 3)
        self.assertTrue(all(c["abs_error"] == {"num": 3, "den": 1} for c in within))
        # 逐拍独立取占空较高者得到 L,L,L,R：L 总提起 3 次，违反 [2,2] 预算。
        greedy = [["L"], ["L"], ["L"], ["R"]]
        self.assertNotIn(greedy, [c["pattern"] for c in plan["candidates"]])
        # 两轮行、列与全图总量相同。
        da = self.work("density", draft="sample-band", run="A", detail=True)
        db = self.work("density", draft="sample-band", run="B", detail=True)
        for report in (da, db):
            self.assertEqual(report["overview"]["patch_occupancy"], {"num": 1, "den": 2})
            self.assertEqual([m["dark_patches"] for m in report["per_pick"]], [8, 8, 8, 8])
            self.assertEqual([m["dark_patches"] for m in report["per_shaft"]], [16, 16])
        a_l = [cell for cell in da["cells"] if cell["shaft"] == "L"]
        self.assertEqual([cell["fraction"] for cell in a_l],
                         [{"num": 3, "den": 4}, {"num": 1, "den": 4},
                          {"num": 3, "den": 4}, {"num": 1, "den": 4}])
        b_l = [cell for cell in db["cells"] if cell["shaft"] == "L"]
        self.assertEqual([cell["fraction"] for cell in b_l],
                         [{"num": 5, "den": 8}, {"num": 5, "den": 8},
                          {"num": 5, "den": 8}, {"num": 1, "den": 8}])

    def test_ingestion_modes_agree_on_scores_feasibility_and_signed_card(self):
        canonical = sample_rows(A_COUNTS, "modes")
        styles = {}
        styles["batch"] = canonical
        styles["shuffled"] = random.Random(20261210).shuffle(canonical) or canonical
        # 逐条接入：每个事件一次入站。
        for index, row in enumerate(canonical):
            self.work("scan-add", draft="sample-band", run="tick", rows=[row])
        # 微批 + null 补齐。
        for start in range(0, len(canonical), 11):
            self.work("scan-add", draft="sample-band", run="micro",
                      rows=[None] + canonical[start:start + 11] + [None])
        # 按拍分块（每拍 20 条），块间带补齐。
        for chunk in (canonical[0:20], canonical[20:40], canonical[40:60], canonical[60:80]):
            self.work("scan-add", draft="sample-band", run="pickchunks", rows=[None] + chunk)
        self.work("scan-add", draft="sample-band", run="batch", rows=canonical)
        self.work("scan-add", draft="sample-band", run="shuffled", rows=list(canonical))

        plans = {}
        cards = {}
        for run in ("tick", "micro", "pickchunks", "batch", "shuffled"):
            plans[run] = self.plan(run, "pattern")
            signed = self.work("auto-card", card=f"card-{run}", draft="sample-band", run=run,
                               frame="board", maker="teacher", strategy="pattern")
            cards[run] = signed["card"]
        baseline = plans["batch"]
        for run, plan in plans.items():
            with self.subTest(run=run):
                self.assertEqual(plan, baseline)
                self.assertEqual(cards[run]["pattern"], cards["batch"]["pattern"])
                self.assertEqual(cards[run]["fit"]["abs_error"], cards["batch"]["fit"]["abs_error"])
                self.assertEqual(cards[run]["mechanical"]["masks"],
                                 cards["batch"]["mechanical"]["masks"])
                self.assertEqual(cards[run]["mechanical"]["switches"],
                                 cards["batch"]["mechanical"]["switches"])
        self.restart()
        for run in ("tick", "micro", "pickchunks", "batch", "shuffled"):
            again = self.work("auto-card-view", card=f"card-{run}")
            self.assertEqual(again["strategy"], "pattern")
            self.assertEqual(again["selected"]["masks"], [1, 2, 1, 2])

    def test_missing_evidence_blocks_auto_sign_but_manual_flow_remains(self):
        self.work("scan-add", draft="sample-band", run="sparse",
                  rows=[tile(pick=1, shaft="L", patch="only", event="sparse-1", ink=1)])
        plan = self.plan("sparse")
        self.assertFalse(plan["feasible"])
        self.assertEqual(plan["blocker"], "evidence")
        self.assertEqual(len(plan["evidence"]["gaps"]), 7)
        with self.assertRaisesRegex(Invalid, "证据不足"):
            self.work("auto-card", card="forbidden", draft="sample-band", run="sparse",
                      frame="board", maker="teacher", strategy="pattern")
        manual = self.work("punch-file", card="manual-sparse", draft="sample-band", run="sparse",
                           frame="board", maker="teacher", pattern=[["L"], ["R"], ["L"], ["R"]])
        self.assertEqual(manual["fit"]["unknown_cells"], 7)
        self.assertEqual(self.work("card-index")["cards"][0]["card"], "manual-sparse")

    def test_conflicting_patch_is_removed_and_reported_separately(self):
        rows = [tile(pick=1, shaft="L", patch="good", event="good-1", ink=1),
                tile(pick=1, shaft="L", patch="conf", event="conf-1", ink=1),
                tile(pick=1, shaft="L", patch="conf", event="conf-2", ink=0)]
        self.work("scan-add", draft="sample-band", run="conflict", rows=rows)
        disputes = self.work("scan-disputes", draft="sample-band", run="conflict")
        self.assertEqual(disputes["count"], 1)
        self.assertEqual(disputes["conflicts"][0]["patch"], "conf")
        cell = self.work("density", draft="sample-band", run="conflict", detail=True)["cells"][0]
        self.assertEqual((cell["dark"], cell["count"], cell["conflict"], cell["fraction"]),
                         (1, 1, 1, {"num": 1, "den": 1}))

    def test_complete_data_over_limit_has_queryable_reason_and_manual_card(self):
        self.work("draft-save", draft="tight-band", title="零误差限", shafts=["L", "R"],
                  picks=[1, 1, 1, 1], lifts=[2, 2], error_limit={"num": 0, "den": 1})
        self.work("scan-add", draft="tight-band", run="A", rows=sample_rows(A_COUNTS, "A"))
        plan = self.work("auto-plan", draft="tight-band", run="A",
                         strategy="pattern", frame="board")
        self.assertFalse(plan["feasible"])
        self.assertEqual(plan["blocker"], "error_limit_exceeded")
        self.assertEqual(plan["min_error"], {"num": 2, "den": 1})
        with self.assertRaisesRegex(Invalid, "error_limit"):
            self.work("auto-card", card="tight-auto", draft="tight-band", run="A",
                      frame="board", maker="teacher", strategy="pattern")
        manual = self.work("punch-file", card="manual-tight", draft="tight-band", run="A",
                           frame="board", maker="teacher", pattern=[["L"], ["R"], ["L"], ["R"]])
        self.assertEqual(manual["fit"]["abs_error"], {"num": 2, "den": 1})

    def test_extreme_ratios_are_hard_punches_and_contradiction_is_reported(self):
        self.work("scan-add", draft="sample-band", run="extreme",
                  rows=sample_rows([8, 0, 8, 0], "extreme"))
        plan = self.plan("extreme")
        self.assertTrue(plan["feasible"])
        self.assertEqual(len(plan["candidates"]), 1)
        self.assertEqual(plan["selected"]["pattern"], [["L"], ["R"], ["L"], ["R"]])
        self.assertEqual(plan["selected"]["abs_error"], {"num": 0, "den": 1})
        signed = self.work("auto-card", card="extreme-card", draft="sample-band", run="extreme",
                           frame="board", maker="teacher", strategy="pattern")
        self.assertEqual(signed["card"]["fit"]["abs_error"], {"num": 0, "den": 1})

        self.work("scan-add", draft="sample-band", run="forced-conflict",
                  rows=sample_rows([8, 8, 8, 0], "fc"))
        broken = self.plan("forced-conflict")
        self.assertFalse(broken["feasible"])
        self.assertEqual(broken["blocker"], "budget_or_forced_conflict")

    def test_full_handover_narrative_reject_then_replace_receipt_after_restart(self):
        # A 轮分两批微批录入，含 null 补齐与事件重放。
        all_rows = sample_rows(A_COUNTS, "A")
        self.work("scan-add", draft="sample-band", run="A", rows=[None] + all_rows[:40])
        self.work("scan-add", draft="sample-band", run="A", rows=all_rows[40:] + [None])
        replay = self.work("scan-add", draft="sample-band", run="A", rows=[all_rows[0], all_rows[5]])
        self.assertGreaterEqual(replay["replayed_events"], 1)

        signed = self.work("auto-card", card="sample-a-pattern", draft="sample-band", run="A",
                           frame="board", maker="weave-teacher", strategy="pattern",
                           note="选定贴纹样策略；同误差按切换与字典序签卡")
        card = signed["card"]
        self.assertEqual(card["pattern"], [["L"], ["R"], ["L"], ["R"]])
        self.assertEqual(card["mechanical"]["masks"], [1, 2, 1, 2])
        self.assertEqual(card["fit"]["abs_error"], {"num": 2, "den": 1})
        self.assertEqual(card["mechanical"]["switches"], 3)
        # 重放同一签卡请求返回同一卡与指纹。
        again = self.work("auto-card", card="sample-a-pattern", draft="sample-band", run="A",
                          frame="board", maker="weave-teacher", strategy="pattern")
        self.assertEqual(again["card"]["card_sha256"], card["card_sha256"])
        self.assertEqual(self.work("auto-cards")["count"], 1)

        # 工单一：正常工位读卡、按卡回传正确四拍，重启后结案并逐拍核对。
        self.work("weave-issue", job="job-a-ok", card="sample-a-pattern", technician="min")
        handoff = self.work("job-card", job="job-a-ok")
        self.assertEqual([p["mask"] for p in handoff["punches"]], [1, 2, 1, 2])
        accepted = self.work("swatch-return", receipt="recv-a-ok", job="job-a-ok",
                             frame="board", operator="min", masks=[1, 2, 1, 2])
        self.assertEqual(accepted["status"], "accepted")
        self.restart()
        self.assertEqual(self.work("job", job="job-a-ok")["phase"], "complete")
        beats = self.work("job-beats", job="job-a-ok")
        self.assertTrue(beats["all_beats_match"])
        self.assertEqual([b["planned_mask"] for b in beats["beats"]], [1, 2, 1, 2])
        self.assertEqual([b["actual_mask"] for b in beats["beats"]], [1, 2, 1, 2])
        self.assertEqual(self.work("swatch-grid", receipt="recv-a-ok")["rows"],
                         ["#.", ".#", "#.", ".#"])
        self.assertTrue(self.work("job-check", job="job-a-ok")["consistent"])

        # 工单二：同卡另起；选相邻且原提不同片的第 2(R)、3(L) 拍做守恒破坏。
        self.work("weave-issue", job="job-a-tamper", card="sample-a-pattern", technician="min")
        bad = self.work("swatch-return", receipt="recv-a-bad", job="job-a-tamper",
                        frame="board", operator="min", masks=[1, 3, 0, 2])
        self.assertEqual(bad["status"], "beat_mismatch")
        self.assertEqual(bad["rejection"]["empty_shed_picks"], [3])
        self.assertEqual(bad["rejection"]["wide_shed_picks"],
                         [{"pick": 2, "shafts": ["L", "R"]}])
        self.assertTrue(bad["rejection"]["marginals_agree"])
        self.assertIn("第 2 拍", bad["rejection"]["message"])
        self.assertIn("第 3 拍", bad["rejection"]["message"])
        job = self.work("job", job="job-a-tamper")
        self.assertEqual(job["phase"], "waiting")
        self.assertEqual(job["review"]["state"], "pending_verification")
        self.restart()
        # 重启后旧拒收与实际迹仍可读，工单仍待验。
        persisted = self.work("job-swatches", job="job-a-tamper")
        self.assertEqual(persisted["phase"], "waiting")
        self.assertEqual([r["receipt"] for r in persisted["receipts"]], ["recv-a-bad"])
        old = self.work("swatch", receipt="recv-a-bad")
        self.assertEqual(old["status"], "beat_mismatch")
        check = self.work("swatch-check", receipt="recv-a-bad")
        self.assertEqual(check["empty_shed_picks"], [3])
        self.assertEqual(check["wide_shed_picks"], [{"pick": 2, "shafts": ["L", "R"]}])

        # 新回件号提交逐拍一致的实际信息后才结案；旧拒收继续可读。
        good = self.work("swatch-return", receipt="recv-a-good", job="job-a-tamper",
                         frame="board", operator="min", masks=[1, 2, 1, 2])
        self.assertEqual(good["status"], "accepted")
        self.restart()
        final_beats = self.work("job-beats", job="job-a-tamper")
        self.assertEqual(final_beats["receipt"], "recv-a-good")
        self.assertTrue(final_beats["all_beats_match"])
        history = self.work("job-swatches", job="job-a-tamper")
        self.assertEqual([(r["receipt"], r["status"]) for r in history["receipts"]],
                         [("recv-a-bad", "beat_mismatch"), ("recv-a-good", "accepted")])
        self.assertEqual(self.work("swatch", receipt="recv-a-bad")["status"], "beat_mismatch")
        diff = self.work("swatch-diff", before="recv-a-bad", after="recv-a-good")
        self.assertEqual([change["pick"] for change in diff["changes"]], [2, 3])
        self.assertEqual(self.work("job", job="job-a-tamper")["phase"], "complete")
        self.assertTrue(self.work("job-check", job="job-a-tamper")["consistent"])
