"""Vérifie le raccordement de l'agent avec des moteurs simulés."""
import importlib.util
import sys
import types
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from unittest.mock import Mock

from test_multimodal_search import figure


@contextmanager
def module_overrides(modules):
    """Restaure seulement les entrées simulées, sans décharger les extensions natives."""
    missing = object()
    previous = {name: sys.modules.get(name, missing) for name in modules}
    sys.modules.update(modules)
    try:
        yield
    finally:
        for name, value in previous.items():
            if value is missing:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


class Vector(list):
    def tolist(self):
        return list(self)


class FakeStore:
    def __init__(self, nodes, scores):
        self.nodes, self.scores, self.queries = nodes, scores, []

    def query(self, query):
        self.queries.append(query)
        return types.SimpleNamespace(nodes=self.nodes, similarities=self.scores)


class FakeText:
    def __init__(self):
        self.queries = []

    def get_query_embedding(self, query):
        self.queries.append(query)
        return [0.1] * 1024


class FakeClip:
    def __init__(self):
        self.queries = []

    def encode(self, query):
        self.queries.append(query)
        return Vector([0.1] * 512)


class IntegrationTests(unittest.TestCase):
    def test_local_multilingual_loader_and_fallback(self):
        pg = types.ModuleType("llama_index.vector_stores.postgres")
        pg.PGVectorStore = Mock()
        hf = types.ModuleType("llama_index.embeddings.huggingface")
        hf.HuggingFaceEmbedding = Mock()
        st = types.ModuleType("sentence_transformers")
        multilingual = Mock()
        multilingual.get_embedding_dimension.return_value = 512
        st.SentenceTransformer = Mock(return_value=multilingual)
        modules = {pg.__name__: pg, hf.__name__: hf, st.__name__: st}
        with module_overrides(modules), patch.dict("os.environ", {"CLIP_TEXT_MULTILINGUAL": "1"}):
            spec = importlib.util.spec_from_file_location("isolated_common", "common.py")
            common = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(common)
            self.assertIs(common.get_clip_text(), multilingual)
            st.SentenceTransformer.assert_called_once_with(
                "sentence-transformers/clip-ViT-B-32-multilingual-v1", local_files_only=True)
            common._clip_text = None
            multilingual.get_embedding_dimension.return_value = 768
            standard = object()
            with patch.object(common, "get_clip", return_value=standard):
                self.assertIs(common.get_clip_text(), standard)

    def test_french_query_and_metadata(self):
        a, b, c = figure("a", 2), figure("b", 3), figure("c", 4)
        for node in (a, b, c):
            node.metadata["access"] = "public"
        text = FakeText()
        clip = FakeClip()
        common = types.ModuleType("common")
        common.text_embed = text
        common.text_store = FakeStore([a, b], [0.9, 0.7])
        common.clip_store = FakeStore([c, b], [0.8, 0.6])
        common.get_clip_text = lambda: clip
        # Chargement isolé pour ne jamais initialiser les vrais modèles ou stores.
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_agent", "agent.py")
            agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agent)
            agent.USE_CLIP = True
            query = "schéma de la pompe centrifuge"
            result = agent._search_image_scored(query, "public")
        self.assertEqual(result[0][0].node_id, "b")
        self.assertEqual(result[0][0].metadata["page"], 3)
        self.assertEqual(text.queries, [query])
        self.assertEqual(clip.queries, [query])
        self.assertEqual(len(common.clip_store.queries[0].query_embedding), 512)


if __name__ == "__main__":
    unittest.main()
