from pickcard.values import Invalid
from support import LoomCase


class TestSwatches(LoomCase):
    def setUp(self):
        super().setUp()
        self.draft()
        self.frame()
        self.card()
        self.job()

    def test_correct_swatch_closes_job_and_keeps_raw_lift_areas(self):
        finished = self.swatch()
        self.assertEqual(finished["status"], "accepted")
        self.restart()
        persisted = self.work("job-swatches", job="morning")
        self.assertEqual(persisted["phase"], "complete")
        self.assertEqual(persisted["receipts"], [finished])
        self.assertEqual(self.work("swatch-grid", receipt="trace-1")["rows"], ["#.", ".#", "#.", ".#"])

    def test_marginal_failure_keeps_open_work_for_a_new_reading(self):
        bad = self.swatch(masks=[1, 1, 1, 2])
        self.assertEqual(bad["status"], "totals_mismatch")
        self.restart()
        self.assertEqual(self.work("job", job="morning")["phase"], "waiting")
        self.swatch(receipt="new")
        comparison = self.work("swatch-diff", before="trace-1", after="new")
        self.assertEqual(comparison["changes"], [{"pick": 2, "before": 1, "after": 2}])

    def test_different_mask_length_cannot_complete_even_when_totals_agree(self):
        marks = self.swatch(masks=[1, 2, 1, 2, 0])
        self.assertTrue(marks["inspection"]["shaft_totals_match"])
        self.assertFalse(marks["inspection"]["pick_count_match"])
        self.assertEqual(marks["status"], "totals_mismatch")

    def test_receipt_replay_is_stable_even_after_job_is_complete(self):
        first = self.swatch()
        self.restart()
        self.assertEqual(first, self.swatch())
        with self.assertRaisesRegex(Invalid, "different trace"):
            self.swatch(operator="other")
        self.assertEqual(self.work("swatch-register")["archive"]["receipts"], 1)

    def test_frame_is_bound_to_the_issued_job(self):
        self.frame(frame="mirrored", slots=["R", "L"])
        with self.assertRaisesRegex(Invalid, "different lever plate"):
            self.swatch(frame="mirrored")
        self.assertEqual(self.work("job", job="morning")["phase"], "waiting")

    def test_plate_summary_can_exclude_rejected_readings(self):
        self.swatch(masks=[1, 1, 1, 2])
        self.swatch(receipt="two")
        usage = self.work("plate-receipts", frame="table", accepted_only=True)
        self.assertEqual(usage["archive"]["receipts"], 1)
        self.assertEqual(usage["actual_use"]["shafts"], [{"shaft": "L", "lifts": 2}, {"shaft": "R", "lifts": 2}])

    def test_swatches_keep_diagnostic_for_empty_aperture(self):
        failed = self.swatch(masks=[1, 0, 1, 2])
        self.assertEqual(failed["status"], "totals_mismatch")
        check = self.work("swatch-check", receipt="trace-1")
        self.assertEqual(check["empty_shed_picks"], [2])
        self.assertFalse(check["marginals_agree"])

    def test_marginal_conserving_beat_error_is_rejected_and_waits_for_new_receipt(self):
        # 卡为 [L,R,L,R] 掩码 [1,2,1,2]；把相邻的第 2(R)、3(L) 拍改成
        # 第 2 拍 L+R 同提(3)、第 3 拍全不提(0)，左右总数与拍数仍守恒。
        bad = self.swatch(receipt="trace-bad", masks=[1, 3, 0, 2])
        self.assertEqual(bad["status"], "beat_mismatch")
        self.assertTrue(bad["rejection"]["marginals_agree"])
        self.assertEqual(bad["rejection"]["empty_shed_picks"], [3])
        self.assertEqual(bad["rejection"]["wide_shed_picks"],
                         [{"pick": 2, "shafts": ["L", "R"]}])
        self.assertEqual(self.work("job", job="morning")["phase"], "waiting")
        self.assertEqual(self.work("job", job="morning")["review"]["state"],
                         "pending_verification")
        self.restart()
        self.assertEqual(self.work("swatch", receipt="trace-bad")["status"], "beat_mismatch")
        good = self.swatch(receipt="trace-good")
        self.assertEqual(good["status"], "accepted")
        self.assertEqual(self.work("job", job="morning")["phase"], "complete")
        beats = self.work("job-beats", job="morning")
        self.assertEqual([row["actual_mask"] for row in beats["beats"]], [1, 2, 1, 2])
        self.assertTrue(beats["all_beats_match"])
        self.assertEqual(self.work("swatch", receipt="trace-bad")["status"], "beat_mismatch")
