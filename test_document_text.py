"""Tests documentaires en mémoire et raccordements simulés."""
import importlib.util
import types
import unittest
from unittest.mock import Mock, patch

import pymupdf
from llama_index.core.node_parser import SentenceSplitter
from fastapi.testclient import TestClient
from schemas import StructuredAnswer, Citation

from document_text import page_text, page_nodes, should_render_figure_page
from test_multimodal_integration import module_overrides


class DocumentTextTests(unittest.TestCase):
    def test_vector_figure_render_decision(self):
        self.assertTrue(should_render_figure_page(
            "FIGURE 2 — architecture", has_raster_images=False, has_vector_drawings=False))
        self.assertTrue(should_render_figure_page(
            "fig. 3", has_raster_images=True, has_vector_drawings=True))
        self.assertFalse(should_render_figure_page(
            "fig. 3", has_raster_images=True, has_vector_drawings=False))
        self.assertFalse(should_render_figure_page(
            "texte sans figure", has_raster_images=False, has_vector_drawings=True))

    def test_pdf_extraction_chunks_and_references(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((40, 50), "Pompe P-200 : debit nominal 40 m3/h.")
            text, mode = page_text(page)
        self.assertEqual(mode, "text")
        self.assertIn("40 m3/h", text)
        splitter = SentenceSplitter(chunk_size=80, chunk_overlap=5,
                                    tokenizer=lambda s: s.split(),
                                    chunking_tokenizer_fn=lambda s: [s])
        meta = {"source": "manuel.pdf", "page": 2, "version": "2.0", "type": "text"}
        nodes = page_nodes((text + " ") * 25, meta, splitter)
        self.assertGreater(len(nodes), 1)
        self.assertTrue(all(all(n.metadata[k] == v for k, v in meta.items()) for n in nodes))

    def test_ocr_fallback_and_unavailable(self):
        page = Mock()
        page.get_images.return_value = [1]
        page.get_text.return_value = "Texte reconnu"
        self.assertEqual(page_text(page, "", ocr_enabled=True), ("Texte reconnu", "ocr"))
        page.get_textpage_ocr.side_effect = RuntimeError("OCR absent")
        self.assertEqual(page_text(page, "", ocr_enabled=True), ("", "ocr_unavailable"))
        self.assertEqual(page_text(page, "", ocr_enabled=False), ("", "empty"))

    def test_existing_document_skips_ingestion(self):
        common = types.ModuleType("common")
        common.DB = {}
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_ingest", "ingest.py")
            ingest = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(ingest)
        with patch.object(ingest, "document_exists", return_value=True), patch.object(ingest, "_hash") as unused:
            self.assertFalse(ingest.ingest("manuel.pdf", version="2.0"))
            unused.assert_not_called()

    def test_no_results_and_no_invented_citations(self):
        common = types.ModuleType("common")
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip_text = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_doc_agent", "agent.py")
            agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agent)
        with patch.object(agent, "retrieve", return_value=("test", [])), patch.object(agent, "llm") as llm:
            answer = agent.ask_structured("Quel est le débit nominal ?")
        self.assertFalse(answer.citations)
        self.assertEqual(answer.uncertainty, "elevee")
        llm.invoke.assert_not_called()
        incomplete = types.SimpleNamespace(metadata={"page": 2})
        with patch.object(agent, "retrieve", return_value=("test", [(incomplete, 0.9)])), \
             patch.object(agent, "llm") as llm:
            answer = agent.ask_structured("Quel est le débit nominal ?")
        self.assertFalse(answer.citations)
        llm.invoke.assert_not_called()

    def test_api_health_and_documentary_answer(self):
        agent = types.ModuleType("agent")
        agent.ask_photo = Mock()
        agent.ask_structured = Mock(return_value=StructuredAnswer(
            answer="Débit indiqué dans le manuel.", uncertainty="moyenne", mode="test", role="public",
            citations=[Citation(document="manuel.pdf", version="2.0", page=2)]))
        with module_overrides({"agent": agent}):
            spec = importlib.util.spec_from_file_location("isolated_api", "api.py")
            api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(api)
            with TestClient(api.app) as client:
                self.assertEqual(client.get("/health").json()["status"], "ok")
                response = client.post("/ask", json={"question": "Quel est le débit ?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["citations"][0]["page"], 2)
        agent.ask_structured.assert_called_once()


class AbstentionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        common = types.ModuleType("common")
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip_text = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_abstention_agent", "agent.py")
            cls.agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.agent)

    def test_short_or_empty_abstention_has_no_citations(self):
        from llama_index.core.schema import TextNode
        node = TextNode(text="Débit nominal : 40 m3/h.",
                        metadata={"source": "manuel.pdf", "page": 1, "version": "1.0"})
        for output in ("Information absente.", "INFORMATION_ABSENTE", "", "   "):
            with self.subTest(output=output), \
                 patch.object(self.agent, "retrieve", return_value=("test", [(node, 0.9)])), \
                 patch.object(self.agent, "llm") as llm:
                llm.invoke.return_value = types.SimpleNamespace(content=output)
                result = self.agent.ask_structured("Quel est le débit de la pompe P-200 ?")
                self.assertFalse(result.citations)
                self.assertEqual(result.uncertainty, "elevee")

    def test_documented_answer_keeps_citations(self):
        from llama_index.core.schema import TextNode
        node = TextNode(text="Débit nominal : 40 m3/h.",
                        metadata={"source": "manuel.pdf", "page": 1, "version": "1.0"})
        with patch.object(self.agent, "retrieve", return_value=("test", [(node, 0.9)])), \
             patch.object(self.agent, "llm") as llm:
            llm.invoke.return_value = types.SimpleNamespace(content="Le débit nominal est de 40 m3/h.")
            result = self.agent.ask_structured("Quel est le débit de la pompe P-200 ?")
        self.assertEqual(result.citations[0].page, 1)
        self.assertIn("40 m3/h", result.answer)

    def test_only_supporting_page_is_cited(self):
        from llama_index.core.schema import TextNode
        first = TextNode(text="Débit nominal : 40 m3/h. Pression : 6 bar.",
                         metadata={"source": "manuel.pdf", "page": 1})
        second = TextNode(text="Arrêt de la pompe : fermer la vanne.",
                          metadata={"source": "manuel.pdf", "page": 2})
        with patch.object(self.agent, "retrieve", return_value=("test", [(first, .9), (second, .8)])), \
             patch.object(self.agent, "llm") as llm:
            llm.invoke.return_value = types.SimpleNamespace(content="Le débit nominal est de 40 m3/h. [S1] [S2]")
            result = self.agent.ask_structured("Quel est le débit nominal de la pompe ?")
        self.assertEqual([c.page for c in result.citations], [1])
        self.assertNotIn("[S1]", result.answer)

    def test_multi_passage_answer_and_unsupported_number(self):
        from llama_index.core.schema import TextNode
        nodes = [
            TextNode(text="Débit nominal : 40 m3/h.", metadata={"source": "manuel.pdf", "page": 1}),
            TextNode(text="Pression de refoulement : 6 bar.", metadata={"source": "manuel.pdf", "page": 2}),
        ]
        pairs = [(n, .9) for n in nodes]
        _, evidence = self.agent._answer_evidence(
            pairs, "Débit nominal 40 m3/h [S1]. Pression de refoulement 6 bar [S2].")
        self.assertEqual(len(evidence), 2)
        self.assertFalse(self.agent._answer_evidence(pairs, "Débit nominal 99 m3/h. [S1]")[1])
        self.assertFalse(self.agent._answer_evidence(pairs, "Débit nominal 40 m3/h. [S99]")[1])

    def test_copied_context_label_is_not_a_measurement(self):
        from llama_index.core.schema import TextNode
        node = TextNode(text="Pression nominale : 6 bar.",
                        metadata={"source": "manuel.pdf", "page": 1, "version": "1.0"})
        answer, evidence = self.agent._answer_evidence(
            [(node, .9)], "Pression nominale : 6 bar. [S1] [manuel.pdf v1.0 p.1 | text]")
        self.assertEqual(answer, "Pression nominale : 6 bar.")
        self.assertEqual(len(evidence), 1)

    def test_followup_with_history_uses_previous_subject(self):
        from llama_index.core.schema import TextNode
        node = TextNode(text="Débit nominal : 40 m3/h.",
                        metadata={"source": "manuel.pdf", "page": 1})
        history = [
            {"role": "user", "content": "Quel est le débit nominal de la pompe P-200 ?"},
            {"role": "assistant", "content": "40 m3/h.", "clarification_needed": False},
        ]
        with patch.object(self.agent, "retrieve", return_value=("test", [(node, .9)])) as retrieve, \
             patch.object(self.agent, "llm") as llm:
            llm.invoke.return_value = types.SimpleNamespace(content="Le débit nominal est de 40 m3/h. [S1]")
            result = self.agent.ask_structured("Peux-tu détailler ?", history)
        self.assertIn("débit nominal", retrieve.call_args.args[0])
        self.assertIn("HISTORIQUE", llm.invoke.call_args.args[0])
        self.assertEqual(result.citations[0].page, 1)

    def test_vague_question_after_clarification_requests_precision(self):
        history = [
            {"role": "user", "content": "Peux-tu détailler ?"},
            {"role": "assistant", "content": "Précisez le sujet.", "clarification_needed": True},
        ]
        with patch.object(self.agent, "retrieve") as retrieve:
            result = self.agent.ask_structured("Pourquoi ?", history)
        self.assertTrue(result.clarification_needed)
        retrieve.assert_not_called()

    def test_followup_resolves_equipment_across_turns(self):
        history = [
            {"role": "user", "content": "Quel est le débit de la pompe P-200 ?"},
            {"role": "assistant", "content": "40 m3/h."},
            {"role": "user", "content": "Quelle est sa pression nominale ?"},
            {"role": "assistant", "content": "6 bar."},
        ]
        self.assertIn("P-200", self.agent._resolve_question("Quelle est sa puissance ?", history))
        resolved = self.agent._resolve_question("Peux-tu détailler ?", history)
        self.assertIn("pression nominale", resolved)
        self.assertIn("P-200", resolved)

    def test_agent_invocation_has_step_limit(self):
        with patch.object(self.agent, "create_agent") as factory:
            self.agent._agent_pairs("Une question libre", "public")
        self.assertEqual(factory.return_value.invoke.call_args.kwargs["config"]["recursion_limit"],
                         self.agent.AGENT_RECURSION_LIMIT)


if __name__ == "__main__":
    unittest.main()
