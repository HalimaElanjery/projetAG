"""PDF synthétiques en mémoire. Aucun manuel industriel n'est simulé comme réel."""
from io import BytesIO
import unittest

import pymupdf
from PIL import Image

from pdf_figures import extract_figures, page_caption, figure_id


class FigureTests(unittest.TestCase):
    def test_figure_identity_preserves_page_and_version(self):
        ident = figure_id("a.pdf", "1", 2, b"figure")
        self.assertEqual(ident, figure_id("a.pdf", "1", 2, b"figure"))
        self.assertNotEqual(ident, figure_id("a.pdf", "2", 2, b"figure"))
        self.assertNotEqual(ident, figure_id("a.pdf", "1", 3, b"figure"))

    def test_vector_figure_with_caption(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.draw_rect(pymupdf.Rect(30, 30, 150, 100))
            page.insert_text((30, 125), "Figure 1 : schema de test")
            assets = extract_figures(doc, page, page.get_text())
        self.assertEqual([a.kind for a in assets], ["page_render"])
        self.assertTrue(assets[0].data.startswith(b"\x89PNG"))
        self.assertIn("Figure 1", assets[0].page_caption)

    def test_raster_and_vector_on_same_page(self):
        with BytesIO() as buf:
            Image.new("RGB", (120, 120), "white").save(buf, "PNG")
            data = buf.getvalue()
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_image(pymupdf.Rect(30, 30, 150, 150), stream=data)
            page.draw_line((30, 160), (150, 160))
            page.insert_text((30, 180), "Fig. 2 : test mixte")
            assets = extract_figures(doc, page, page.get_text())
        self.assertEqual([a.kind for a in assets], ["raster", "page_render"])

    def test_text_only_does_not_invent_a_figure(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((30, 40), "Texte technique sans figure")
            self.assertEqual(extract_figures(doc, page, page.get_text()), [])
        self.assertEqual(page_caption("Texte sans légende"), "")


if __name__ == "__main__":
    unittest.main()
