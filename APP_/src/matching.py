"""Partie 3.2 : classe les CV pour chaque demande ouverte dont les exigences sont validées.

Entrées : Storage/job_spec/<id>.json ("valide": true) et Storage/job_desc/<id>.json (statut ouvert)
          Storage/candidats/<date>/C….json
          Storage/reference/*.json : groupe de CV figé qui sert de point de comparaison (z-scores)
Sortie  : Storage/matching/<id>/ : au plus TOP_K CV (PDF + JSON enrichi) et _resume.json
          Le dossier est régénéré à chaque exécution. Les CV d'origine ne sont jamais modifiés.

Les vecteurs de chaque CV sont calculés une seule fois (cache .npz) ; les scores, rapides, à chaque fois.

Usage : python matching.py
"""

import hashlib
import json
import re
import shutil
from datetime import datetime
from functools import lru_cache

import numpy as np

import config
from passages import decouper, normaliser

POIDS = {"must_have": 3, "nice_to_have": 1}
VALEUR = {"satisfait": 1.0, "partiel": 0.5, "absent": 0.0}
DEMONTRE = ("experience", "formation")
LISTE = ("competence", "langue")
MAX_SEQ = 512
REFERENCE_MIN = 30   # en dessous, la moyenne et l'écart-type du groupe de référence ne veulent rien dire


# ---------------------------------------------------------------- vecteurs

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


def charger(fichiers, cache) -> list[dict]:
    """CV JSON -> [{id, chemin, cv, passages, V}], en réutilisant les vecteurs déjà calculés."""
    lot = []
    cache.mkdir(parents=True, exist_ok=True)
    for chemin in fichiers:
        try:
            cv = json.loads(chemin.read_text(encoding="utf-8"))
            passages = decouper(cv)
        except (OSError, ValueError, AttributeError, TypeError) as e:  # un CV illisible ne bloque pas les autres
            print(f"[matching] {chemin.name} ignoré : {type(e).__name__}: {e}")
            continue
        if not passages:
            print(f"[matching] {chemin.name} ignoré : aucun texte exploitable")
            continue

        # Recalcul seulement si le texte des passages ou le modèle a changé.
        empreinte = hashlib.sha256(json.dumps([config.MODELE_EMBEDDING, MAX_SEQ, passages]).encode()).hexdigest()
        fichier = cache / f"{chemin.stem}.npz"
        V = None
        if fichier.exists():
            with np.load(fichier) as d:
                if str(d["empreinte"]) == empreinte:
                    V = d["V"]
        if V is None:
            V = encoder([texte for _, texte in passages])
            tmp = cache / f"{chemin.stem}.tmp.npz"
            np.savez(tmp, V=V, empreinte=empreinte)
            tmp.replace(fichier)
        lot.append({"id": chemin.stem, "chemin": chemin, "cv": cv, "passages": passages, "V": V})
    return lot


# ---------------------------------------------------------------- calcul

def signaux(Q, lot):
    """Par CV et par exigence : meilleur cosinus démontré (D) et listé (L), et l'indice du passage retenu.
    NaN si le CV n'a aucun passage de ce type."""
    D = np.full((len(lot), len(Q)), np.nan)
    L = D.copy()
    iD = np.zeros(D.shape, dtype=int)
    iL = iD.copy()
    for n, c in enumerate(lot):
        S = Q @ c["V"].T
        for M, I, types in ((D, iD, DEMONTRE), (L, iL, LISTE)):
            idx = [i for i, (t, _) in enumerate(c["passages"]) if t in types]
            if idx:
                M[n] = S[:, idx].max(1)
                I[n] = np.array(idx)[S[:, idx].argmax(1)]
    return D, iD, L, iL


def zscore(M, ref):
    """Position par rapport au groupe de référence. Un signal absent vaut le minimum de la référence."""
    bas = np.nanmin(ref, axis=0)
    ref = np.where(np.isnan(ref), bas, ref)
    return (np.where(np.isnan(M), bas, M) - ref.mean(0)) / (ref.std(0) + 1e-9)


