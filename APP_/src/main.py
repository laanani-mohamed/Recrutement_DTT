"""Orchestrateur : appelle les étapes dans l'ordre de leurs dépendances et leur transmet les résultats.

Usage : python main.py [tout | cv | demandes | matching]
        python main.py purge <identifiant | e-mail | téléphone | nom> [--confirmer]
  tout      les six étapes (défaut)
  cv        réception et extraction des CV
  demandes  réception des demandes et préparation des exigences
  matching  vectorisation des nouveaux CV, puis classement
  purge     efface un candidat partout (voir purge.py)

Règles : une étape en panne fait ignorer celles qui en dépendent ; une étape sans travail ne bloque rien.
"""

import argparse
import fcntl
import json
import sys
import traceback
from contextlib import contextmanager
from datetime import datetime

import config
import purge
from commun.contrat import Contexte, Resultat
from etapes import cv_extraction, cv_reception, demande_exigences, demande_reception, matching, vectorisation

# (nom, module, dépend de), dans un ordre qui respecte les dépendances
ETAPES = [
    ("cv_reception",      cv_reception,      []),
    ("cv_extraction",     cv_extraction,     ["cv_reception"]),
    ("demande_reception", demande_reception, []),
    ("demande_exigences", demande_exigences, ["demande_reception"]),
    ("vectorisation",     vectorisation,     ["cv_extraction"]),
    ("matching",          matching,          ["vectorisation", "demande_exigences"]),
]
BRANCHES = {
    "tout": tuple(nom for nom, _, _ in ETAPES),
    "cv": ("cv_reception", "cv_extraction"),
    "demandes": ("demande_reception", "demande_exigences"),
    "matching": ("vectorisation", "matching"),
}


def lancer(branche: str = "tout") -> dict[str, Resultat]:
    config.creer_dossiers()
    contexte = Contexte()
    resultats: dict[str, Resultat] = {}
    for nom, module, depend_de in ETAPES:
        if nom not in BRANCHES[branche]:
            continue
        entrees = {d: resultats[d] for d in depend_de if d in resultats}
        bloquantes = [d for d, r in entrees.items() if r.statut in ("echec", "ignoree")]
        if bloquantes:
            resultats[nom] = Resultat("ignoree", message="dépend de " + ", ".join(bloquantes))
            continue
        if nom == "vectorisation":
            contexte.liberer()      # NuExtract ne sert plus : place pour Granite
        try:
            resultats[nom] = module.executer(contexte, entrees)
        except Exception as e:      # panne de l'étape (modèle introuvable, disque…)
            traceback.print_exc()
            resultats[nom] = Resultat("echec", message=f"{type(e).__name__}: {e}")
    return resultats


def rapport(branche: str, resultats: dict[str, Resultat]) -> None:
    """Résumé à l'écran, et une ligne dans journal/<date>.jsonl si quelque chose s'est passé.

    Le journal ne garde que des compteurs : aucun nom de fichier ni donnée de candidat (rien à y effacer)."""
    print()
    for nom, r in resultats.items():
        details = [f"{len(r.produits)} produit(s)" if r.produits else "",
                   f"{len(r.erreurs)} erreur(s)" if r.erreurs else "",
                   r.message]
        print(f"[main] {nom:<18} {r.statut:<8} {' | '.join(d for d in details if d)}".rstrip())
    if any(r.statut != "rien" for r in resultats.values()):
        maintenant = datetime.now()
        ligne = {"date": maintenant.isoformat(timespec="seconds"), "branche": branche,
                 "etapes": {nom: {"statut": r.statut, "produits": len(r.produits), "erreurs": len(r.erreurs),
                                  "message": r.message.split(":")[0] if r.statut == "echec" else r.message}
                            for nom, r in resultats.items()}}
        with open(config.JOURNAL / f"{maintenant:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


@contextmanager
def verrou(attendre: bool):
    """Un seul lancement à la fois. ponytail: fcntl, donc macOS et Linux seulement."""
    config.creer_dossiers()
    with open(config.STORAGE / ".verrou", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if attendre else fcntl.LOCK_NB))
        except BlockingIOError:
            sys.exit("[main] un autre lancement est en cours : réessayer plus tard")
        yield


def main(argv=None) -> int:
    parseur = argparse.ArgumentParser(description="Pipeline de recrutement local.")
    parseur.add_argument("branche", nargs="?", default="tout", choices=[*BRANCHES, "purge"])
    parseur.add_argument("cible", nargs="?", help="purge : identifiant, e-mail, téléphone ou nom du candidat")
    parseur.add_argument("--confirmer", action="store_true", help="purge : effacer réellement")
    args = parseur.parse_args(argv)
    branche = args.branche
    if branche == "purge":
        if not args.cible:
            parseur.error("purge : préciser le candidat")
        with verrou(attendre=True):          # jamais pendant un traitement qui recréerait les fichiers
            try:
                purge.purger(args.cible, args.confirmer)
            except ValueError as e:
                parseur.error(str(e))
        return 0
    if args.cible or args.confirmer:
        parseur.error("une cible ou --confirmer ne servent qu'avec purge")
    # Un passage fréquent (cv, demandes) renonce si c'est occupé ; le classement, lui, attend son tour.
    with verrou(attendre=branche in ("tout", "matching")):
        resultats = lancer(branche)
        rapport(branche, resultats)
    return 1 if any(r.statut == "echec" for r in resultats.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
