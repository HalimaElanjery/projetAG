"""Tests sans modèle réel, sans PGVector et sans Ollama."""
import importlib.util
import sys
import types
import unittest
from dataclasses import dataclass
from unittest.mock import Mock, patch

import rerank
from multimodal_search import fuse_ranked
from test_multimodal_integration import module_overrides, Vector


@dataclass
class Node:
    node_id: str
    metadata: dict

    def get_content(self):
        return self.node_id


def node(name, page):
    return Node(name, {"source": "manuel.pdf", "version": "2.0", "page": page,
                       "path": f"data/images/{name}.png", "type": "image", "access": "public"})


class RerankTests(unittest.TestCase):
    def setUp(self):
        isolation = patch.object(rerank, "RERANK_ISOLATED", False)
        isolation.start()
        self.addCleanup(isolation.stop)
        self.a, self.b, self.c = node("a", 2), node("b", 3), node("c", 4)
        self.pairs = [(self.a, 0.9), (self.b, 0.7), (self.c, None)]

    def test_isolated_worker_preserves_order_and_metadata(self):
        common = types.ModuleType("common")
        common.run_model_worker = Mock(return_value=[0.1, 0.9, 0.5])
        with patch.dict(sys.modules, {"common": common}), patch.object(rerank, "RERANK_ISOLATED", True):
            result = rerank.rerank_with_fallback("q", self.pairs, enabled=True, candidates=3)
        self.assertEqual([n.node_id for n, _ in result], ["b", "c", "a"])
        self.assertIs(result[0][0], self.b)
        self.assertEqual(common.run_model_worker.call_args.args[0]["operation"], "rerank")

    def test_isolated_worker_failure_falls_back(self):
        common = types.ModuleType("common")
        common.run_model_worker = Mock(side_effect=TimeoutError())
        with patch.dict(sys.modules, {"common": common}), patch.object(rerank, "RERANK_ISOLATED", True):
            self.assertEqual(rerank.rerank_with_fallback("q", self.pairs, enabled=True), self.pairs)

    def test_two_logit_scores_follow_training_objective(self):
        model = Mock()
        model.predict.return_value = [[3, 4], [0, 3], [2, 2]]
        with patch.object(rerank, "get_reranker", return_value=model):
            ranked = rerank.rerank("question", self.pairs)
        self.assertEqual([n.node_id for n, _ in ranked], ["b", "a", "c"])
        with self.assertRaises(ValueError):
            rerank.relevance_score([0, float("nan")])

    def test_order_metadata_and_original_scores(self):
        model = Mock()
        model.predict.return_value = [0.1, 0.9, 0.5]
        with patch.object(rerank, "get_reranker", return_value=model):
            result = rerank.rerank_with_fallback("question", self.pairs, enabled=True, candidates=3)
        self.assertEqual([n.node_id for n, _ in result], ["b", "c", "a"])
        self.assertIs(result[0][0], self.b)
        self.assertEqual(result[0][0].metadata, self.b.metadata)
        self.assertEqual(result[0][1], 0.7)
        model.predict.assert_called_once()

    def test_disabled_empty_and_bounded(self):
        with patch.object(rerank, "get_reranker") as loader:
            self.assertEqual(rerank.rerank_with_fallback("q", self.pairs, enabled=False), self.pairs)
            self.assertEqual(rerank.rerank_with_fallback("q", [], enabled=True), [])
            loader.assert_not_called()
        model = Mock()
        model.predict.return_value = [0, 1]
        with patch.object(rerank, "get_reranker", return_value=model):
            result = rerank.rerank_with_fallback("q", self.pairs, enabled=True, candidates=2, top_k=2)
        self.assertEqual([n.node_id for n, _ in result], ["b", "a"])
        self.assertEqual(len(model.predict.call_args.args[0]), 2)

    def test_load_failure_cached_and_no_download(self):
        st = types.ModuleType("sentence_transformers")
        st.CrossEncoder = Mock(side_effect=OSError("modèle absent"))
        with module_overrides({"sentence_transformers": st}), \
             patch.object(rerank, "_model", None), patch.object(rerank, "_load_error", None):
            for _ in range(2):
                self.assertEqual(rerank.rerank_with_fallback("q", self.pairs, enabled=True), self.pairs)
        st.CrossEncoder.assert_called_once_with(rerank.local_model(rerank.RERANK_MODEL), local_files_only=True)

    def test_prediction_failure_and_invalid_scores(self):
        model = Mock()
        with patch.object(rerank, "get_reranker", return_value=model):
            model.predict.side_effect = RuntimeError("échec simulé")
            self.assertEqual(rerank.rerank_with_fallback("q", self.pairs, enabled=True), self.pairs)
            model.predict.side_effect = None
            model.predict.return_value = [float("nan"), 0, 1]
            self.assertEqual(rerank.rerank_with_fallback("q", self.pairs, enabled=True), self.pairs)

    def test_rrf_then_rerank(self):
        fused = fuse_ranked([[(self.a, 0.9), (self.b, 0.8)],
                             [(self.b, None), (self.c, None)]], limit=3)
        self.assertIs(fused[0][0], self.b)
        model = Mock()
        model.predict.return_value = [0.1, 0.2, 0.9]
        with patch.object(rerank, "get_reranker", return_value=model):
            ranked = rerank.rerank_with_fallback("q", fused, enabled=True)
        self.assertIs(ranked[0][0], self.c)
        self.assertEqual(ranked[0][0].metadata["page"], 4)

    def test_agent_final_context_and_citations(self):
        from llama_index.core.schema import TextNode
        common = types.ModuleType("common")
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip_text = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_rerank_agent", "agent.py")
            agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agent)
            model = Mock()
            model.predict.return_value = [0.1, 0.9]
            agent.llm = Mock()
            agent.llm.invoke.return_value = types.SimpleNamespace(
                content="Le débit nominal est de 40 m3/h. La pression de refoulement est de 6 bar.")
            first = TextNode(text="Débit nominal : 40 m3/h.",
                             metadata={"source": "manuel.pdf", "version": "2.0", "page": 2})
            second = TextNode(text="Pression de refoulement : 6 bar.",
                              metadata={"source": "manuel.pdf", "version": "2.0", "page": 3})
            with patch.object(agent, "_retrieve_candidates", return_value=(
                    "routeur → search_images", [(first, .9), (second, .7)])), \
                 patch.object(rerank, "RERANK_ENABLED", True), \
                 patch.object(rerank, "get_reranker", return_value=model):
                result = agent.ask_structured("Que montre cette figure ?")
            self.assertEqual([c.page for c in result.citations], [2, 3])
            self.assertEqual(result.citations[0].document, "manuel.pdf")
            self.assertEqual(result.citations[0].version, "2.0")
            prompt = agent.llm.invoke.call_args.args[0]
            self.assertLess(prompt.index("p.3"), prompt.index("p.2"))

    def test_real_retrieve_path_rrf_then_rerank(self):
        common = types.ModuleType("common")
        common.text_store, common.clip_store = object(), object()
        common.text_embed = Mock()
        common.text_embed.get_query_embedding.return_value = [0.1] * 1024
        clip = Mock()
        clip.encode.return_value = Vector([0.1] * 512)
        common.get_clip_text = lambda: clip
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_pipeline_agent", "agent.py")
            agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agent)
            agent.USE_CLIP = True
            model = Mock()
            model.predict.return_value = [0.1, 0.9, 0.5]
            def query(store, embedding, k, filters=None):
                if store is common.text_store:
                    return [(self.a, 0.9), (self.b, 0.8)]
                return [(self.b, 0.7), (self.c, 0.6)]
            with patch.object(agent, "_query", side_effect=query), \
                 patch.object(rerank, "RERANK_ENABLED", True), \
                 patch.object(rerank, "RERANK_CANDIDATES", 3), \
                 patch.object(rerank, "get_reranker", return_value=model):
                mode, result = agent.retrieve("Que montre ce schéma ?", "public")
        self.assertEqual(mode, "routeur → search_images")
        self.assertEqual([n.node_id for n, _ in result], ["a", "c", "b"])
        self.assertEqual(result[0][0].metadata["source"], "manuel.pdf")
        self.assertEqual(len(model.predict.call_args.args[0]), 3)

    def test_text_route_unchanged_when_disabled(self):
        common = types.ModuleType("common")
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip_text = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_text_agent", "agent.py")
            agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agent)
            with patch.object(rerank, "RERANK_ENABLED", False), \
                 patch.object(agent, "_search_text_scored", return_value=self.pairs) as search, \
                 patch.object(rerank, "get_reranker") as loader:
                mode, result = agent.retrieve("Quel est le débit ?", "public")
        self.assertEqual(mode, "routeur → search_text")
        self.assertEqual(result, self.pairs)
        self.assertEqual(search.call_args.kwargs["k"], 6)
        loader.assert_not_called()


if __name__ == "__main__":
    unittest.main()
