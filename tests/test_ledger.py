from pickcard.probes import bench, demo, fuzz
from support import LoomCase, tile


class TestLedger(LoomCase):
    def test_unfinished_record_is_replaced_by_next_complete_write(self):
        self.draft()
        with self.path.open("ab") as output:
            output.write(b"unfinished tail without end marker")
        self.restart()
        self.assertEqual(self.work("draft", draft="fleur")["title"], "Striped ribbon")
        self.scan(tile())
        self.assertNotIn(b"unfinished tail", self.path.read_bytes())
        self.assertEqual(self.work("scan-runs", draft="fleur")["batches"][0]["received_events"], 1)

    def test_checksum_disallows_a_complete_corrupt_record(self):
        self.draft()
        with self.path.open("ab") as output:
            output.write(b"wrong {\"drafts\":{}}\n")
        with self.assertRaisesRegex(OSError, "checksum"):
            self.work("draft", draft="fleur")

    def test_demo_runs_normal_punched_card_and_is_safe_to_replay(self):
        before = demo(self.ledger)
        self.restart()
        self.assertEqual(demo(self.ledger), before)
        self.assertEqual(before["swatch"]["status"], "accepted")

    def test_probe_counts_real_events_and_has_deterministic_fuzz(self):
        self.assertEqual(bench(16, 2)["patches"], 640)
        a = fuzz(9, 4)
        self.assertGreater(a["events"], 0)
        self.assertEqual(a, fuzz(9, 4))
