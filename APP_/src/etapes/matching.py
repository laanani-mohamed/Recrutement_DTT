"""Étape 6 : classe les CV pour chaque demande ouverte dont les exigences sont validées.

Entrées : Storage/job_spec/<id>.json ("valide": true) et Storage/job_desc/<id>.json (statut ouvert)
          Storage/vecteurs/            : le stock produit par l'étape « vectorisation »
          Storage/reference/vecteurs/  : groupe de CV figé, point de comparaison (z-scores)
Sortie  : Storage/matching/<id>/ : au plus TOP_K CV (PDF + JSON enrichi) et _resume.json
          Le dossier est régénéré à chaque exécution. Les CV d'origine ne sont jamais modifiés.

Le JSON et le PDF d'un CV ne sont relus que s'il est retenu.
"""

import re
import shutil
from datetime import datetime

import numpy as np

import config
from commun.contrat import Resultat
from commun.fichiers import ecrire_json, lire_json
from commun.passages import normaliser
from etapes import vectorisation

POIDS = {"must_have": 3, "nice_to_have": 1}
VALEUR = {"satisfait": 1.0, "partiel": 0.5, "absent": 0.0}
DEMONTRE = ("experience", "formation")
LISTE = ("competence", "langue")
REFERENCE_MIN = 30   # en dessous, la moyenne et l'écart-type du groupe de référence ne veulent rien dire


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
    Q = vectorisation.encoder([e["texte"] for e in exigences])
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


def demandes_a_traiter() -> tuple[list[tuple], list[str]]:
    """Renvoie ([(nom, spec, exigences)] des demandes prêtes, erreurs)."""
    demandes, erreurs = [], []
    for fichier in sorted(config.JOB_SPEC.glob("*.json")):
        try:
            if lire_json(config.JOB_DESC / fichier.name)["statut"] != "ouvert":
                continue
            spec = lire_json(fichier)
            if spec.get("valide") is not True:
                print(f'[matching] {fichier.stem} : exigences pas encore validées ("valide": true)')
                continue
            demandes.append((fichier.stem, spec, lire_exigences(spec)))
        except (OSError, ValueError, KeyError, AttributeError) as e:
            print(f"[matching] {fichier.stem} ignorée : {type(e).__name__}: {e}")
            erreurs.append(f"{fichier.stem} : {type(e).__name__}: {e}")
    return demandes, erreurs


def charger_stock(stock) -> list[dict]:
    """Vecteurs stockés -> [{id, V, passages, chemin}]. Écarte ceux d'un autre modèle ou d'un CV supprimé."""
    lot = []
    for fichier in sorted(stock.glob("*.npz")):
        lu = vectorisation.lire_vecteurs(fichier)
        if lu is None or lu[1]["modele"] != config.MODELE_EMBEDDING:
            print(f"[matching] {fichier.name} écarté : illisible ou produit par un autre modèle")
            continue
        V, meta = lu
        chemin = config.STORAGE / meta["source"]
        if chemin.exists():
            lot.append({"id": fichier.stem, "V": V, "passages": meta["passages"], "chemin": chemin})
    return lot


def ecrire(nom: str, spec: dict, resultats: list[dict], n_reference: int) -> list[str]:
    """Écrit matching/<nom>/ et renvoie les identifiants des CV retenus."""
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
        ecrire_json(tmp / f"{c['id']}.json", {"id_demande": spec.get("id", nom), **lire_json(c["chemin"]),
                                              "matching": {"rang": rang, "score": r["score"], "verdicts": r["verdicts"]}})

    n_must = sum(e["categorie"] == "must_have" for e in spec["exigences"])
    ecrire_json(tmp / "_resume.json", {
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
    return [r["cv"]["id"] for r in retenus]


def executer(contexte, entrees) -> Resultat:
    demandes, erreurs = demandes_a_traiter()
    if not demandes:
        print("[matching] aucune demande ouverte et validée")
        return Resultat.de(erreurs=erreurs)
    lot = charger_stock(config.VECTEURS)
    if not lot:
        print("[matching] aucun CV dans le stock de vecteurs")
        return Resultat.de(erreurs=erreurs, message="stock vide")
    reference = charger_stock(config.REFERENCE / "vecteurs")
    if len(reference) < REFERENCE_MIN:
        message = (f"groupe de référence insuffisant : {len(reference)} CV dans {config.REFERENCE} "
                   f"(minimum {REFERENCE_MIN}). Y copier des CV au format JSON, par exemple ceux de Benshmark/cv_json/.")
        print(f"[matching] {message}")
        return Resultat.de(erreurs=erreurs, message=message)

    # Résultat de l'étape précédente : les CV vectorisés pendant ce lancement.
    nouveaux = set(entrees["vectorisation"].produits) if "vectorisation" in entrees else set()
    produits = []
    for nom, spec, exigences in demandes:
        try:
            retenus = ecrire(nom, spec, evaluer(exigences, lot, reference), len(reference))
        except (ValueError, OSError) as e:  # une demande en échec ne bloque pas les suivantes
            print(f"[matching] {nom} : échec ({type(e).__name__}: {e})")
            erreurs.append(f"{nom} : {type(e).__name__}: {e}")
            continue
        produits.append({"demande": nom, "retenus": len(retenus),
                         "nouveaux_retenus": [i for i in retenus if i in nouveaux]})
        print(f"[matching] {nom} : {len(lot)} CV évalués, {len(retenus)} retenus -> matching/{nom}/"
              + ("" if retenus else " (aucun CV au-dessus du score minimum)"))

    return Resultat.de(produits, erreurs)
