"""Étape 3 : consomme les demandes de poste déposées dans Storage/demandes.

Entrée  : fichier .json = un objet ou une liste d'objets {id, description, statut, poste}
Sortie  : Storage/job_desc/<id>.json = {id, poste, description, statut, date_reception, date_statut}

Règles (la comparaison se fait sur l'id seul) :
  - id inconnu                        -> demande créée
  - id connu, statut identique        -> rien (description et poste reçus sont ignorés)
  - id connu, statut différent        -> statut et date_statut mis à jour
La description n'est jamais modifiée après la première réception.

Tout fichier qui n'est pas un .json (ou .JSON) part aussi en quarantaine ; les fichiers cachés
ou temporaires sont laissés en place.

Fichier source : archivé dans demandes_archive/<date>/ si tout est valide, sinon déplacé dans
demandes_quarantaine/<date>/ avec un .erreur.txt (les éléments valides du fichier sont tout de même appliqués).
"""

import json
import re
import shutil
import unicodedata
from datetime import datetime

import config
from commun.contrat import Resultat
from commun.fichiers import a_ignorer, ecrire_json, est_stable


def normaliser_statut(valeur) -> str | None:
    """'Ouvert', 'ouverte' -> 'ouvert' ; 'Clôturé', 'cloturer' -> 'cloture' ; sinon None."""
    if not isinstance(valeur, str):
        return None
    s = unicodedata.normalize("NFKD", valeur).encode("ascii", "ignore").decode().strip().lower()
    if s.startswith("ouvert"):
        return "ouvert"
    if s.startswith("clotur"):
        return "cloture"
    return None


def _nom_fichier(id_demande: str) -> str:
    """L'id est libre : on le rend sûr comme nom de fichier ('A/1' -> 'A_1')."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", id_demande).lstrip(".") or "_"


def _valider(rec) -> tuple[dict | None, str | None]:
    if not isinstance(rec, dict):
        return None, "ce n'est pas un objet JSON"
    erreurs = []

    id_brut = rec.get("id")
    id_demande = str(id_brut).strip() if isinstance(id_brut, (str, int)) and not isinstance(id_brut, bool) else ""
    if not id_demande:
        erreurs.append("id manquant")

    description = rec.get("description")
    if not isinstance(description, str) or not description.strip():
        erreurs.append("description manquante ou vide")

    poste = rec.get("poste")
    if not isinstance(poste, str) or not poste.strip():
        erreurs.append("poste manquant ou vide")

    statut = normaliser_statut(rec.get("statut"))
    if statut is None:
        erreurs.append(f"statut inconnu ({rec.get('statut')!r} : attendu ouvert ou cloture)")

    if erreurs:
        return None, "; ".join(erreurs)
    return {"id": id_demande, "poste": poste.strip(), "description": description,
            "statut": statut}, None


def appliquer(demande: dict, maintenant: str) -> str:
    """Crée ou met à jour job_desc/<id>.json. Renvoie une phrase décrivant ce qui a été fait."""
    cible = config.JOB_DESC / f"{_nom_fichier(demande['id'])}.json"

    if not cible.exists():
        ecrire_json(cible, {
            "id": demande["id"],
            "poste": demande["poste"],
            "description": demande["description"],
            "statut": demande["statut"],
            "date_reception": maintenant,
            "date_statut": maintenant,
        })
        return f"créée ({demande['statut']})"

    etat = json.loads(cible.read_text(encoding="utf-8"))
    if etat.get("id") != demande["id"]:
        raise ValueError(f"nom de fichier {cible.name} déjà utilisé par l'id {etat.get('id')!r}")
    if etat["statut"] == demande["statut"]:
        return "inchangée"
    ancien = etat["statut"]
    etat["statut"] = demande["statut"]
    etat["date_statut"] = maintenant
    ecrire_json(cible, etat)
    return f"statut {ancien} -> {demande['statut']}"


def _ranger(fichier, jour: str, erreurs: list[str]) -> None:
    racine = config.DEMANDES_QUARANTAINE if erreurs else config.DEMANDES_ARCHIVE
    dossier = racine / jour
    dossier.mkdir(parents=True, exist_ok=True)
    cible = dossier / f"{datetime.now():%H%M%S}_{fichier.name}"
    shutil.move(str(fichier), str(cible))
    if erreurs:
        (dossier / f"{cible.name}.erreur.txt").write_text("\n".join(erreurs), encoding="utf-8")
        print(f"[demandes] {fichier.name} -> demandes_quarantaine/{jour} ({len(erreurs)} erreur(s))")
    else:
        print(f"[demandes] {fichier.name} -> demandes_archive/{jour}")


def executer(contexte, entrees) -> Resultat:
    jour = f"{datetime.now():%Y-%m-%d}"
    # Ordre d'arrivée : si deux fichiers concernent le même id, le plus récent s'applique en dernier.
    fichiers = sorted((f for f in config.DEMANDES.iterdir() if f.is_file() and not a_ignorer(f)),
                      key=lambda p: (p.stat().st_mtime, p.name))
    if not fichiers:
        print("[demandes] aucun fichier")
        return Resultat()
    produits, toutes_erreurs = [], []

    for fichier in fichiers:
        if not est_stable(fichier):
            print(f"[demandes] {fichier.name} : encore en copie, ignoré")
            continue

        if fichier.suffix.lower() != ".json":
            raison = "format non pris en charge : seuls les fichiers .json sont acceptés"
            _ranger(fichier, jour, [raison])
            toutes_erreurs.append(f"{fichier.name} : {raison}")
            continue

        erreurs: list[str] = []
        try:
            data = json.loads(fichier.read_text(encoding="utf-8-sig"))
            elements = data if isinstance(data, list) else [data]
            if not elements:
                erreurs.append("aucune demande dans le fichier")
        except Exception as e:
            elements = []
            erreurs.append(f"fichier illisible : {type(e).__name__}: {e}")

        for i, rec in enumerate(elements, start=1):
            demande, erreur = _valider(rec)
            if erreur:
                erreurs.append(f"élément {i} : {erreur}")
                continue
            try:
                resultat = appliquer(demande, datetime.now().isoformat(timespec="seconds"))
            except Exception as e:  # une demande en échec ne bloque pas les suivantes
                erreurs.append(f"élément {i} (id {demande['id']}) : {type(e).__name__}: {e}")
                continue
            print(f"[demandes] {demande['id']} : {resultat}")
            if resultat != "inchangée":
                produits.append(demande["id"])

        _ranger(fichier, jour, erreurs)
        toutes_erreurs += [f"{fichier.name} : {e}" for e in erreurs]

    return Resultat.de(produits, toutes_erreurs)
