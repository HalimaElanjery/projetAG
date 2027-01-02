"""Tests déterministes de fusion, sans modèle, base ou téléchargement."""
import unittest
from dataclasses import dataclass

from multimodal_search import fuse_ranked, search_and_fuse, validate_vector


@dataclass
class Node:
    node_id: str
    metadata: dict


def figure(name, page):
    return Node(name, {"path": f"data/images/{name}.png", "source": "manuel.pdf",
                       "page": page, "type": "image", "version": "1.0"})


class MultimodalTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.c = figure("a", 2), figure("b", 3), figure("c", 4)

    def test_rrf_uses_ranks_not_scores(self):
        result = fuse_ranked([[(self.a, 0.99), (self.b, 0.1)],
                              [(self.c, 500), (self.b, -100)]])
        self.assertIs(result[0][0], self.b)
        self.assertEqual(result[0][1], 0.1)

    def test_duplicates_and_metadata(self):
        duplicate = Node("other-id", dict(self.a.metadata))
        result = fuse_ranked([[(self.a, 0.8), (self.a, 0.7)], [(duplicate, None)]])
        self.assertEqual(len(result), 1)
        self.assertIs(result[0][0], self.a)
        self.assertEqual(result[0][0].metadata["page"], 2)
        self.assertEqual(result[0][0].metadata["source"], "manuel.pdf")

    def test_missing_paths_do_not_collapse(self):
        a, b = Node("x", {}), Node("y", {})
        self.assertEqual(len(fuse_ranked([[(a, None), (b, None)]])), 2)

    def test_empty_results(self):
        self.assertEqual(search_and_fuse(lambda: [], lambda: []), [])

    def test_photo_branch_is_ranked_and_failure_isolated(self):
        result = search_and_fuse(lambda: [(self.a, 0.9), (self.b, 0.8)],
                                 image_search=lambda: [(self.b, None)])
        self.assertIs(result[0][0], self.b)
        def fail():
            raise RuntimeError("CLIP indisponible")
        self.assertIs(search_and_fuse(lambda: [(self.a, 0.9)], image_search=fail)[0][0], self.a)

    def test_branch_failure(self):
        def fail():
            raise ValueError("indisponible")
        self.assertEqual(search_and_fuse(fail, lambda: [(self.b, None)])[0][0], self.b)
        with self.assertRaises(RuntimeError):
            search_and_fuse(fail, fail)

    def test_weights_and_limit(self):
        result = fuse_ranked([[(self.a, 1)], [(self.b, None)]], weights=[1, 2], limit=1)
        self.assertEqual(result[0][0], self.b)
        with self.assertRaises(ValueError):
            fuse_ranked([[]], weights=[0])

    def test_vector_dimensions(self):
        vector = [0.0] * 512
        self.assertIs(validate_vector(vector), vector)
        with self.assertRaises(ValueError):
            validate_vector([0.0] * 768)

    def test_french_controlled_candidates(self):
        # Classements simulés pour vérifier la fusion, sans mesurer CLIP.
        query = "schéma de la pompe centrifuge"
        descriptions = {query: [(self.a, 0.82), (self.b, 0.71)]}
        images = {query: [(self.b, None), (self.c, None)]}
        result = search_and_fuse(lambda: descriptions[query], lambda: images[query])
        self.assertEqual(result[0][0].node_id, "b")


if __name__ == "__main__":
    unittest.main()
