"""Identité d'un candidat sous une forme comparable : sert aux doublons et à la purge."""

import re

from commun.passages import normaliser


def mots(texte) -> frozenset:
    """Mots d'un nom, sans accents ni casse ni ordre : « BENALI Amal » = « Amal Benali »."""
    return frozenset(re.findall(r"[a-z]+", normaliser(str(texte or ""))))


def telephone(texte) -> str:
    chiffres = re.sub(r"\D", "", str(texte or ""))
    return chiffres[-9:] if len(chiffres) >= 9 else ""        # sans l'indicatif ni le 0 initial


def identite(cv: dict) -> dict:
    email = str(cv.get("email") or "").strip().lower()
    return {"emails": {email} - {""}, "telephones": {telephone(cv.get("telephone"))} - {""},
            "noms": {mots(cv.get("nom_complet"))} - {frozenset()}}


def meme_personne(a: dict, b: dict) -> bool:
    """Clé de doublon : même nom ET (même e-mail OU même téléphone). Sans ces champs, jamais de doublon."""
    i, j = identite(a), identite(b)
    return bool(i["noms"] & j["noms"]) and bool(i["emails"] & j["emails"] or i["telephones"] & j["telephones"])
