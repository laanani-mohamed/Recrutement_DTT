"""Étape 4 : transforme la description de chaque demande ouverte en exigences.

Entrée : Storage/job_desc/<id>.json
Sortie : Storage/job_spec/<id>.json = {id, poste, modele, date_generation, exigences}
         exigences = [{id, type, origine, categorie, texte, outils, mode, annees_min, annees_max, niveau_min, domaine}]
         type : outil | annees | diplome | competence | qualite (les qualités ne sont pas notées)

Le fichier sert directement au matching, sans validation humaine.
Un fichier existant n'est jamais réécrit : le supprimer pour le régénérer.
"""

import re
from datetime import datetime

import config
from commun.contrat import Resultat
from commun.fichiers import ecrire_json, lire_json
from commun.passages import normaliser
from commun.schemas import CONSIGNES_OFFRE, SCHEMA_OFFRE


TYPES = ("outil", "annees", "diplome", "competence", "qualite")


def _entier(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _liste(v) -> list[str]:
    v = [v] if isinstance(v, str) else v or []
    return [x.strip() for x in v if isinstance(x, str) and x.strip()]


def exigences_depuis(data: dict) -> list[dict]:
    """Réponse du modèle -> exigences typées, sans vides ni doublons. Une exigence incohérente devient « competence »."""
    vus, exigences = set(), []
    for e in data.get("exigences") or []:
        if not isinstance(e, dict):
            continue
        texte = (e.get("texte") or "").strip(" -•*\n\t")
        if not texte or texte.lower() in vus:
            continue
        vus.add(texte.lower())
        type_, outils, domaine = e.get("type"), _liste(e.get("outils")), _liste(e.get("domaine"))
        annees_min, niveau = _entier(e.get("annees_min")), _entier(e.get("niveau_min"))
        t = normaliser(texte)
        if type_ == "annees" and annees_min is None:           # filet de sécurité : lire le nombre dans le texte
            m = re.search(r"(\d+)\s*(?:\+\s*)?ans", t)
            annees_min = int(m[1]) if m else None
        if type_ == "diplome" and niveau is None:
            m = re.search(r"bac\s*\+\s*(\d)", t)
            niveau = int(m[1]) if m else None
        if type_ not in TYPES or (type_ == "outil" and not outils) or (type_ == "annees" and annees_min is None) \
                or (type_ == "diplome" and niveau is None and not domaine):
            type_ = "competence"
        exigences.append({"id": f"E{len(exigences) + 1}", "type": type_,
                          "origine": e.get("origine") if e.get("origine") in ("profil", "mission") else "profil",
                          "categorie": "nice_to_have" if e.get("categorie") == "nice_to_have" else "must_have",
                          "texte": texte, "outils": outils,
                          "mode": "un_parmi" if e.get("mode") == "un_parmi" else "tous",
                          "annees_min": annees_min, "annees_max": _entier(e.get("annees_max")),
                          "niveau_min": niveau, "domaine": domaine})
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
