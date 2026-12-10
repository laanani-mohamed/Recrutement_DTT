"""Lecture du texte d'un PDF, sans le texte qu'un lecteur humain ne voit pas.

Écarté : texte transparent ou en mode « invisible », texte trop petit pour être lu, texte sans contraste
avec son fond (blanc sur blanc, couleur du fond, recouvert par une forme).
Gardé : la couche OCR invisible posée sur une page scannée (elle double une image lisible).
ponytail: un mot caché posé sur une photo ou sur du texte visible peut encore passer.
"""

import pymupdf

SEUIL_CONTRASTE = 20   # écart minimal de couleur (sur 255) dans la zone du texte pour qu'il soit lisible
TAILLE_MIN = 4         # en points : en dessous, illisible
DPI = 96


def parse_pages(spec, n_pages):
    """'1' | '1-2' | '1,3,5-6' | 'all' -> liste de numéros de page (à partir de 1)."""
    if str(spec).strip().lower() == "all":
        return list(range(1, n_pages + 1))
    pages = []
    for part in str(spec).split(","):
        part = part.strip()
        if "-" in part:
            a, b = map(int, part.split("-"))
            pages.extend(range(a, b + 1))
        elif part:
            pages.append(int(part))
    hors = [p for p in pages if not 1 <= p <= n_pages]
    if hors:
        raise ValueError(f"Pages {hors} hors limites (le PDF a {n_pages} pages)")
    return pages


def _contraste(image, zone) -> int:
    """Plus grand écart de couleur dans la zone de l'image (0 = uniforme : rien à voir)."""
    r = zone.irect & image.irect
    if r.is_empty:
        return 0
    donnees, n, ecart = image.samples, image.n, 0
    lignes = [donnees[y * image.stride + r.x0 * n: y * image.stride + r.x1 * n] for y in range(r.y0, r.y1)]
    for canal in range(3):
        valeurs = [ligne[canal::n] for ligne in lignes]
        ecart = max(ecart, max(map(max, valeurs)) - min(map(min, valeurs)))
    return ecart


def _texte_visible(page) -> tuple[str, int]:
    """(texte lisible de la page, nombre de lettres écartées)."""
    image = page.get_pixmap(dpi=DPI)
    vers_image = page.rotation_matrix * pymupdf.Matrix(DPI / 72, DPI / 72)
    surface = abs(page.rect.get_area())
    scan = any(abs(pymupdf.Rect(i["bbox"]).get_area()) >= 0.8 * surface for i in page.get_image_info())

    lignes, ecartes = [], 0
    for bloc in page.get_text("dict")["blocks"]:
        for ligne in bloc.get("lines", []):
            gardes = []
            for s in ligne["spans"]:
                lisible = not s["text"].strip() or (
                    s["size"] >= TAILLE_MIN
                    and (s.get("alpha", 255) > 0 or scan)
                    and _contraste(image, pymupdf.Rect(s["bbox"]) * vers_image) >= SEUIL_CONTRASTE)
                if lisible:
                    gardes.append(s["text"])
                else:
                    ecartes += sum(ch.isalpha() for ch in s["text"])
            if "".join(gardes).strip():
                lignes.append("".join(gardes))
    if not ecartes:
        return page.get_text(), 0          # rien de caché : lecture habituelle, inchangée
    return "\n".join(lignes) + "\n", ecartes


def texte_pdf(pdf_path, pages="all"):
    """Renvoie (texte lisible, pages lues, nombre de pages, lettres invisibles écartées)."""
    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF protégé par un mot de passe.")
        liste = parse_pages(pages, len(doc))
        lus = [_texte_visible(doc[p - 1]) for p in liste]
        return "\n".join(t for t, _ in lus), liste, len(doc), sum(n for _, n in lus)
