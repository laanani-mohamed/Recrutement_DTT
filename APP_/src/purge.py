"""Efface un candidat de tous les endroits de Storage/ où se trouvent ses données.

python src/main.py purge C00000000012                      liste ce qui serait effacé, sans rien toucher
python src/main.py purge "prenom.nom@mail.com" --confirmer  efface (définitif)
La cible est un identifiant, un e-mail, un téléphone ou un nom complet (au moins deux mots).

Parcouru : candidats, doublons, vecteurs, matching (offres ouvertes ET clôturées), inbox, queue, quarantaine et
reference. Le journal ne contient que des compteurs. Hors de portée : sauvegardes, sorties de console
redirigées dans un fichier, dépôt git.
Les CV sans texte (scans) ne peuvent pas être reconnus : ils sont signalés pour vérification à la main.
"""

import json
import re
from datetime import datetime

import config
from commun.fichiers import ecrire_json, lire_json
from commun.identite import identite, mots, telephone
from commun.passages import normaliser


def _requete(cible: str) -> dict:
    vide = {"emails": set(), "telephones": set(), "noms": set()}
    if "@" in cible:
        return {**vide, "emails": {cible.strip().lower()}}
    if telephone(cible) and not re.search(r"[A-Za-z]", cible):
        return {**vide, "telephones": {telephone(cible)}}
    if len(mots(cible)) >= 2:
        return {**vide, "noms": {mots(cible)}}
    raise ValueError("cible attendue : identifiant C…, e-mail, téléphone ou nom complet (au moins deux mots)")


def _correspond(a: dict, b: dict) -> bool:
    return any(a[k] & b[k] for k in a)


def _lire(chemin) -> dict:
    try:
        data = lire_json(chemin)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _texte_contient(texte: str, qui: dict) -> bool:
    plat = normaliser(texte)
    sans_separateurs = re.sub(r"(?<=\d)[ .()\-]+(?=\d)", "", plat)
    presents = mots(texte)
    return (any(e in plat for e in qui["emails"]) or any(t in sans_separateurs for t in qui["telephones"])
            or any(len(n) >= 2 and n <= presents for n in qui["noms"]))


def chercher(cible: str) -> dict:
    """Renvoie {ids, personnes, fichiers à effacer, a_verifier, identite} sans rien modifier."""
    # Les copies de matching/ comptent aussi : elles survivent à la suppression de l'original.
    fiches = [(p.stem, _lire(p)) for d in (config.CANDIDATS, config.DOUBLONS, config.MATCHING)
              for p in d.glob("*/C*.json")]

    if re.fullmatch(r"C\d{11}", cible.strip()):
        ids = {cible.strip()}
        qui = {"emails": set(), "telephones": set(), "noms": set()}
    else:
        qui = _requete(cible)
        ids = {i for i, cv in fiches if _correspond(qui, identite(cv))}
    # Les autres CV de la même personne : même e-mail ou même téléphone (pas le seul nom : homonymes).
    for i, cv in fiches:
        if i in ids:
            for k, v in identite(cv).items():
                qui[k] |= v
    forts = {"emails": qui["emails"], "telephones": qui["telephones"], "noms": set()}
    ids |= {i for i, cv in fiches if _correspond(forts, identite(cv))}

    fichiers, a_verifier = set(), []
    for i in ids:
        for d in (config.CANDIDATS, config.DOUBLONS, config.MATCHING):
            fichiers |= set(d.glob(f"*/{i}.*"))
        fichiers |= set(config.VECTEURS.glob(f"{i}.*"))

    # Hors des identifiants, le seul nom ne sert que si l'on ne connaît ni e-mail ni téléphone (homonymes).
    critere = {**qui, "noms": set()} if qui["emails"] or qui["telephones"] else qui

    # Groupe de référence : ses numéros sont indépendants, on compare l'identité.
    for p in config.REFERENCE.glob("*.json"):
        if _correspond(critere, identite(_lire(p))):
            fichiers |= {p} | set((config.REFERENCE / "vecteurs").glob(f"{p.stem}.*"))

    # CV pas encore (ou jamais) extraits : reconnus par leur nom de fichier ou leur texte.
    en_attente = [p for p in config.INBOX.glob("*") if p.is_file()] + [
        p for d in (config.QUEUE, config.QUARANTAINE) for p in d.glob("*/*")
        if p.is_file() and not p.name.endswith((".essais", ".erreur.txt"))]
    for p in en_attente:
        if p.name.startswith("."):
            continue
        trouve = any(len(n) >= 2 and n <= mots(p.stem) for n in qui["noms"])
        if not trouve:
            try:
                from commun.pdf import texte_pdf
                texte = texte_pdf(p)[0]
            except Exception:                       # scan abîmé, autre format…
                texte = ""
            if not texte.strip():
                a_verifier.append(p)
                continue
            trouve = _texte_contient(texte, critere)
        if trouve:
            fichiers |= {p} | {x for x in (p.with_name(p.name + ".essais"), p.with_name(p.name + ".erreur.txt"))
                               if x.exists()}

    personnes = sorted({(i, str(cv.get("nom_complet") or "?"), str(cv.get("email") or "?")) for i, cv in fiches if i in ids})
    return {"ids": ids, "personnes": personnes, "fichiers": sorted(fichiers), "a_verifier": sorted(a_verifier)}


def _nettoyer_classements(ids: set) -> None:
    """Retire les identifiants des _resume.json, y compris des offres clôturées."""
    for resume_f in config.MATCHING.glob("*/_resume.json"):
        resume = _lire(resume_f)
        avant = resume.get("classement") or []
        apres = [c for c in avant if c.get("cv") not in ids]
        if len(apres) != len(avant):
            resume.update(classement=apres, cv_evalues=len(apres), cv_retenus=sum(c["retenu"] for c in apres))
            ecrire_json(resume_f, resume)


def purger(cible: str, confirmer: bool = False) -> dict:
    trouve = chercher(cible)
    for i, nom, email in trouve["personnes"]:
        print(f"[purge] {i} : {nom} <{email}>")
    for p in trouve["fichiers"]:
        print(f"[purge]   {p.relative_to(config.STORAGE)}")
    for p in trouve["a_verifier"]:
        print(f"[purge] à vérifier à la main (aucun texte lisible) : {p.relative_to(config.STORAGE)}")
    if not trouve["ids"] and not trouve["fichiers"]:
        print("[purge] aucun fichier trouvé pour cette cible")
        return trouve
    if not confirmer:
        print(f"[purge] {len(trouve['fichiers'])} fichier(s) concerné(s). Rien n'a été effacé : "
              "vérifier la liste, puis relancer avec --confirmer")
        return trouve

    _nettoyer_classements(trouve["ids"])
    for p in trouve["fichiers"]:
        p.unlink(missing_ok=True)
    # Preuve de l'effacement, sans aucune donnée d'identité.
    maintenant = datetime.now()
    with open(config.JOURNAL / f"{maintenant:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": maintenant.isoformat(timespec="seconds"), "purge": sorted(trouve["ids"]),
                            "fichiers_effaces": len(trouve["fichiers"])}) + "\n")
    print(f"[purge] {len(trouve['fichiers'])} fichier(s) effacé(s)")
    return trouve
