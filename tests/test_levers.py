from pickcard.values import Invalid
from support import LoomCase


class TestLevers(LoomCase):
    def test_same_named_shaft_can_have_distinct_socket_index(self):
        self.frame()
        self.frame(frame="mirrored", slots=["R", "L"])
        output = self.work("frame-remap", first="table", second="mirrored", masks=[1, 2, 3, 0])
        self.assertEqual(output["masks"], [2, 1, 3, 0])
        self.assertEqual(output["bits"][0], {"shaft": "L", "from_bit": 0, "to_bit": 1})

    def test_machine_rejects_duplicate_shaft_slots(self):
        with self.assertRaisesRegex(Invalid, "repeats"):
            self.frame(slots=["L", "L"])
        self.assertEqual(self.work("frame-index")["found"], 0)

    def test_frame_fit_separates_capacity_and_missing_shaft(self):
        self.draft(picks=[2, 0, 1, 1], lifts=[2, 2])
        self.frame(frame="single", slots=["L"], max_open=1)
        self.frame(frame="plain", max_open=1)
        self.frame(frame="wide")
        output = self.work("draft-frame-fit", draft="fleur")
        self.assertEqual(output["ready"], ["wide"])
        self.assertEqual(output["plates"][1]["missing_shafts"], ["R"])
        self.assertEqual(output["plates"][0]["requested_open"], 2)

    def test_unknown_high_bit_and_booleans_are_rejected(self):
        self.frame()
        for masks in ([4], [-1], [True]):
            with self.subTest(masks=masks), self.assertRaises(Invalid):
                self.work("frame-decode", frame="table", masks=masks)

    def test_transition_reports_both_raise_and_lower_without_repeated_holds(self):
        self.frame()
        row = self.work("frame-motion", frame="table", masks=[1, 1, 2, 0])
        self.assertEqual([step["pick"] for step in row["actions"]], [1, 3, 4])
        self.assertEqual(row["actions"][1]["raised"], ["R"])
        self.assertEqual(row["actions"][1]["lowered"], ["L"])
        self.assertEqual(row["lift_movements"], 4)

    def test_plate_identity_is_immutable_across_restart(self):
        first = self.frame()
        self.restart()
        with self.assertRaisesRegex(Invalid, "different plate"):
            self.frame(slots=["R", "L"])
        self.assertEqual(self.work("frame", frame="table"), first)

    def test_repeat_cycle_includes_wrap_from_last_to_first_pick(self):
        self.frame()
        repeat = self.work("frame-cycle", frame="table", masks=[1, 1, 2], cycles=3)
        self.assertEqual(repeat["transition_picks"], 6)
        self.assertEqual([slot["movements"] for slot in repeat["slot_movements"]], [6, 6])
