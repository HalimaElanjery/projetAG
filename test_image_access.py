"""Contrôles des figures avec fichiers temporaires et base simulée."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from image_access import authorized_image


class ImageAccessTests(unittest.TestCase):
    def test_requires_indexed_explicit_access_and_confined_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "images"
            root.mkdir()
            image = root / "figure.png"
            image.write_bytes(b"test")
            outside = Path(tmp) / "private.png"
            outside.write_bytes(b"test")
            conn = MagicMock()
            cursor = conn.cursor.return_value.__enter__.return_value
            with patch("image_access.psycopg2.connect", return_value=conn) as connect:
                cursor.fetchall.return_value = [(None,)]
                self.assertIsNone(authorized_image(str(image), "public", root=root))
                cursor.fetchall.return_value = [("responsable",)]
                self.assertIsNone(authorized_image(str(image), "technicien", root=root))
                self.assertEqual(authorized_image(str(image), "responsable", root=root), image.resolve())
                cursor.fetchall.return_value = [("public",), ("responsable",)]
                self.assertIsNone(authorized_image(str(image), "public", root=root))
                connect.reset_mock()
                self.assertIsNone(authorized_image(str(outside), "responsable", root=root))
                connect.assert_not_called()

    def test_endpoint_cannot_self_assign_a_role(self):
        import importlib.util
        import types
        from unittest.mock import Mock
        from fastapi.testclient import TestClient
        from test_multimodal_integration import module_overrides
        agent = types.ModuleType("agent")
        agent.ask_structured = agent.ask_photo = Mock()
        with module_overrides({"agent": agent}):
            spec = importlib.util.spec_from_file_location("image_test_api", "api.py")
            api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(api)
        with TestClient(api.app) as client, patch("image_access.authorized_image", return_value=None) as access:
            self.assertEqual(client.get("/image", params={"path": "data/images/a.png",
                                                          "role": "responsable"}).status_code, 401)
            access.assert_not_called()
            self.assertEqual(client.get("/image", params={"path": "data/images/a.png"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
