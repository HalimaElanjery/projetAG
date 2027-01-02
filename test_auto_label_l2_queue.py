import unittest

from auto_label_l2_queue import label


class AutoLabelTests(unittest.TestCase):
    def test_matching_evidence(self):
        self.assertEqual(label({"question": "Pression de fonctionnement C-310 ?",
                                "text": "Compresseur C-310. Pression de service : 8 bar."})[0], 1)

    def test_different_equipment(self):
        self.assertEqual(label({"question": "Pression de fonctionnement C-310 ?",
                                "text": "Pompe P-200. Pression de service : 6 bar."})[0], 0)

    def test_ambiguous_or_missing_evidence(self):
        self.assertIsNone(label({"question": "Pression de fonctionnement C-310 ?",
                                 "text": "Compresseur C-310. Puissance du moteur : 30 kW."})[0])
        self.assertIsNone(label({"question": "Pression de service ?", "text": "8 bar"})[0])


if __name__ == "__main__":
    unittest.main()
