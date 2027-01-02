"""Tests isolés du staging, sans réseau ni chargement de modèle."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from l2_annotations import analyze
from l2_automation import step
from l2_documents import allowed_url, eligible, reviewed_license, REVIEWED_COMMONS
from l2_embeddings import check_vector
from l2_fixture import create, queries
from l2_extract import extract
from l2_retrieval import cosine, fuse, metrics, ranked_pages
from l2_stage_io import confined, put_bytes, read_json
from l2_vlm import quality
from l2_training_gate import check


class AutomationTests(unittest.TestCase):
    def test_license_gate(self):
        info = {"mime": "application/pdf", "size": 100, "url": "https://upload.wikimedia.org/a.pdf",
                "extmetadata": {"LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                                "LicenseShortName": {"value": "CC BY 4.0"},
                                "Artist": {"value": "Auteur"}}}
        self.assertTrue(eligible(info))
        info["extmetadata"]["Restrictions"] = {"value": "restricted"}
        self.assertFalse(eligible(info))
        self.assertFalse(allowed_url("https://upload.wikimedia.org.evil.test/a", {"upload.wikimedia.org"}))

    def test_staging_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x"
            put_bytes(path, b"a")
            put_bytes(path, b"a")
            with self.assertRaises(ValueError):
                put_bytes(path, b"b")
            with self.assertRaises(ValueError):
                confined(tmp, Path(tmp).parent / "outside")

    def test_checkpoint_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def action(d):
                put_bytes(d / "result", b"ok")
                return {"status": "passed"}
            first = step(root, "sample", "sig", action)
            self.assertEqual(first, step(root, "sample", "sig", lambda _: self.fail("reprise")))
            with self.assertRaises(ValueError):
                step(root, "sample", "other", action)
            (root / "sample/result").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                step(root, "sample", "sig", action)

    def test_pdf_fixture_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = create(root / "fixtures")
            data = extract(manifest, root / "extracted")
            self.assertEqual(len(data["documents"]), 3)
            self.assertEqual(len(data["figures"]), 3)
            self.assertTrue(all(f["synthetic"] and f["page"] == 1 and f["access"] == "staging_only"
                                for f in data["figures"]))
            queries(root / "extracted/figures.json", root / "queries.json")
            self.assertEqual(len(read_json(root / "queries.json")), 3)

    def test_pseudolabels_are_never_human(self):
        rows = [{"id": "1", "question": "pression pompe service", "split": "train",
                 "candidates": [{"document": "a.pdf", "page": 1, "text": "pression pompe service"}]},
                {"id": "2", "question": "pression moteur", "split": "test",
                 "candidates": [{"document": "a.pdf", "page": 1, "text": "pression pompe service"}]}]
        result = analyze(rows)
        self.assertEqual(result["human_validated"], 0)
        self.assertEqual(result["proposals"][0]["status"], "pending")
        self.assertIn("fuite_document", [i["issue"] for i in result["issues"]])

    def test_vectors_and_rrf(self):
        self.assertEqual(check_vector([1., 0.], 2), [1., 0.])
        for v in ([0., 0.], [float("nan"), 0.], [1.]):
            with self.assertRaises(ValueError):
                check_vector(v, 2)
        with self.assertRaises(ValueError):
            cosine([1], [1, 2])
        a = (("doc", 1), ({}, .9))
        b = (("doc", 2), ({}, .1))
        self.assertEqual(fuse([[a, b], [b, a]])[0], ("doc", 1))
        self.assertEqual(metrics([("doc", 1)], {("doc", 1)})["mrr10"], 1)

    def test_access_filter(self):
        items = [{"record": {"document_sha256": "a", "page": 1, "access": "private"}, "vector": [1.]},
                 {"record": {"document_sha256": "b", "page": 2, "access": "staging_only"}, "vector": [1.]}]
        self.assertEqual([k for k, _ in ranked_pages(items, [1.])], [("b", 2)])

    def test_uniform_image(self):
        with Image.new("RGB", (128, 128), "white") as image:
            self.assertFalse(quality(image)["usable"])

    def test_reviewed_license_requires_exact_author(self):
        title = next(iter(REVIEWED_COMMONS))
        info = {"mime": "application/pdf", "size": 100, "url": "https://upload.wikimedia.org/a.pdf",
                "extmetadata": {"LicenseShortName": {"value": "Public domain"},
                                "Artist": {"value": REVIEWED_COMMONS[title]["author"]}}}
        self.assertIsNotNone(reviewed_license("File:" + title, info))
        info["extmetadata"]["Artist"]["value"] = "Unknown"
        self.assertIsNone(reviewed_license("File:" + title, info))

    def test_pending_dataset_blocks_training(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pending.jsonl"
            path.write_text('{"id":"1","status":"pending"}', encoding="utf-8")
            result = check(path)
            self.assertEqual(result["status"], "blocked")
            self.assertEqual(result["human_validated"], 0)


if __name__ == "__main__":
    unittest.main()
