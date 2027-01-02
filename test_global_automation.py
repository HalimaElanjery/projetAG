import unittest
from types import SimpleNamespace
from unittest.mock import patch

from l1_stage import chunks, table_chunks
from l1_search import lexical, measure
from l2_annotation_semantic import assess, split_components, equipment
from l2_annotation_quality import features, quantities, csv_bytes, conflicting_candidates, numeric_evidence, review_priority
from maintenance_terms import expand_query
from document_text import page_text
from l2_visual_probe import rank_images


class GlobalTests(unittest.TestCase):
    def test_figure_batch_rejects_invalid_limit(self):
        from l2_figure_batch import run
        with self.assertRaises(ValueError):
            run("missing", "missing", "missing", limit=0)

    def test_figure_extraction_rejects_invalid_page(self):
        from l2_extract import extract
        with self.assertRaises(ValueError):
            extract("missing", "missing", start_page=0)

    def test_scanned_body_with_native_header(self):
        import pymupdf
        from document_text import _scan_with_sparse_text
        page = SimpleNamespace(rect=pymupdf.Rect(0, 0, 100, 100),
                               get_image_info=lambda: [{"bbox": (0, 0, 100, 100)}])
        self.assertTrue(_scan_with_sparse_text(page, "En-tête technique " * 8))
        self.assertFalse(_scan_with_sparse_text(page, "Texte natif " * 60))

    def test_bilingual_expansion_preserves_question_and_boundaries(self):
        self.assertEqual(expand_query("PRESSION de la pompe"), "PRESSION de la pompe | pressure pump")
        self.assertEqual(expand_query("Identifiant XYZ-12"), "Identifiant XYZ-12")
        self.assertEqual(expand_query("pompelette"), "pompelette")

    def test_review_priority_weights_provenance(self):
        self.assertGreater(review_priority([{"quality_flags": "source_ou_equipement"}]),
                           review_priority([{"quality_flags": "desaccord_methodes"}]))

    def test_visual_speculation_is_not_confirmed(self):
        from photo_analysis import _safe_observations
        self.assertEqual(_safe_observations(["Un moteur semble être un moteur de traction."]), [])

    def test_access_requires_explicit_metadata_and_filters_at_query(self):
        import agent
        from llama_index.core.vector_stores import FilterOperator
        for metadata in ({}, {"access": None}, {"access": "unknown"}):
            self.assertFalse(agent._allowed(SimpleNamespace(metadata=metadata), "responsable"))
        public = SimpleNamespace(metadata={"access": "public"})
        private = SimpleNamespace(metadata={"access": "responsable"})
        self.assertTrue(agent._allowed(public, "public"))
        self.assertFalse(agent._allowed(private, "technicien"))
        self.assertFalse(agent._allowed(public, "unknown"))
        access = agent._access_filters("technicien").filters[0]
        self.assertEqual(access.operator, FilterOperator.IN)
        self.assertEqual(set(access.value), {"public", "technicien"})
        self.assertEqual(agent._access_filters("unknown").filters[0].value, ["__denied__"])

    def test_visual_probe_filters_and_ranks(self):
        images = [{"record": {"id": "a", "access": "staging_only"}, "vector": [1, 0]},
                  {"record": {"id": "b", "access": "private"}, "vector": [1, 0]},
                  {"record": {"id": "c", "access": "staging_only"}, "vector": [0, 1]}]
        self.assertEqual([i for i, _ in rank_images(images, [1, 0])], ["a", "c"])
        with self.assertRaises(ValueError):
            rank_images(images, [1])

    def test_table_chunks_keep_headers_and_rows(self):
        table = "| Paramètre | Valeur |\n|---|---|\n| Pression | 8 bar |\n| Débit | 40 m3/h |"
        parts = list(table_chunks(table, size=52))
        self.assertEqual(len(parts), 2)
        self.assertTrue(all("| Paramètre | Valeur |" in text for _, text in parts))
        self.assertIn("8 bar", parts[0][1])
        self.assertIn("40 m3/h", parts[1][1])

    def test_numeric_conflicts_are_scoped(self):
        self.assertFalse(numeric_evidence("Pression pas 8 bar.", {"pression"}))
        def candidate(document, text):
            return {"document": document, "passage": text, "coherence": 1}
        row = {"candidates": [candidate("a", "P-200 pression 8 bar."),
                              candidate("b", "P-200 pression 9 bar."),
                              candidate("a", "P-201 pression 9 bar."),
                              candidate("a", "P-200 débit 9 m3/h.")]}
        self.assertEqual(conflicting_candidates(row, {"pression"}), set())
        row["candidates"].append(candidate("a", "P-200 pression 10 bar."))
        self.assertEqual(conflicting_candidates(row, {"pression"}), {0, 4})

    def test_mixed_scan_fallback_keeps_native_text(self):
        import pymupdf
        with pymupdf.open() as doc:
            page = doc.new_page(width=300, height=200)
            image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 200), False)
            image.clear_with(255)
            page.insert_image(page.rect, pixmap=image)
            page.insert_text((10, 15), "Manual header")
            with patch.object(pymupdf.Page, "get_textpage_ocr", side_effect=RuntimeError("absent")):
                text, method = page_text(page, ocr_enabled=True)
            self.assertIn("Manual header", text)
            self.assertEqual(method, "text_ocr_unavailable")

    def test_chunk_boundaries(self):
        text = "Première phrase. " * 100
        parts = list(chunks(text, 100, 15))
        self.assertTrue(all(len(p) <= 100 for _, p in parts))
        self.assertEqual(parts[-1][0] + len(parts[-1][1]), len(text))
        with self.assertRaises(ValueError):
            list(chunks(text, 10, 10))

    def test_search_metrics(self):
        scores = lexical("pression pompe", ["pression pompe", "moteur électrique"])
        self.assertGreater(scores[0], scores[1])
        self.assertEqual(measure([("a", 1)], {("a", 1)})["mrr10"], 1)

    def test_source_and_equipment(self):
        c = {"document": "a.pdf", "page": 1, "text": "Pompe P-200 : pression 8 bar.",
             "access": "public", "version": "1"}
        catalog = {"a.pdf": {"access": "public", "version": "1", "family": "pompe"}}
        pages = {("a.pdf", 1): c["text"]}
        good = assess("pression pompe P-200", c, .9, 1, 1, catalog, pages)
        self.assertEqual(good["label"], "relevant")
        bad = assess("pression pompe P-201", c, .9, 1, 1, catalog, pages)
        self.assertEqual(bad["label"], "uncertain")
        missing = assess("pression pompe P-200", c, .9, 1, 1, catalog, {})
        self.assertFalse(missing["source_metadata_consistent"])
        self.assertEqual(equipment("P-200 et C-310"), {"P200", "C310"})

    def test_split_never_leaks_documents(self):
        rows = [{"id": str(i), "question": str(i), "candidates": [{"document": "a", "text": "x"}]}
                for i in range(4)]
        splits, counts, groups = split_components(rows)
        self.assertEqual(groups, 1)
        self.assertEqual(len(set(splits.values())), 1)

    def test_quality_and_csv(self):
        self.assertEqual(features("pression de service"), {"pression"})
        self.assertEqual(quantities("Pression : 8 bar.", {"pression"}), {("8", "bar")})
        self.assertIn(b"'=1+1", csv_bytes([{"text": "=1+1"}]))

    def test_real_search_filter_logic_with_simulated_nodes(self):
        import agent
        def node(text, family, access="public"):
            return SimpleNamespace(metadata={"family": family, "access": access},
                                   get_content=lambda: text)
        pump = node("Pompe P-200 : pression 6 bar.", "pompe")
        private = node("Pompe P-200 : coût 18500 euros.", "pompe", "responsable")
        comp = node("Compresseur C-310 : pression 8 bar.", "compresseur")
        academic = node("Transformer : attention et traduction.", None)
        with patch.object(agent, "_text_query_embedding", return_value=[1]), \
             patch.object(agent, "_query", return_value=[(academic, .95), (private, .94),
                                                          (comp, .93), (pump, .92)]):
            self.assertEqual(agent._search_text_scored("pression pompe P-200", "public"), [(pump, .92)])
            self.assertEqual(agent._search_text_scored("capitale France", "public"), [])


if __name__ == "__main__":
    unittest.main()
