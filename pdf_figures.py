"""Extraction mémoire de figures PDF, sans écriture ni indexation."""
from dataclasses import dataclass
import hashlib
import logging
import re

from document_text import should_render_figure_page


@dataclass(frozen=True)
class FigureAsset:
    data: bytes
    extension: str
    kind: str
    page_caption: str


def figure_id(source, version, page_number, data):
    """Identifiant stable d'une figure dans une version et une page données."""
    digest = hashlib.sha256(data).hexdigest()
    identity = f"{source}\0{version}\0{page_number}\0{digest}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def page_caption(text):
    """Légende de page telle qu'extraite, sans l'attribuer à une image précise."""
    match = re.search(r"(?im)^\s*(?:figure|fig\.?)\s*\d+[^\n]*", text or "")
    return match.group(0).strip()[:500] if match else ""


def extract_figures(document, page, text):
    """Extrait les raster distincts et rend les pages légendées à tracés vectoriels."""
    assets, seen, contents = [], set(), set()
    caption = page_caption(text)
    for image in page.get_images(full=True):
        xref = image[0]
        if xref in seen:
            continue
        seen.add(xref)
        data = document.extract_image(xref)
        if not data or min(data["width"], data["height"]) < 100:
            continue
        digest = hashlib.sha256(data["image"]).digest()
        if digest in contents:
            continue
        contents.add(digest)
        assets.append(FigureAsset(data["image"], data["ext"], "raster", caption))
    drawings = False
    if caption and assets:
        try:
            drawings = bool(page.get_drawings())
        except Exception as exc:
            logging.getLogger(__name__).warning("Tracés non vérifiés (%s), rendu de page conservé.",
                                                type(exc).__name__)
            drawings = True
    if should_render_figure_page(text, has_raster_images=bool(assets),
                                 has_vector_drawings=drawings):
        assets.append(FigureAsset(page.get_pixmap(dpi=130).tobytes("png"), "png",
                                  "page_render", caption))
    return assets