def statut(zd, zl, a_demontre: bool, a_liste: bool):
    """Renvoie (statut, signal qui sert de preuve : "D", "L" ou None)."""
    if a_demontre and zd >= config.T1:
        return "satisfait", "D"
    d = a_demontre and zd >= config.T2
    l = a_liste and zl >= config.T2
    if d or l:
        return "partiel", "D" if d and (not l or zd >= zl) else "L"
    return "absent", None


def contient(texte_cv: str, mot: str) -> bool:
    """Mot-clé présent dans le CV : « spark » est trouvé dans « PySpark ».
    ponytail: sous-chaîne simple (« java » est aussi trouvé dans « javascript ») ; mot entier pour « R », « C »."""
    mot = normaliser(mot).strip()
    if len(mot) <= 2:
        return re.search(rf"(?<![a-z0-9]){re.escape(mot)}(?![a-z0-9+#])", texte_cv) is not None
    return mot in texte_cv


def evaluer(exigences, lot, reference) -> list[dict]:
    """Score de chaque CV, trié du meilleur au moins bon."""
    Q = encoder([e["texte"] for e in exigences])
    Dref, _, Lref, _ = signaux(Q, reference)
    D, iD, L, iL = signaux(Q, lot)
    zD, zL = zscore(D, Dref), zscore(L, Lref)
    poids = np.array([POIDS[e["categorie"]] for e in exigences], dtype=float)

    resultats = []
    for n, c in enumerate(lot):
        texte_cv = normaliser(" ".join(texte for _, texte in c["passages"]))
        verdicts = []
        for j, e in enumerate(exigences):
            s, signal = statut(zD[n, j], zL[n, j], not np.isnan(D[n, j]), not np.isnan(L[n, j]))
            mots = e.get("mots_cles") or []
            if signal and mots and not any(contient(texte_cv, m) for m in mots):
                s, signal = "absent", None
            source, preuve = c["passages"][(iD if signal == "D" else iL)[n, j]] if signal else ("aucun", "")
            verdicts.append({"id": e.get("id", f"E{j + 1}"), "exigence": e["texte"], "categorie": e["categorie"],
                             "statut": s, "preuve": preuve, "source": source})
        resultats.append({
            "cv": c,
            "score": round(float(sum(p * VALEUR[v["statut"]] for p, v in zip(poids, verdicts)) * 100 / poids.sum()), 1),
            "must_satisfaits": sum(v["statut"] == "satisfait" and v["categorie"] == "must_have" for v in verdicts),
            "departage": float((zD[n] * poids).sum() / poids.sum()),
            "verdicts": verdicts,
        })
    # Ex aequo : plus d'indispensables satisfaits, puis meilleure position moyenne, puis identifiant.
    resultats.sort(key=lambda r: (-r["score"], -r["must_satisfaits"], -r["departage"], r["cv"]["id"]))
    return resultats


# ---------------------------------------------------------------- entrées / sorties

def lire_exigences(spec: dict) -> list[dict]:
    """Contrôle le fichier job_spec, modifié à la main par le recruteur."""
    exigences = spec.get("exigences")
    if not isinstance(exigences, list) or not exigences:
        raise ValueError("liste d'exigences vide")
    for i, e in enumerate(exigences, 1):
        if not isinstance(e, dict) or e.get("categorie") not in POIDS:
            raise ValueError(f"exigence {i} : categorie attendue must_have ou nice_to_have")
        if not isinstance(e.get("texte"), str) or not e["texte"].strip():
            raise ValueError(f"exigence {i} : texte vide")
        mots = e.get("mots_cles") or []
        if not isinstance(mots, list) or not all(isinstance(m, str) and m.strip() for m in mots):
            raise ValueError(f'exigence {i} : mots_cles doit être une liste, par exemple ["Excel"]')
    return exigences


