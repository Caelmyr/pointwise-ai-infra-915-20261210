from pickcard.values import Invalid
from support import LoomCase, tile


class TestTiles(LoomCase):
    def setUp(self):
        super().setUp()
        self.draft()

    def test_padding_does_not_add_a_scan_record(self):
        result = self.scan(None, None)
        self.assertEqual(result["padding"], 2)
        self.assertEqual(self.work("scan-runs", draft="fleur")["batches"], [])

    def test_replay_is_idempotent_with_conflicting_payload_rejected_atomically(self):
        row = tile()
        self.scan(row)
        self.assertEqual(self.scan(None, row)["replayed_events"], 1)
        with self.assertRaisesRegex(Invalid, "first copy"):
            self.scan(tile(patch="b"), dict(row, ink=0))
        trace = self.work("scan-trace", draft="fleur", run="sample")
        self.assertEqual(trace["matching"], 1)

    def test_retake_cannot_spend_a_second_physical_denominator(self):
        self.scan(tile(), tile(event="fresh"), tile(event="blurry", usable=False, ink=0))
        records = self.work("scan-patches", draft="fleur", run="sample")["patches"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["sources"], ["1-L-a", "fresh"])
        self.assertEqual(records[0]["masked"], 1)

    def test_same_event_id_in_separate_runs_is_isolated(self):
        self.scan(tile(ink=1))
        self.scan(tile(ink=0), run="again")
        self.restart()
        for name, expected in (("sample", 1), ("again", 0)):
            with self.subTest(run=name):
                self.assertEqual(self.work("scan-patches", draft="fleur", run=name)["patches"][0]["ink"], expected)

    def test_conflict_and_mask_remain_visible_to_rescan(self):
        self.scan(tile(), tile(event="conflict", ink=0), tile(patch="b", usable=False))
        output = self.work("scan-retakes", draft="fleur", run="sample")
        self.assertEqual(output["outstanding"], 2)
        self.assertEqual([row["cause"] for row in output["retakes"]], ["conflict", "masked"])

    def test_ingest_rejects_cells_outside_draft_geometry(self):
        for row in (tile(pick=5), tile(shaft="P")):
            with self.subTest(row=row), self.assertRaisesRegex(Invalid, "outside this draft"):
                self.scan(row)
        self.assertEqual(self.work("scan-work", draft="fleur", run="sample")["no_usable"], 0)
