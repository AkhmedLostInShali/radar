import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factories import make_event, make_molecule  # noqa: E402

from radar.diff import diff_slices  # noqa: E402


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.a = make_molecule()
        self.ev_a = make_event()

    def test_detects_phase_up_and_new_trials(self):
        b = make_molecule(
            max_phase="2/3",
            n_events=2,
            events=["NCT00000001", "NCT00000002"],
            n_trials_by_country={"United States": 2, "Japan": 1},
            last_event_date="2026-10-01",
        )
        ev_b = make_event()
        ev_new = make_event(event_id="clinicaltrials_gov:NCT00000002:2026-10-01", registry_id="NCT00000002")
        out = diff_slices("A", "B", [self.a], [b], [self.ev_a], [ev_b, ev_new])
        self.assertEqual(out["summary"]["new_molecules"], 0)
        self.assertEqual(out["summary"]["new_events"], 1)
        change = out["changes"][0]["changes"]
        self.assertEqual(change["phase_up"]["to"], "2/3")
        self.assertEqual(change["new_trials"], 1)
        self.assertIn("Japan", change["new_countries"])

    def test_marks_new_molecule(self):
        b = make_molecule(molecule_id="mol_new", display_name="Newmab")
        out = diff_slices("A", "B", [self.a], [b], [self.ev_a], [])
        self.assertEqual(out["summary"]["new_molecules"], 1)
        self.assertEqual(b.delta["kind"], "new_molecule")

    def test_negative_status_is_flagged(self):
        b = make_molecule(statuses={"TERMINATED": 1})
        ev_b = make_event(status="TERMINATED", event_id="clinicaltrials_gov:NCT00000001:2026-09-01")
        out = diff_slices("A", "B", [self.a], [b], [self.ev_a], [ev_b])
        self.assertEqual(out["changes"][0]["changes"]["negative_status"], "TERMINATED")

    def test_disappeared_molecules(self):
        out = diff_slices("A", "B", [self.a], [], [self.ev_a], [])
        self.assertEqual(out["summary"]["disappeared_molecules"], 1)


if __name__ == "__main__":
    unittest.main()
