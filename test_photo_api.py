"""Raccordement photo à FastAPI avec le traitement agent simulé."""
import importlib.util
from io import BytesIO
import types
import unittest
from unittest.mock import patch
from unittest.mock import Mock

from fastapi.testclient import TestClient
from PIL import Image
from schemas import Citation, PhotoAnswer
from test_multimodal_integration import module_overrides


class PhotoApiTests(unittest.TestCase):
    def client_and_agent(self):
        agent = types.ModuleType("agent")
        agent.ask_structured = Mock()
        agent.ask_photo = Mock(return_value=PhotoAnswer(
            answer="Consulter le manuel.", uncertainty="moyenne", mode="photo", role="public"))
        with module_overrides({"agent": agent}):
            spec = importlib.util.spec_from_file_location("photo_security_api", "api.py")
            api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(api)
            return TestClient(api.app), agent

    def test_ask_does_not_expose_internal_exception(self):
        agent = types.ModuleType("agent")
        agent.ask_structured = Mock(side_effect=RuntimeError("secret-path-or-password"))
        agent.ask_photo = Mock()
        with module_overrides({"agent": agent}):
            spec = importlib.util.spec_from_file_location("safe_error_api", "api.py")
            api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(api)
            with TestClient(api.app) as client:
                response = client.post("/ask", json={"question": "test question", "role": "public"})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret-path-or-password", response.text)

    def test_request_body_cannot_self_assign_privileged_role(self):
        client, agent = self.client_and_agent()
        try:
            response = client.post("/ask", json={"question": "Question documentaire", "role": "technicien"})
            self.assertEqual(response.status_code, 401)
            agent.ask_structured.assert_not_called()
        finally:
            client.close()

    def test_photo_reuses_agent_and_returns_citations(self):
        agent = types.ModuleType("agent")
        agent.ask_structured = Mock()
        agent.ask_photo = Mock(return_value=PhotoAnswer(
            answer="Consulter le manuel.", uncertainty="moyenne", mode="photo", role="public",
            citations=[Citation(document="guide.pdf", page=2)],
            visual_observations=["Corps métallique visible."],
        ))
        with module_overrides({"agent": agent}):
            spec = importlib.util.spec_from_file_location("photo_test_api", "api.py")
            api = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(api)
            with BytesIO() as buffer:
                Image.new("RGB", (16, 16)).save(buffer, "PNG")
                with TestClient(api.app) as client:
                    response = client.post("/ask-photo",
                        files={"photo": ("equipment.png", buffer.getvalue(), "image/png")},
                        data={"question": "Que montre cette image ?", "role": "public"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["citations"][0]["page"], 2)
        self.assertEqual(response.json()["visual_observations"], ["Corps métallique visible."])
        self.assertEqual(agent.ask_photo.call_args.args[1:], ("Que montre cette image ?", "public"))

    def test_optional_equipment_reference_is_explicit_and_validated(self):
        client, agent = self.client_and_agent()
        try:
            with BytesIO() as buffer:
                Image.new("RGB", (16, 16)).save(buffer, "PNG")
                data = buffer.getvalue()
            photo = {"photo": ("equipment.png", data, "image/png")}
            response = client.post("/ask-photo", files=photo, data={
                "question": "Quel contrôle ?", "role": "public", "equipment_reference": "P-200"})
            self.assertEqual(response.status_code, 200)
            self.assertIn("Référence déclarée par l'utilisateur : P-200",
                          agent.ask_photo.call_args.args[1])
            agent.ask_photo.reset_mock()
            response = client.post("/ask-photo", files=photo, data={
                "role": "public", "equipment_reference": "../P-200"})
            self.assertEqual(response.status_code, 422)
            agent.ask_photo.assert_not_called()
        finally:
            client.close()

    def test_manual_description_is_forwarded_to_agent(self):
        client, agent = self.client_and_agent()
        try:
            with BytesIO() as buffer:
                Image.new("RGB", (16, 16)).save(buffer, "PNG")
                image_data = buffer.getvalue()
            response = client.post("/ask-photo",
                files={"photo": ("equipment.png", image_data, "image/png")},
                data={"question": "Quel contrôle ?", "role": "public",
                      "visual_description": "Carter métallique avec dépôts visibles"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(agent.ask_photo.call_args.args[1:],
                             ("Quel contrôle ?", "public", "Carter métallique avec dépôts visibles"))
        finally:
            client.close()

    def test_rejects_extension_mime_magic_and_empty_payload(self):
        client, agent = self.client_and_agent()
        try:
            with BytesIO() as buffer:
                Image.new("RGB", (4, 4)).save(buffer, "PNG")
                data = buffer.getvalue()
            cases = [
                (("equipment.gif", data, "image/gif"), 415),
                (("equipment.png", data, "image/jpeg"), 415),
                (("equipment.png", b"not an image", "image/png"), 400),
                (("equipment.png", b"", "image/png"), 400),
            ]
            for file, status in cases:
                response = client.post("/ask-photo", files={"photo": file})
                self.assertEqual(response.status_code, status)
            agent.ask_photo.assert_not_called()
        finally:
            client.close()

    def test_rejects_oversize_before_agent(self):
        client, agent = self.client_and_agent()
        try:
            with BytesIO() as buffer:
                Image.new("RGB", (8, 8)).save(buffer, "PNG")
                data = buffer.getvalue()
            with patch.dict("os.environ", {"PHOTO_MAX_BYTES": "20"}):
                response = client.post("/ask-photo",
                    files={"photo": ("equipment.png", data, "image/png")})
            self.assertEqual(response.status_code, 413)
            agent.ask_photo.assert_not_called()
        finally:
            client.close()

    def test_rejects_mismatched_extension_and_real_image_format(self):
        client, agent = self.client_and_agent()
        try:
            with BytesIO() as buffer:
                Image.new("RGB", (4, 4)).save(buffer, "JPEG")
                data = buffer.getvalue()
            response = client.post("/ask-photo",
                files={"photo": ("equipment.png", data, "image/png")})
            self.assertEqual(response.status_code, 400)
            agent.ask_photo.assert_not_called()
        finally:
            client.close()

if __name__ == "__main__":
    unittest.main()
