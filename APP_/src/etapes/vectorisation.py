"""Étape 5 : calcule une seule fois les vecteurs de chaque CV et les range dans le stock.

Entrées : Storage/candidats/<date>/C….json     et  Storage/reference/*.json
Sorties : Storage/vecteurs/C….npz              et  Storage/reference/vecteurs/*.npz
          V (un vecteur par passage) + meta (passages, modèle, empreinte, CV d'origine)

Un CV signalé (champ « alertes », texte caché) n'est pas vectorisé.
Un CV n'est recalculé que si le texte de ses passages ou le modèle change.
Un vecteur dont le CV n'existe plus (ou n'est plus lisible) est supprimé : il reste une donnée personnelle.
"""

import hashlib
import json
import zipfile
from functools import lru_cache

import numpy as np

import config
from commun.contrat import Resultat
from commun.fichiers import lire_json
from commun.passages import decouper

MAX_SEQ = 512


@lru_cache(maxsize=1)
def _modele():
    from sentence_transformers import SentenceTransformer  # import tardif : lourd
    modele = SentenceTransformer(config.MODELE_EMBEDDING, device="cpu")
    modele.max_seq_length = MAX_SEQ
    return modele


def encoder(textes: list[str]) -> np.ndarray:
    """Vecteurs normalisés (le produit scalaire est le cosinus). Granite : aucun préfixe."""
    return np.asarray(_modele().encode(textes, normalize_embeddings=True, show_progress_bar=False),
                      dtype=np.float32)


def lire_vecteurs(fichier):
    """.npz -> (V, meta), ou None s'il est illisible."""
    try:
        with np.load(fichier) as d:
            return d["V"], json.loads(str(d["meta"]))
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
        return None


def synchroniser(fichiers, stock):
    """Met le stock en accord avec les CV. Renvoie (ids calculés, erreurs, nombre de vecteurs supprimés)."""
    stock.mkdir(parents=True, exist_ok=True)
    calcules, erreurs, presents = [], [], set()

    for chemin in fichiers:
        try:
            fiche = lire_json(chemin)
            if fiche.get("alertes"):       # texte caché : jamais vectorisé (son vecteur éventuel est supprimé)
                print(f"[vecteurs] {chemin.name} ignoré : {fiche['alertes']}")
                continue
            passages = decouper(fiche)
            if not passages:
                raise ValueError("aucun texte exploitable")
        except (OSError, ValueError, AttributeError, TypeError) as e:  # un CV illisible ne bloque pas les autres
            print(f"[vecteurs] {chemin.name} ignoré : {type(e).__name__}: {e}")
            erreurs.append(f"{chemin.name} : {type(e).__name__}: {e}")
            continue

        presents.add(chemin.stem)
        meta = {"passages": passages, "modele": config.MODELE_EMBEDDING,
                "source": chemin.relative_to(config.STORAGE).as_posix(),
                "empreinte": hashlib.sha256(json.dumps([config.MODELE_EMBEDDING, MAX_SEQ, passages]).encode()).hexdigest()}
        fichier = stock / f"{chemin.stem}.npz"
        deja = lire_vecteurs(fichier) if fichier.exists() else None
        if deja and (deja[1]["empreinte"], deja[1]["source"]) == (meta["empreinte"], meta["source"]):
            continue

        V = encoder([texte for _, texte in passages])
        tmp = stock / f"{chemin.stem}.tmp.npz"
        np.savez(tmp, V=V, meta=json.dumps(meta, ensure_ascii=False))
        tmp.replace(fichier)
        calcules.append(chemin.stem)

    orphelins = [f for f in stock.glob("*.npz") if f.stem not in presents]
    for f in orphelins:
        f.unlink()
    return calcules, erreurs, len(orphelins)


def executer(contexte, entrees) -> Resultat:
    nouveaux, erreurs, supprimes = synchroniser(sorted(config.CANDIDATS.glob("*/C*.json")), config.VECTEURS)
    reference, erreurs_ref, supprimes_ref = synchroniser(sorted(config.REFERENCE.glob("*.json")),
                                                         config.REFERENCE / "vecteurs")
    message = (f"{len(nouveaux)} CV vectorisés, {supprimes} vecteurs supprimés ; "
               f"référence : {len(reference)} calculés, {supprimes_ref} supprimés")
    print(f"[vecteurs] {message}")
    travail = nouveaux or erreurs or erreurs_ref or reference or supprimes or supprimes_ref
    return Resultat("ok" if travail else "rien", nouveaux, erreurs=erreurs + erreurs_ref, message=message)
