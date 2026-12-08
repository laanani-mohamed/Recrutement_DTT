"""Étape 4 : transforme la description de chaque demande ouverte en exigences.

Entrée : Storage/job_desc/<id>.json
Sortie : Storage/job_spec/<id>.json = {id, poste, modele, date_generation, exigences}
         exigences = [{id, categorie: must_have | nice_to_have, texte, mots_cles}]

Le fichier sert directement au matching, sans validation humaine.
Un fichier existant n'est jamais réécrit : le supprimer pour le régénérer.
"""

from datetime import datetime

import config
from commun.contrat import Resultat
from commun.fichiers import ecrire_json, lire_json
from commun.schemas import CONSIGNES_OFFRE, SCHEMA_OFFRE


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


def executer(contexte, entrees) -> Resultat:
    a_faire, produits, erreurs = [], [], []
    for fichier in sorted(config.JOB_DESC.glob("*.json")):
        try:
            demande = lire_json(fichier)
            if demande["statut"] == "ouvert" and not (config.JOB_SPEC / fichier.name).exists():
                a_faire.append((fichier.name, {k: demande[k] for k in ("id", "poste", "description")}))
        except (OSError, ValueError, KeyError, TypeError) as e:  # un fichier abîmé ne bloque pas les autres
            print(f"[exigences] {fichier.name} ignoré : {type(e).__name__}: {e}")
            erreurs.append(f"{fichier.name} : {type(e).__name__}: {e}")
    if not a_faire:
        print("[exigences] rien à faire")
        return Resultat.de(erreurs=erreurs)

    modele = contexte.nuextract()

    for nom, demande in a_faire:
        try:
            data, stats = modele.extraire(demande["description"], SCHEMA_OFFRE,
                                          instructions=CONSIGNES_OFFRE, temperature=0.0)
            exigences = exigences_depuis(data)
            if not exigences:
                raise ValueError("aucune exigence extraite")
        except Exception as e:  # une demande en échec ne bloque pas les suivantes
            print(f"[exigences] {demande['id']} : échec ({type(e).__name__}: {e})")
            erreurs.append(f"{demande['id']} : {type(e).__name__}: {e}")
            continue

        ecrire_json(config.JOB_SPEC / nom, {
            "id": demande["id"],
            "poste": demande["poste"],
            "modele": config.FICHIER_MODELE,
            "date_generation": datetime.now().isoformat(timespec="seconds"),
            "exigences": exigences,
        })
        produits.append(demande["id"])
        print(f"[exigences] {demande['id']} : {len(exigences)} exigences -> job_spec/{nom} "
              f"({stats['temps_s']} s)")

    return Resultat.de(produits, erreurs)
