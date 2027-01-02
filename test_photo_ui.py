"""Contrôle AppTest des champs photo sans services ni téléchargement."""
import sys
import types
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class PhotoUiTests(unittest.TestCase):
    def test_optional_fields_and_initial_state(self):
        common = types.ModuleType("common")
        common.DB = {}
        ingest = types.ModuleType("ingest")
        ingest.ingest = lambda *args: None
        with patch.dict(sys.modules, {"common": common, "ingest": ingest}), \
             patch("psycopg2.connect", side_effect=OSError):
            app = AppTest.from_file("app.py").run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(app.text_input(key="photo_reference").value, "")
            self.assertEqual(app.text_area(key="photo_manual_description").value, "")
            button = next(b for b in app.button if b.label == "Analyser la photographie")
            self.assertTrue(button.disabled)


if __name__ == "__main__":
    unittest.main()
