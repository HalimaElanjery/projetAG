"""Contrats du processus BGE isolé, sans modèle ni réseau."""
import importlib.util
import json
import types
import unittest
from unittest.mock import patch


class ModelWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from llama_index.vector_stores.postgres import PGVectorStore
        with patch.object(PGVectorStore, "from_params", return_value=None):
            spec = importlib.util.spec_from_file_location("isolated_common_worker", "common.py")
            cls.common = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.common)

    def test_worker_returns_only_valid_dimension(self):
        result = types.SimpleNamespace(returncode=0, stdout=json.dumps({"embedding": [0.0] * 1024}))
        with patch.object(self.common, "LOW_MEMORY", True), \
             patch.object(self.common.subprocess, "run", return_value=result) as run:
            vector = self.common.LazyTextEmbedding().get_query_embedding("question")
        self.assertEqual(len(vector), 1024)
        self.assertEqual(json.loads(run.call_args.kwargs["input"]), {"query": "question"})
        self.assertEqual(run.call_args.kwargs["env"]["HF_HUB_OFFLINE"], "1")

    def test_worker_failure_and_invalid_dimension_are_rejected(self):
        for result in (types.SimpleNamespace(returncode=1, stdout=""),
                       types.SimpleNamespace(returncode=0, stdout='{"embedding":[1]}')):
            with self.subTest(result=result), patch.object(self.common, "LOW_MEMORY", True), \
                 patch.object(self.common.subprocess, "run", return_value=result):
                with self.assertRaises((RuntimeError, ValueError)):
                    self.common.LazyTextEmbedding().get_query_embedding("question")

    def test_photo_worker_uses_memory_and_checks_dimension(self):
        from PIL import Image
        with Image.new("RGB", (32, 32), "white") as image, \
             patch.object(self.common, "LOW_MEMORY", True), \
             patch.object(self.common, "run_model_worker", return_value=[0.1] * 512) as run:
            self.assertEqual(len(self.common.encode_photo(image)), 512)
            payload = run.call_args.args[0]
            self.assertEqual(payload["operation"], "clip_image")
            self.assertTrue(payload["image"])
        with Image.new("RGB", (32, 32)) as image, \
             patch.object(self.common, "LOW_MEMORY", True), \
             patch.object(self.common, "run_model_worker", return_value=[0.1]):
            with self.assertRaises(ValueError):
                self.common.encode_photo(image)


if __name__ == "__main__":
    unittest.main()
