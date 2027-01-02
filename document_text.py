"""Extraction de texte et détection de pages à figures avec OCR local facultatif."""
import logging
import os
import re

log = logging.getLogger(__name__)


def should_render_figure_page(text, *, has_raster_images, has_vector_drawings):
    """Rend aussi une page légendée si elle contient des dessins vectoriels.

    L'extraction raster ne suffit pas pour les schémas vectoriels. Le rendu de
    page reste conditionné à une légende de figure; lorsqu'une image raster est
    déjà extraite, il n'est ajouté que si la page contient aussi des tracés.
    """
    return has_figure_caption(text) and (not has_raster_images or has_vector_drawings)


def has_figure_caption(text):
    """Détecte une légende Figure/Fig. numérotée sans dépendre de la casse."""
    return bool(re.search(r"\b(?:figure|fig\.?)\s*\d+\b", text or "", re.IGNORECASE))


def _scan_with_sparse_text(page, text):
    """Repère une page majoritairement raster avec peu de texte natif."""
    # Un en-tête ou pied de page natif peut accompagner un corps scanné.
    if len(text.strip()) >= 400 or not hasattr(page, "get_image_info"):
        return False
    try:
        area = page.rect.get_area()
        if not area:
            return False
        import pymupdf
        return any((pymupdf.Rect(image["bbox"]) & page.rect).get_area() >= .75 * area
                   for image in page.get_image_info())
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def page_text(page, extracted_text=None, *, ocr_enabled=None, language=None):
    """Retourne le texte et son mode d'extraction pour une page PyMuPDF."""
    text = page.get_text() if extracted_text is None else extracted_text
    if ocr_enabled is None:
        ocr_enabled = os.getenv("OCR_ENABLED", "1") == "1"
    mixed = bool(text.strip()) and ocr_enabled and _scan_with_sparse_text(page, text)
    if text.strip() and not mixed:
        return text, "text"
    if not ocr_enabled or (not mixed and not page.get_images(full=True)):
        return text, "empty"
    language = language or os.getenv("OCR_LANGUAGE", "eng")
    try:
        options = {"language": language, "dpi": 200, "full": True}
        if os.getenv("OCR_TESSDATA"):
            options["tessdata"] = os.environ["OCR_TESSDATA"]
        textpage = page.get_textpage_ocr(**options)
        recognized = page.get_text(textpage=textpage)
        if mixed and not recognized.strip():
            return text, "text_ocr_unavailable"
        if mixed and " ".join(text.split()) not in " ".join(recognized.split()):
            recognized = text.rstrip() + "\n" + recognized
        return recognized, "text_ocr" if mixed else "ocr"
    except Exception as exc:
        log.warning("OCR local indisponible pour la page : %s", exc)
        return (text, "text_ocr_unavailable") if mixed else ("", "ocr_unavailable")


def page_nodes(text, metadata, splitter):
    """Découpe une page sans perdre ses références documentaires."""
    from llama_index.core import Document

    if not text.strip():
        return []
    return splitter.get_nodes_from_documents([Document(text=text, metadata=dict(metadata))])
