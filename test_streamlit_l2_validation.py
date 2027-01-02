import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from streamlit_l2_validation import read_result


class ValidationUITests(unittest.TestCase):
    def test_missing_result(self):
        with TemporaryDirectory() as folder:
            self.assertIsNone(read_result(Path(folder) / "absent.json"))

    def test_interface_without_services(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string("from streamlit_l2_validation import render_validation\n"
                                  "render_validation('http://127.0.0.1:8000', '', 'public')")
        app.run(timeout=30)
        self.assertFalse(app.exception)
        self.assertTrue(any(b.label == "Générer un nouveau lot en staging" and b.disabled for b in app.button))


if __name__ == "__main__":
    unittest.main()
