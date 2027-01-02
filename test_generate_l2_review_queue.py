import unittest

from generate_l2_review_queue import make_queue


class ReviewQueueTests(unittest.TestCase):
    def test_pairs_remain_pending_and_unique(self):
        rows = [{"question": "Quelle pression ?", "source_annotation": {"suggested_pages": [["a.pdf", 1]]},
                 "candidates": [{"document": "a.pdf", "page": 1, "text": "8 bar"},
                                {"document": "b.pdf", "page": 1, "text": "Autre texte"}]}]
        pairs, questions, pages, total = make_queue(rows, 2)
        self.assertEqual((questions, pages, total), (1, 2, 2))
        self.assertEqual(len({p["id"] for p in pairs}), 2)
        self.assertTrue(pairs[0]["suggested_positive"])
        self.assertTrue(all(p["status"] == "pending" and p["relevance"] is None for p in pairs))

    def test_conflicting_page_rejected(self):
        rows = [{"question": "A", "candidates": [{"document": "a.pdf", "page": 1, "text": "A"}]},
                {"question": "B", "candidates": [{"document": "a.pdf", "page": 1, "text": "B"}]}]
        with self.assertRaises(ValueError):
            make_queue(rows)


if __name__ == "__main__":
    unittest.main()
