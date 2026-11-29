import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radar.normalize import (  # noqa: E402
    AliasRegistry,
    display_name,
    is_code_like,
    is_plausible_molecule,
    normalize_name,
)


class NormalizeTests(unittest.TestCase):
    def test_strips_dose_and_form(self):
        self.assertEqual(normalize_name("Rilzabrutinib 200 mg tablets"), "rilzabrutinib")
        self.assertEqual(normalize_name("TLC-2716 Dose 1"), "tlc-2716")
        self.assertEqual(normalize_name("ENN0403 capsules, low dose"), "enn0403")

    def test_display_name_keeps_human_readable(self):
        self.assertEqual(display_name("iCM012 solution /mL"), "iCM012")
        self.assertEqual(display_name("Cannabidiol Oil"), "Cannabidiol")

    def test_code_detection(self):
        self.assertTrue(is_code_like("prn1008"))
        self.assertTrue(is_code_like("ab-1001"))
        self.assertFalse(is_code_like("nivolumab"))

    def test_rejects_descriptive_intervention(self):
        self.assertFalse(is_plausible_molecule("Receive abiraterone plus prednisone in the evening"))
        self.assertFalse(is_plausible_molecule("injection of dextrose 10% in retrodiscal tissues"))
        self.assertTrue(is_plausible_molecule("SCT650C"))


class DedupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self._testMethodName + "_registry.json")
        if self.tmp.exists():
            self.tmp.unlink()
        self.reg = AliasRegistry(self.tmp)

    def tearDown(self):
        if self.tmp.exists():
            self.tmp.unlink()

    def test_merges_by_development_code(self):
        first = self.reg.resolve("Rilzabrutinib", ["PRN1008/SAR444671"], "immunology")
        second = self.reg.resolve("PRN1008", [], "immunology")
        self.assertEqual(first.molecule_id, second.molecule_id)

    def test_does_not_merge_cotherapy_names(self):
        """otherNames часто содержит препарат сравнения — склеивать по нему нельзя."""
        nivo = self.reg.resolve("Nivolumab", ["Ipilimumab"], "oncology")
        ipi = self.reg.resolve("Ipilimumab", ["Nivolumab"], "oncology")
        self.assertNotEqual(nivo.molecule_id, ipi.molecule_id)

    def test_same_trial_combination_not_merged(self):
        a = self.reg.resolve("Sacituzumab Govitecan", ["Nivolumab"], "oncology")
        b = self.reg.resolve("Nivolumab", [], "oncology")
        self.assertNotEqual(a.molecule_id, b.molecule_id)

    def test_registry_is_stable_across_runs(self):
        first = self.reg.resolve("Ensartinib", ["X-396"], "oncology")
        self.reg.save()
        reloaded = AliasRegistry(self.tmp)
        second = reloaded.resolve("X-396", ["Ensartinib"], "oncology")
        self.assertEqual(first.molecule_id, second.molecule_id)


if __name__ == "__main__":
    unittest.main()
