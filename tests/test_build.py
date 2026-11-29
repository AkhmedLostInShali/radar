import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radar.build import aggregate_molecules, build_events  # noqa: E402
from radar.normalize import AliasRegistry  # noqa: E402
from radar.sources.base import SourceResult  # noqa: E402


def study(nct, name, other_names=None, phase="PHASE2", study_type="INTERVENTIONAL", conditions=None, itype="DRUG"):
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": f"Study of {name} in solid tumors"},
            "statusModule": {
                "overallStatus": "RECRUITING",
                "startDateStruct": {"date": "2025-09-01"},
                "studyFirstPostDateStruct": {"date": "2025-09-02"},
                "lastUpdatePostDateStruct": {"date": "2026-02-01"},
            },
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Acme Pharma", "class": "INDUSTRY"}},
            "conditionsModule": {"conditions": conditions or ["Non-small cell lung cancer"]},
            "designModule": {
                "studyType": study_type,
                "phases": [phase],
                "designInfo": {"allocation": "RANDOMIZED", "maskingInfo": {"masking": "DOUBLE"}},
                "enrollmentInfo": {"count": 120},
            },
            "armsInterventionsModule": {"interventions": [{"name": name, "type": itype, "otherNames": other_names or []}]},
            "descriptionModule": {"briefSummary": "A randomized study with overall survival endpoint."},
            "eligibilityModule": {"eligibilityCriteria": "Inclusion: adults"},
            "outcomesModule": {"primaryOutcomes": [{"measure": "Overall survival"}]},
            "contactsLocationsModule": {"locations": [{"country": "United States"}]},
        }
    }


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self._testMethodName + "_registry.json")
        if self.tmp.exists():
            self.tmp.unlink()
        self.reg = AliasRegistry(self.tmp)

    def tearDown(self):
        if self.tmp.exists():
            self.tmp.unlink()

    def test_builds_events_and_merges_codes(self):
        result = SourceResult(
            source="clinicaltrials_gov",
            geography="US",
            status="live",
            records=[
                study("NCT1", "Rilzabrutinib", ["PRN1008"]),
                study("NCT2", "PRN1008"),
            ],
        )
        frame, events = build_events("test", [result], self.reg)
        self.assertEqual(len(events), 2)
        self.assertEqual(len({e.molecule_id for e in events}), 1)
        molecules = aggregate_molecules(events)
        self.assertEqual(len(molecules), 1)
        self.assertEqual(molecules[0].n_events, 2)
        self.assertEqual(len(frame), 2)

    def test_skips_devices_and_non_interventional(self):
        result = SourceResult(
            source="clinicaltrials_gov",
            geography="US",
            status="live",
            records=[
                study("NCT3", "Spinal Stimulator", itype="DEVICE"),
                study("NCT4", "Some Drug", study_type="OBSERVATIONAL"),
                study("NCT5", "Real Molecule"),
            ],
        )
        _, events = build_events("test", [result], self.reg)
        self.assertEqual([e.registry_id for e in events], ["NCT5"])

    def test_extraction_captures_design_and_endpoints(self):
        result = SourceResult(
            source="clinicaltrials_gov",
            geography="US",
            status="live",
            records=[study("NCT6", "Testmab")],
        )
        _, events = build_events("test", [result], self.reg)
        extraction = events[0].extraction
        self.assertIn("overall_survival", extraction["endpoints"])
        self.assertTrue(extraction["design_flags"]["randomized"])
        self.assertIn("fields_present", extraction)

    def test_event_id_is_stable_and_unique_within_slice(self):
        result = SourceResult(
            source="clinicaltrials_gov",
            geography="US",
            status="live",
            records=[study("NCT7", "A"), study("NCT8", "B")],
        )
        _, events = build_events("test", [result], self.reg)
        ids = [e.event_id for e in events]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all("NCT7" in i or "NCT8" in i for i in ids))


if __name__ == "__main__":
    unittest.main()
