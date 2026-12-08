"""Partie 3.1 : transforme la description de chaque demande ouverte en exigences.

Entrée : Storage/job_desc/<id>.json
Sortie : Storage/job_spec/<id>.json = {id, poste, valide, modele, date_generation, exigences}
         exigences = [{id, categorie: must_have | nice_to_have, texte, mots_cles}]

Le recruteur relit le fichier, le corrige, puis met "valide": true (sinon pas de matching).
Un fichier existant n'est jamais réécrit : le supprimer pour le régénérer.

Usage : python structurer_demandes.py
"""

import json
from datetime import datetime

import config
from consume_demandes import _ecrire
from schemas import CONSIGNES_OFFRE, SCHEMA_OFFRE


def exigences_depuis(data: dict) -> list[dict]:
    """Réponse du modèle -> liste d'exigences, sans vides ni doublons."""
    vus, exigences = set(), []
    for categorie in ("must_have", "nice_to_have"):
        for texte in data.get(categorie) or []:
            texte = (texte or "").strip(" -•*\n\t")
            if texte and texte.lower() not in vus:
                vus.add(texte.lower())
                exigences.append({"id": f"E{len(exigences) + 1}", "categorie": categorie,
                                  "texte": texte, "mots_cles": []})
    return exigences


def structurer() -> None:
    config.creer_dossiers()
    a_faire = []
    for fichier in sorted(config.JOB_DESC.glob("*.json")):
        demande = json.loads(fichier.read_text(encoding="utf-8"))
        if demande["statut"] == "ouvert" and not (config.JOB_SPEC / fichier.name).exists():
            a_faire.append((fichier.name, demande))
    if not a_faire:
        print("[exigences] rien à faire")
        return

    from nuextract import NuExtract  # import tardif : le modèle n'est chargé que s'il y a du travail
    modele = NuExtract()

    for nom, demande in a_faire:
        try:
            data, stats = modele.extraire(demande["description"], SCHEMA_OFFRE,
                                          instructions=CONSIGNES_OFFRE, temperature=0.0)
            exigences = exigences_depuis(data)
            if not exigences:
                raise ValueError("aucune exigence extraite")
        except Exception as e:  # une demande en échec ne bloque pas les suivantes
            print(f"[exigences] {demande['id']} : échec ({type(e).__name__}: {e})")
            continue

        _ecrire(config.JOB_SPEC / nom, {
            "id": demande["id"],
            "poste": demande["poste"],
            "valide": False,
            "modele": config.FICHIER_MODELE,
            "date_generation": datetime.now().isoformat(timespec="seconds"),
            "exigences": exigences,
        })
        print(f"[exigences] {demande['id']} : {len(exigences)} exigences -> job_spec/{nom} "
              f"({stats['temps_s']} s). À relire, puis mettre \"valide\": true")


if __name__ == "__main__":
    structurer()