def demandes_a_traiter() -> list[tuple]:
    demandes = []
    for fichier in sorted(config.JOB_SPEC.glob("*.json")):
        try:
            etat = json.loads((config.JOB_DESC / fichier.name).read_text(encoding="utf-8"))
            if etat["statut"] != "ouvert":
                continue
            spec = json.loads(fichier.read_text(encoding="utf-8-sig"))
            if spec.get("valide") is not True:
                print(f'[matching] {fichier.stem} : exigences pas encore validées ("valide": true)')
                continue
            demandes.append((fichier.stem, spec, lire_exigences(spec)))
        except (OSError, ValueError, KeyError, AttributeError) as e:
            print(f"[matching] {fichier.stem} ignorée : {type(e).__name__}: {e}")
    return demandes


def _json(chemin, data) -> None:
    chemin.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def ecrire(nom: str, spec: dict, resultats: list[dict], n_reference: int) -> int:
    """Écrit matching/<nom>/ et renvoie le nombre de CV retenus."""
    dossier = config.MATCHING / nom
    if dossier.exists() and not (dossier / "_resume.json").exists():
        raise ValueError(f"{dossier} existe sans _resume.json : non écrasé")
    tmp = config.MATCHING / f"{nom}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)

    retenus = [r for r in resultats if r["score"] > config.SCORE_MIN][:config.TOP_K]
    for rang, r in enumerate(retenus, 1):
        c = r["cv"]
        pdf = c["chemin"].with_suffix(".pdf")
        if pdf.exists():
            shutil.copy2(pdf, tmp / pdf.name)
        _json(tmp / f"{c['id']}.json", {"id_demande": spec.get("id", nom), **c["cv"],
                                        "matching": {"rang": rang, "score": r["score"], "verdicts": r["verdicts"]}})

    n_must = sum(e["categorie"] == "must_have" for e in spec["exigences"])
    _json(tmp / "_resume.json", {
        "id_demande": spec.get("id", nom),
        "poste": spec.get("poste"),
        "date": datetime.now().isoformat(timespec="seconds"),
        "modele": config.MODELE_EMBEDDING,
        "parametres": {"t1": config.T1, "t2": config.T2, "top_k": config.TOP_K, "score_min": config.SCORE_MIN},
        "cv_reference": n_reference,
        "cv_evalues": len(resultats),
        "cv_retenus": len(retenus),
        "classement": [{"rang": i, "cv": r["cv"]["id"], "score": r["score"],
                        "must_satisfaits": f"{r['must_satisfaits']}/{n_must}", "retenu": i <= len(retenus)}
                       for i, r in enumerate(resultats, 1)],
    })

    shutil.rmtree(dossier, ignore_errors=True)
    tmp.rename(dossier)
    return len(retenus)


def matcher() -> None:
    config.creer_dossiers()
    demandes = demandes_a_traiter()
    if not demandes:
        print("[matching] aucune demande ouverte et validée")
        return
    cvs = sorted(config.CANDIDATS.glob("*/C*.json"))
    if not cvs:
        print("[matching] aucun CV dans candidats/")
        return
    references = sorted(config.REFERENCE.glob("*.json"))
    if len(references) < REFERENCE_MIN:
        print(f"[matching] groupe de référence insuffisant : {len(references)} CV dans {config.REFERENCE} "
              f"(minimum {REFERENCE_MIN}). Y copier des CV au format JSON, par exemple ceux de Benshmark/cv_json/.")
        return

    # Les identifiants de la référence peuvent être les mêmes que ceux des candidats : caches séparés.
    reference = charger(references, config.REFERENCE / "vecteurs")
    lot = charger(cvs, config.VECTEURS)
    if not lot or len(reference) < REFERENCE_MIN:
        print("[matching] pas assez de CV exploitables")
        return

    for nom, spec, exigences in demandes:
        resultats = evaluer(exigences, lot, reference)
        n = ecrire(nom, spec, resultats, len(reference))
        print(f"[matching] {nom} : {len(lot)} CV évalués, {n} retenus -> matching/{nom}/"
              + ("" if n else " (aucun CV au-dessus du score minimum)"))


if __name__ == "__main__":
    matcher()
