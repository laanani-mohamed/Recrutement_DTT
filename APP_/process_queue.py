"""Étape 2 : lit la queue dans l'ordre (date puis heure d'arrivée) et génère un JSON par CV.

Succès  : Storage/candidats/<date>/C00000000001.pdf + .json   (<date> = date de dépôt dans la queue)
Échec   : Storage/quarantaine/<date>/<nom>.pdf + <nom>.pdf.erreur.txt

Usage : python process_queue.py
"""

import json
import shutil

import config
from schemas import SCHEMA_CV


def prochain_id() -> str:
    """Attribue l'identifiant suivant : C + 11 chiffres (C00000000001, C00000000002, ...)."""
    try:
        dernier = int(config.COMPTEUR_ID.read_text().strip())
    except (FileNotFoundError, ValueError):
        dernier = 0
    numero = dernier + 1
    tmp = config.COMPTEUR_ID.with_suffix(".tmp")
    tmp.write_text(str(numero))
    tmp.replace(config.COMPTEUR_ID)
    return f"C{numero:011d}"


def _en_quarantaine(pdf, raison: str) -> None:
    dossier = config.QUARANTAINE / pdf.parent.name
    dossier.mkdir(parents=True, exist_ok=True)
    shutil.move(str(pdf), str(dossier / pdf.name))
    (dossier / f"{pdf.name}.erreur.txt").write_text(raison, encoding="utf-8")
    print(f"[queue] {pdf.name} -> quarantaine/{dossier.name} ({raison})")


def traiter() -> None:
    config.creer_dossiers()
    pdfs = sorted(config.QUEUE.glob("*/*.pdf"))  # YYYY-MM-DD/HHMMSS_nom : ordre alphabétique = ordre d'arrivée
    if not pdfs:
        print("[queue] vide")
        return

    from nuextract import NuExtract, texte_pdf  # import tardif : le modèle n'est chargé que s'il y a du travail
    modele = NuExtract()

    for pdf in pdfs:
        try:
            texte, pages, n_pages = texte_pdf(pdf, config.PAGES)
            if not texte.strip():
                raise ValueError("Aucun texte extractible (PDF scanné ? un OCR est nécessaire).")
            data, stats = modele.extraire(texte, SCHEMA_CV)
        except Exception as e:  # un CV en échec ne doit pas bloquer le reste de la queue
            _en_quarantaine(pdf, f"{type(e).__name__}: {e}")
            continue

        # L'id n'est attribué qu'en cas de succès : pas de trou dans la numérotation.
        id_cv = prochain_id()
        dossier = config.CANDIDATS / pdf.parent.name
        dossier.mkdir(parents=True, exist_ok=True)

        # JSON écrit en .tmp puis renommé : jamais de fichier tronqué visible.
        cible_json = dossier / f"{id_cv}.json"
        tmp = cible_json.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cible_json)
        shutil.move(str(pdf), str(dossier / f"{id_cv}.pdf"))
        print(f"[queue] {pdf.name} -> candidats/{dossier.name}/{id_cv} | {stats['tokens_prompt']} tok entrée, "
              f"{stats['tokens_sortie']} tok sortie, {stats['temps_s']} s")


if __name__ == "__main__":
    traiter()
