"""Diagnostic temporaire des sorties de Moondream sur une figure locale.

Le script appelle uniquement Ollama; il ne modifie ni le code de production,
ni l'image, ni l'index documentaire.
"""
import ast
import json
import os
import time
from io import BytesIO
from pathlib import Path

os.environ["VLM_MODEL"] = "moondream:1.8b"

import ollama
from PIL import Image
from pydantic import ValidationError

from schemas import VisualObservation
from vlm_config import VLM_TIMEOUT


ROOT = Path(__file__).resolve().parent
IMAGE_PATH = ROOT / "data" / "images" / "p4_0.png"
SOURCE_PATH = ROOT / "photo_analysis.py"
MODEL = "moondream:1.8b"
OPTIONS = {"temperature": 0, "num_predict": 150}


def production_prompt():
    tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "observe_photo":
            for statement in node.body:
                if isinstance(statement, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "prompt"
                    for target in statement.targets
                ):
                    return _join_string_literals(statement.value)
    raise RuntimeError("Prompt de observe_photo() introuvable.")


def _join_string_literals(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _join_string_literals(node.left) + _join_string_literals(node.right)
    raise ValueError("Expression de prompt inattendue dans observe_photo().")


def report_result(index, label, prompt, raw, seconds):
    print(f"\n{'=' * 18} ESSAI {index} — {label} {'=' * 18}")
    print("Prompt exact :")
    print(prompt)
    print(f"Options : {OPTIONS}")
    print(f"Délai Ollama : {VLM_TIMEOUT} s")
    print(f"Temps observé : {seconds:.2f} s")
    print("Contenu brut :")
    print(repr(raw))
    print(f"Nombre de caractères : {len(raw)}")

    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        print(f"JSON valide : non ({type(exc).__name__})")
        print("VisualObservation : non applicable")
        print("observations : non applicable; le texte libre n'est pas validé")
        print("Nombre d'observations : non applicable")
        return

    print("JSON valide : oui")
    try:
        observation = VisualObservation.model_validate(payload)
    except ValidationError as exc:
        print(f"VisualObservation : invalide ({type(exc).__name__})")
        observations = payload.get("observations") if isinstance(payload, dict) else None
        print(f"observations JSON : {observations!r}")
        print("Nombre d'observations validées : non applicable")
        return

    print(f"VisualObservation : {observation.model_dump()}")
    print(f"observations : {observation.observations!r}")
    print(f"Nombre d'observations : {len(observation.observations)}")


def main():
    if not IMAGE_PATH.is_file():
        print(f"ERREUR : image absente : {IMAGE_PATH}")
        return 2

    schema_text = json.dumps(VisualObservation.model_json_schema(), ensure_ascii=False, indent=2)
    current_prompt = production_prompt()
    prompts = [
        ("français simple", "Décris précisément ce que tu vois dans cette image.", False),
        ("anglais simple", "Describe exactly what you see in this image.", False),
        (
            "demande JSON explicite sans format",
            "Décris précisément ce que tu vois dans cette image. Réponds uniquement avec un objet JSON valide conforme à ce schéma :\n"
            + schema_text
            + "\nN'ajoute aucun texte avant ou après l'objet JSON.",
            False,
        ),
        ("prompt de production avec format JSON contraint", current_prompt, True),
    ]

    try:
        client = ollama.Client(timeout=VLM_TIMEOUT)
        # Une seule lecture et un seul encodage mémoire de l'image pour les quatre appels.
        with Image.open(IMAGE_PATH) as image:
            image.load()
            with BytesIO() as buffer:
                image.convert("RGB").save(buffer, format="PNG")
                image_bytes = buffer.getvalue()
    except Exception as exc:
        print(f"ERREUR Ollama ou préparation image; expérience arrêtée : {type(exc).__name__}: {exc}")
        return 2

    print(f"Image : {IMAGE_PATH.relative_to(ROOT)}")
    print(f"Modèle : {MODEL}")
    print(f"Options identiques : {OPTIONS}")
    print(f"Timeout identique : {VLM_TIMEOUT} s")

    for index, (label, prompt, constrained) in enumerate(prompts, start=1):
        request = {
            "model": MODEL,
            "options": OPTIONS,
            "messages": [{"role": "user", "content": prompt, "images": [image_bytes]}],
        }
        if constrained:
            request["format"] = VisualObservation.model_json_schema()
        started = time.perf_counter()
        try:
            response = client.chat(**request)
        except Exception as exc:
            elapsed = time.perf_counter() - started
            print(f"\n{'=' * 18} ESSAI {index} — {label} {'=' * 18}")
            print(f"Prompt exact :\n{prompt}")
            print(f"Options : {OPTIONS}; timeout : {VLM_TIMEOUT} s")
            print(f"Erreur après {elapsed:.2f} s : {type(exc).__name__}: {exc}")
            name = type(exc).__name__.lower()
            if "connect" in name or "connection" in name or "connect" in str(exc).lower():
                print("Ollama inaccessible : arrêt des essais restants.")
                return 2
            continue

        elapsed = time.perf_counter() - started
        content = response.message.content
        report_result(index, label, prompt, content or "", elapsed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
