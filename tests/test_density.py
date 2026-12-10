from support import LoomCase, tile


class TestDensity(LoomCase):
    def setUp(self):
        super().setUp()
        self.draft()

    def get(self, run="sample"):
        return self.work("density", draft="fleur", run=run, detail=True)

    def test_masked_only_and_absent_are_not_observed_zeros(self):
        self.scan(tile(shaft="L", usable=False), tile(shaft="R", ink=0))
        actual = self.get()["cells"]
        self.assertEqual([(row["status"], row["fraction"]) for row in actual[:3]],
                         [("unresolved", None), ("measured", {"num": 0, "den": 1}), ("missing", None)])

    def test_real_denominator_is_weighted_by_accepted_cells(self):
        self.scan(tile(), tile(patch="b", ink=0), tile(patch="c", ink=0), tile(shaft="R"), None)
        overview = self.get()["overview"]
        self.assertEqual(overview["patch_occupancy"], {"num": 1, "den": 2})
        self.assertEqual(overview["cell_occupancy"], {"num": 4, "den": 3})

    def test_disagreeing_patch_excluded_from_effective_denominator(self):
        self.scan(tile(), tile(event="other", ink=0), tile(patch="fine"))
        row = self.get()["cells"][0]
        self.assertEqual((row["count"], row["conflict"], row["fraction"]), (1, 1, {"num": 1, "den": 1}))

    def test_batch_permutations_and_uneven_tail_are_equivalent(self):
        rows = [tile(patch=f"p{n}", ink=n % 2, usable=n != 3) for n in range(11)]
        self.scan(*rows)
        for block in (rows[7:], list(reversed(rows[:3])), rows[3:7]):
            self.scan(*block, None, run="chunked")
        self.scan(rows[0], run="chunked")
        self.assertEqual(self.get()["cells"], self.get("chunked")["cells"])
        self.assertEqual(self.get()["overview"]["patches_seen"], 10)

    def test_no_samples_produce_explicit_empty_summary(self):
        result = self.get()["overview"]
        self.assertIsNone(result["patch_occupancy"])
        self.assertIsNone(result["cell_occupancy"])
        self.assertEqual(result["empty_cells"], 8)

    def test_run_delta_requires_two_measured_cells(self):
        self.scan(tile(ink=1), tile(shaft="R"))
        self.scan(tile(ink=0), run="changed")
        result = self.work("density-cell-diff", draft="fleur", before="sample", after="changed")
        self.assertEqual(result["changed"], 1)
        self.assertEqual(result["cells"][0]["delta"], {"num": -1, "den": 1})
        self.assertIsNone(result["cells"][1]["delta"])
