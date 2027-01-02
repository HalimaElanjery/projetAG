"""Redémarrage HTTP réel, avec identité fictive et bases SQLite temporaires."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

import httpx


def serve(port):
    # Évite le chargement des modèles documentaires dans ce test du workflow.
    agent = types.ModuleType("agent")
    agent.ask_structured = agent.ask_photo = lambda *args: None
    sys.modules["agent"] = agent
    import api
    import maintenance_core as core
    from workflow import TicketWorkflow
    import uvicorn

    class LocalClient:
        def __init__(self, user):
            self.user = user

        def get_equipment_history(self, equipment_id):
            return core.get_equipment_history(self.user, equipment_id)

        def get_open_tickets(self, equipment_id):
            return core.get_open_tickets(self.user, equipment_id)

        def issue_approval_token(self, equipment_id, title, description):
            return core.issue_approval_token(self.user, equipment_id, title, description)

        def create_ticket(self, equipment_id, title, description, token):
            return core.create_ticket(self.user, equipment_id, title, description, token)

    workflow = TicketWorkflow(client_factory=LocalClient,
                              checkpoint_path=os.environ["MAINT_WORKFLOW_DB_PATH"])
    api._ticket_workflow = lambda: workflow
    server = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="error"))

    @api.app.post("/__test_shutdown")
    def shutdown_test_server():
        server.should_exit = True
        return {"status": "stopping"}

    try:
        server.run()
    finally:
        workflow.close()


class RestartTests(unittest.TestCase):
    def test_pending_approval_survives_api_restart_and_is_owned(self):
        with tempfile.TemporaryDirectory() as folder:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            alice, bob = "a" * 48, "b" * 48
            env = {**os.environ, "MAINT_DB_PATH": str(Path(folder) / "maintenance.db"),
                   "MAINT_SECRET_FILE": str(Path(folder) / "secret"),
                   "MAINT_WORKFLOW_DB_PATH": str(Path(folder) / "checkpoints.db"),
                   "MAINT_API_TOKENS": json.dumps({alice: "alice", bob: "bob"}),
                   "MAINT_EQUIPMENT_ACCESS": json.dumps({"alice": ["C-310"], "bob": ["P-200"]}),
                   "MAINT_RATE_LIMIT": "1000", "PYTHONDONTWRITEBYTECODE": "1"}
            base = f"http://127.0.0.1:{port}"
            headers = lambda token: {"Authorization": f"Bearer {token}"}

            def start():
                proc = subprocess.Popen([sys.executable, "-B", __file__, "--serve", str(port)],
                                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                for _ in range(100):
                    if proc.poll() is not None:
                        raise RuntimeError("Le serveur API de test s'est arrêté.")
                    try:
                        if httpx.get(base + "/health", timeout=0.5).status_code == 200:
                            return proc
                    except httpx.TransportError:
                        pass
                    time.sleep(0.1)
                proc.terminate()
                proc.wait(timeout=10)
                raise TimeoutError("Démarrage API de test trop long.")

            def stop(proc):
                try:
                    httpx.post(base + "/__test_shutdown", timeout=5).raise_for_status()
                    proc.wait(timeout=20)
                except (httpx.HTTPError, subprocess.TimeoutExpired):
                    proc.terminate()
                    proc.wait(timeout=10)
                    raise

            proc = start()
            try:
                response = httpx.post(base + "/agent/requests", headers=headers(alice),
                                      json={"question": "Compresseur C-310 défaut F11, prépare un ticket."})
                self.assertEqual(response.status_code, 200, response.text)
                draft = response.json()
                self.assertTrue(draft["paused"])
            finally:
                stop(proc)
            proc = start()
            try:
                url = base + "/agent/requests/" + draft["thread_id"]
                self.assertEqual(httpx.get(url, headers=headers(bob)).status_code, 404)
                self.assertEqual(httpx.get(url, headers=headers(alice)).json()["content_hash"],
                                 draft["content_hash"])
                decision = {"approved": True, "content_hash": draft["content_hash"]}
                self.assertEqual(httpx.post(url + "/decision", headers=headers(bob),
                                            json=decision).status_code, 404)
                result = httpx.post(url + "/decision", headers=headers(alice), json=decision)
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["status"], "created")
                self.assertEqual(httpx.post(url + "/decision", headers=headers(alice),
                                            json=decision).status_code, 409)
            finally:
                stop(proc)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--serve":
        serve(int(sys.argv[2]))
    else:
        unittest.main()
