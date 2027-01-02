"""Tests locaux de préparation et comparaison, sans modèle ni base."""
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys

from prepare_l2_dataset import prepare, validate_reviewed
from eval_l2_comparison import unique_pages, reorder, precision_at, graded_ndcg_at, retrieval_pool
from train_l2_reranker import pairs_for


def reviewed():
    return {"id": "a", "question": "Quelle pression ?", "group_id": "g1",
            "split": "train", "status": "verified", "reviewed_by": "lecteur",
            "reviewed_at": "2026-03-01", "expected_passages": [["a.pdf", 1]],
            "candidates": [{"document": "a.pdf", "page": 1, "text": "Pression", "relevance": 1},
                           {"document": "b.pdf", "page": 2, "text": "Débit", "relevance": 0}]}


class L2PipelineTests(unittest.TestCase):
    def test_evaluation_modes_use_separate_retrievals(self):
        node = SimpleNamespace(node_id="a", metadata={"source": "a.pdf", "page": 1})
        agent = SimpleNamespace(
            detect_family=lambda q: "pompe", RRF_K=60,
            _search_text_scored=Mock(return_value=[(node, .8)]),
            _search_clip_text_scored=Mock(return_value=[(node, None)]))
        text = Mock(return_value=[(node, .7)])
        self.assertEqual(retrieval_pool("question", "public", "text", text), [(node, .7)])
        with patch.dict(sys.modules, {"agent": agent}):
            self.assertEqual(retrieval_pool("question", "public", "visual", text), [(node, None)])
            self.assertEqual(len(retrieval_pool("question", "public", "combined", text)), 1)
        agent._search_text_scored.assert_called_once_with("question", "public", k=20, family="pompe")
        self.assertEqual(agent._search_clip_text_scored.call_count, 2)

    def test_graded_labels_are_consistent_and_used_for_training(self):
        row = reviewed()
        row["candidates"][0]["relevance_grade"] = 2
        row["candidates"][1]["relevance_grade"] = 0
        validate_reviewed([row])
        self.assertEqual([p[2] for p in pairs_for([row], "train")], [1.0, 0.0])
        row["candidates"][1]["relevance_grade"] = 1
        with self.assertRaisesRegex(ValueError, "graduées"):
            validate_reviewed([row])
        del row["candidates"][1]["relevance_grade"]
        with self.assertRaisesRegex(ValueError, "graduées"):
            validate_reviewed([row])

    def test_graded_ranking_and_precision(self):
        grades = {"full": 2, "partial": 1, "other": 0}
        self.assertEqual(graded_ndcg_at(["full", "partial"], grades, 2), 1)
        self.assertLess(graded_ndcg_at(["partial", "full"], grades, 2), 1)
        self.assertEqual(precision_at(["partial"], {"full", "partial"}, 5), 0.2)

    def test_seed_labels_remain_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seed.json"
            path.write_text(json.dumps([{"id": 1, "question": "Quelle pression ?",
                                         "verifie": True, "pertinents": [["a.pdf", 1]]}]), encoding="utf-8")
            rows = prepare([path], {("a.pdf", 1): "Pression", ("b.pdf", 2): "Débit"})
        self.assertEqual(rows[0]["status"], "pending")
        self.assertTrue(all(c["relevance"] is None for c in rows[0]["candidates"]))
        self.assertEqual(validate_reviewed(rows), [])

    def test_training_requires_review_and_minimum(self):
        row = reviewed()
        self.assertEqual(len(validate_reviewed([row])), 1)
        with self.assertRaises(ValueError):
            validate_reviewed([row], minimum=800)
        row["reviewed_by"] = None
        with self.assertRaises(ValueError):
            validate_reviewed([row])

    def test_group_cannot_cross_splits(self):
        first, second = reviewed(), reviewed()
        second.update(id="b", question="Autre question", split="test")
        with self.assertRaises(ValueError):
            validate_reviewed([first, second])

    def test_documents_and_negative_passages_cannot_cross_splits(self):
        first, second = reviewed(), reviewed()
        second.update(id="b", question="Quel débit ?", group_id="g2", split="test")
        with self.assertRaisesRegex(ValueError, "document"):
            validate_reviewed([first, second])
        second["candidates"][0]["document"] = "c.pdf"
        second["candidates"][1]["document"] = "d.pdf"
        second["expected_passages"] = [["c.pdf", 1]]
        with self.assertRaisesRegex(ValueError, "texte"):
            validate_reviewed([first, second])
        second["candidates"][0]["text"] = "Débit nominal"
        second["candidates"][1]["text"] = "Température"
        self.assertEqual(len(validate_reviewed([first, second])), 2)

    def test_equipment_cannot_cross_splits(self):
        first, second = reviewed(), reviewed()
        first["equipment_id"] = "P-200"
        second.update(id="b", question="Quel débit ?", group_id="g2", split="test",
                      equipment_id="p-200", expected_passages=[["c.pdf", 1]])
        second["candidates"] = [
            {"document": "c.pdf", "page": 1, "text": "Débit nominal", "relevance": 1},
            {"document": "d.pdf", "page": 2, "text": "Température", "relevance": 0}]
        with self.assertRaisesRegex(ValueError, "équipement"):
            validate_reviewed([first, second])

    def test_labels_and_expected_passages_must_agree(self):
        row = reviewed()
        row["expected_passages"] = [["b.pdf", 2]]
        with self.assertRaises(ValueError):
            validate_reviewed([row])
        row = reviewed()
        row["candidates"][1]["relevance"] = None
        with self.assertRaises(ValueError):
            validate_reviewed([row])

    def test_training_pairs_exclude_test(self):
        row = reviewed()
        self.assertEqual(len(pairs_for([row], "train")), 2)
        self.assertEqual(pairs_for([row], "test"), [])

    def test_same_pool_and_invalid_scores(self):
        def node(doc, page):
            return SimpleNamespace(metadata={"source": doc, "page": page}, get_content=lambda: "texte")
        pool = unique_pages([(node("a", 1), .9), (node("a", 1), .8), (node("b", 2), .7)])
        self.assertEqual(len(pool), 2)
        model = SimpleNamespace(predict=lambda *a, **kw: [0.1, 0.8])
        self.assertEqual(reorder(pool, model, "question"), [("b", 2), ("a", 1)])
        model.predict = lambda *a, **kw: [float("nan"), 0]
        with self.assertRaises(ValueError):
            reorder(pool, model, "question")


if __name__ == "__main__":
    unittest.main()
