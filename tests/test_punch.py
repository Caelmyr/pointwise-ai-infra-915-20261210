from pickcard.values import Invalid
from support import LoomCase, tile


class TestPunch(LoomCase):
    def setUp(self):
        super().setUp()
        self.draft()
        self.frame()

    def test_manual_card_obeys_budgets_on_both_dimensions(self):
        with self.assertRaisesRegex(Invalid, "shaft lift budget"):
            self.card(pattern=[["L"], ["R"], ["L"], ["L"]])
        with self.assertRaisesRegex(Invalid, "shed budget"):
            self.card(pattern=[["L", "R"], [], ["L"], ["R"]])
        self.assertEqual(self.work("card-index")["cards"], [])

    def test_card_error_is_exact_with_observed_and_unmeasured_cells(self):
        self.scan(tile(), tile(patch="p2", ink=0), tile(patch="p3", ink=0), tile(shaft="R", ink=0))
        row = self.card()
        self.assertEqual(row["fit"]["abs_error"], {"num": 2, "den": 3})
        self.assertEqual((row["fit"]["measured_cells"], row["fit"]["unknown_cells"]), (2, 6))

    def test_card_replay_retains_snapshot_even_if_new_scans_arrive(self):
        old = self.card()
        self.scan(tile())
        self.restart()
        self.assertEqual(self.card(), old)
        with self.assertRaisesRegex(Invalid, "another punch"):
            self.card(pattern=[["L"], ["L"], ["R"], ["R"]])

    def test_materialized_card_punches_keep_plate_mask_and_order(self):
        self.frame(frame="other", slots=["R", "L"])
        detail = self.card(frame="other")
        window = self.work("card-rows", card="fleur-1", from_pick=2, rows=2)
        self.assertEqual(window["card_sha256"], detail["card_sha256"])
        self.assertEqual(window["picks"], [{"pick": 2, "lift": ["R"], "mask": 1}, {"pick": 3, "lift": ["L"], "mask": 2}])

    def test_hold_report_and_difference_measure_movement(self):
        a = self.card()
        b = self.card(card="grouped", pattern=[["L"], ["L"], ["R"], ["R"]])
        self.assertEqual((a["mechanical"]["switches"], b["mechanical"]["switches"]), (3, 1))
        dwell = self.work("card-dwell", card="grouped")
        self.assertEqual(dwell["longest_hold"], 2)
        delta = self.work("card-diff", before="fleur-1", after="grouped")
        self.assertEqual([row["pick"] for row in delta["different_picks"]], [2, 3])

    def test_unknown_shaft_is_rejected_even_at_correct_row_count(self):
        with self.assertRaisesRegex(Invalid, "outside this draft"):
            self.card(pattern=[["L"], ["T"], ["L"], ["R"]])

    def test_comparing_new_scan_does_not_mutate_a_filed_card(self):
        self.scan(tile(), tile(shaft="R", ink=0))
        first = self.card()
        self.scan(tile(ink=0), tile(shaft="R"), run="later")
        review = self.work("card-scan-review", card="fleur-1", run="later")
        self.assertEqual(review["difference"]["abs_error"], {"num": 2, "den": 1})
        self.assertEqual(review["details"][0]["unknown"], 0)
        self.assertEqual(self.work("card", card="fleur-1"), first)
