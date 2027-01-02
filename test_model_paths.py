"""Résolution de modèles locaux sans accès réseau."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import model_paths


class ModelPathTests(unittest.TestCase):
    def test_unknown_and_incomplete_snapshots_are_not_selected(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"MAINTIDOC_MODEL_CACHE": root}):
            self.assertEqual(model_paths.local_model("custom/model"), "custom/model")
            name = "BAAI/bge-m3"
            self.assertEqual(model_paths.local_model(name), name)
            folder, rev, weight = model_paths._SNAPSHOTS[name]
            path = Path(root) / "hub" / folder / "snapshots" / rev
            (path / weight).parent.mkdir(parents=True)
            (path / weight).touch()
            self.assertEqual(model_paths.local_model(name), str(path))


if __name__ == "__main__":
    unittest.main()
