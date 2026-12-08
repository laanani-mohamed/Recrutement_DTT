"""Lecture et écriture de fichiers, partagées par les étapes."""

import json
import time

import config

TEMPORAIRES = {".tmp", ".part", ".crdownload"}


def est_stable(fichier) -> bool:
    """Faux si le fichier a été modifié très récemment (copie en cours)."""
    return time.time() - fichier.stat().st_mtime >= config.STABILITE_S


def a_ignorer(fichier) -> bool:
    """Fichier caché (.DS_Store), fichier de travail d'Office ou copie en cours : ni traité, ni déplacé."""
    return fichier.name.startswith((".", "~$")) or fichier.suffix.lower() in TEMPORAIRES


def lire_json(chemin):
    return json.loads(chemin.read_text(encoding="utf-8-sig"))   # -sig : tolère un fichier édité sous Windows


def ecrire_json(chemin, data) -> None:
    """.tmp puis renommage : jamais de JSON tronqué visible."""
    tmp = chemin.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(chemin)
