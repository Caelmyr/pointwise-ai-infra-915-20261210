from pickcard.values import Invalid
from support import LoomCase


class TestDraft(LoomCase):
    def test_totals_must_agree_before_saving(self):
        with self.assertRaisesRegex(Invalid, "different totals"):
            self.draft(lifts=[1, 2])
        self.assertEqual(self.work("draft-index")["count"], 0)

    def test_integer_budget_rejects_bool_and_fractional_values(self):
        for picks in ([True, 1], [1.5, 1], [3, 0]):
            with self.subTest(picks=picks), self.assertRaises(Invalid):
                self.draft(picks=picks, lifts=[1, 1])

    def test_draft_reopen_has_reduced_fraction_and_original_order(self):
        self.draft(shafts=["R", "L"], error_limit={"num": 10, "den": 4})
        self.restart()
        draft = self.work("draft", draft="fleur")
        self.assertEqual(draft["error_limit"], {"num": 5, "den": 2})
        self.assertEqual(draft["shafts"], ["R", "L"])

    def test_grid_window_maps_explicit_pick_boundaries(self):
        self.draft()
        edge = self.work("draft-grid", draft="fleur", first_pick=3, last_pick=4)["cells"]
        self.assertEqual([(cell["pick"], cell["shaft"]) for cell in edge], [(3, "L"), (3, "R"), (4, "L"), (4, "R")])

    def test_fixed_full_sheds_reduce_discretionary_shaft_budget(self):
        self.draft(picks=[2, 0, 1, 1], lifts=[3, 1])
        rows = self.work("draft-shaft-windows", draft="fleur")["shaft_windows"]
        self.assertEqual(rows[0]["full_shed_picks"], [1])
        self.assertEqual(rows[0]["possible_picks"], [3, 4])
        self.assertEqual([row["discretionary_lifts"] for row in rows], [2, 0])

    def test_budget_diff_includes_new_shaft_and_shortened_pick_list(self):
        self.draft()
        self.draft(draft="rose", shafts=["R", "T"], picks=[0, 1, 1], lifts=[1, 1])
        diff = self.work("draft-diff", before="fleur", after="rose")
        self.assertEqual([row["pick"] for row in diff["pick_changes"]], [1, 4])
        self.assertEqual([row["shaft"] for row in diff["shaft_changes"]], ["L", "R", "T"])
