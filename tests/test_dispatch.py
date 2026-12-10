from concurrent.futures import ThreadPoolExecutor

from pickcard.values import Invalid
from support import LoomCase


class TestDispatch(LoomCase):
    def setUp(self):
        super().setUp()
        self.draft()
        self.frame()
        self.card()

    def test_job_replay_writes_one_journal_record(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = list(pool.map(lambda _: self.job(), range(12)))
        self.assertTrue(all(job == jobs[0] for job in jobs))
        with self.ledger.open() as (_, commits):
            self.assertEqual(commits, 4)
        self.assertEqual(self.work("job-queue")["jobs"], 1)

    def test_machine_can_read_job_slice_after_worker_reopens(self):
        issued = self.job()
        self.restart()
        handoff = self.work("job-card", job="morning", from_pick=3, rows=2)
        self.assertEqual([part["mask"] for part in handoff["punches"]], [1, 2])
        self.assertEqual(handoff["job"]["card_sha256"], issued["card_sha256"])

    def test_job_identity_cannot_be_assigned_to_another_technician(self):
        self.job()
        with self.assertRaisesRegex(Invalid, "another dispatch"):
            self.job(technician="other")

    def test_queue_and_shift_sheet_report_remaining_work(self):
        self.job()
        self.job(job="evening", technician="beth")
        self.swatch()
        pending = self.work("shift-sheet", frame="table")
        self.assertEqual(pending["people"], [{"technician": "beth", "jobs": ["evening"],
                                             "waiting_picks": 4, "lever_changes": 3}])
        self.assertEqual(self.work("job-queue", phase="complete")["jobs"], 1)

    def test_job_link_check_verifies_finish_and_card_binding(self):
        self.job()
        self.assertTrue(self.work("job-check", job="morning")["consistent"])
        self.swatch()
        self.restart()
        link = self.work("job-check", job="morning")
        self.assertTrue(link["receipt_belongs_to_job"] and link["receipt_is_accepted"])
        self.assertTrue(link["consistent"])

    def test_draft_progress_counts_completed_and_pending_picks(self):
        self.job()
        self.swatch()
        self.job(job="next")
        edition = self.work("draft-jobs", draft="fleur")["drafts"][0]
        self.assertEqual((edition["signed_jobs"], edition["pending_picks"], edition["finished_picks"]), (2, 4, 4))

    def test_crew_map_separates_remaining_work_and_finished_jobs(self):
        self.job()
        self.swatch()
        self.job(job="late")
        report = self.work("crew-map", technician="lyn", frame="table")
        self.assertEqual(report["floor"][0]["waiting"], ["late"])
        self.assertEqual(report["floor"][0]["finished"], ["morning"])
        self.assertEqual(report["floor"][0]["shed_changes_left"], 3)
