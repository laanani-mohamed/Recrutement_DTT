"""Étape 6 : classe les CV pour chaque demande ouverte qui a ses exigences.

Entrées : Storage/job_spec/<id>.json et Storage/job_desc/<id>.json (statut ouvert)
          Storage/vecteurs/            : le stock produit par l'étape « vectorisation »
          Storage/reference/vecteurs/  : groupe de CV figé, point de comparaison (z-scores)
Sortie  : Storage/matching/<id>/ : au plus TOP_K CV (PDF + JSON enrichi) et _resume.json
          Le dossier est régénéré à chaque exécution. Les CV d'origine ne sont jamais modifiés.

Chaque type d'exigence a sa règle (voir docs/MATCHING.md §9) :
  outil       mot pour mot : cité dans une expérience = satisfait, dans les compétences seulement = partiel
  annees      mois réels (stages exclus) des expériences pertinentes ; au-delà de annees_max : « surqualifié », sans pénalité
  diplome     niveau Bac+N et domaine du même diplôme ; domaine par mots-clés, sinon par similarité (deux seuils)
  competence  similarité des passages, comme avant
  qualite     non notée
"""

import shutil
from datetime import date, datetime

import numpy as np

import config
from commun.contrat import Resultat
from commun.fichiers import ecrire_json, lire_json
from commun.passages import decouper
from commun.regles import contient_mot, domaines_de, niveau_diplome, periodes, texte_exp, union_mois
from etapes import vectorisation

CATEGORIES = ("must_have", "nice_to_have")
TYPES = ("outil", "annees", "diplome", "competence", "qualite")
VALEUR = {"satisfait": 1.0, "partiel": 0.5, "faible": 0.25, "absent": 0.0}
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


def poids(e: dict) -> int:
    """Indispensable du profil : 3. Souhaitable ou mission : 1."""
    return 1 if e["categorie"] == "nice_to_have" or e.get("origine") == "mission" else 3


def cv_de(c: dict) -> dict:
    """JSON d'un CV du stock, lu une seule fois."""
    if "cv" not in c:
        c["cv"] = lire_json(c["chemin"])
    return c["cv"]


def depot_de(c: dict) -> date:
    try:
        return date.fromisoformat(c["chemin"].parent.name)
    except ValueError:
        return date.today()


def z_domaine(phrases, lot, reference):
    """{id du CV: {passage de formation: z}} : chaque diplôme face au meilleur des domaines cités."""
    def formations(c):
        return [(i, texte) for i, (t, texte) in enumerate(c["passages"]) if t == "formation"]

    sortie = {c["id"]: {} for c in lot}
    for q in vectorisation.encoder(list(phrases)):
        ref = np.array([max(float(c["V"][i] @ q) for i, _ in formations(c)) for c in reference if formations(c)])
        for c in lot:
            for i, texte in formations(c):
                z = (float(c["V"][i] @ q) - ref.mean()) / (ref.std() + 1e-9) if len(ref) else 0.0
                sortie[c["id"]][texte] = max(float(z), sortie[c["id"]].get(texte, float("-inf")))
    return sortie


def experiences_pertinentes(poste, outils, lot, reference) -> dict:
    """{id du CV: {indice d'expérience}} : cite un outil de l'offre, ou ressemble au poste (z >= T_PERT).
    ponytail: les expériences sont encodées à chaque lancement ; à mettre dans le stock au-delà de quelques milliers de CV."""
    q = vectorisation.encoder([poste])[0]
    ref = [texte_exp(x) for c in reference for x in cv_de(c).get("experience") or []]
    cos_ref = vectorisation.encoder(ref) @ q if ref else np.zeros(1)
    mu, sd = float(cos_ref.mean()), float(cos_ref.std()) + 1e-9
    sortie = {}
    for c in lot:
        exps = cv_de(c).get("experience") or []
        cos = vectorisation.encoder([texte_exp(x) for x in exps]) @ q if exps else []
        sortie[c["id"]] = {k for k, x in enumerate(exps)
                           if any(contient_mot(texte_exp(x), t) for t in outils) or (float(cos[k]) - mu) / sd >= config.T_PERT}
    return sortie


def evaluer_outil(e, cv):
    """(statut, preuve) : cité dans une expérience = démontré, dans les compétences = listé, sinon absent."""
    competences = " ".join(map(str, cv.get("competences") or []))
    etats = []
    for terme in e["outils"]:
        if any(contient_mot(texte_exp(x), terme) for x in cv.get("experience") or []):
            etats.append((terme, "démontré"))
        elif contient_mot(competences, terme):
            etats.append((terme, "listé"))
        else:
            etats.append((terme, "absent"))
    if e["mode"] == "un_parmi":
        s = "satisfait" if any(x == "démontré" for _, x in etats) else "partiel" if any(x == "listé" for _, x in etats) else "absent"
    else:
        s = "satisfait" if all(x == "démontré" for _, x in etats) else "partiel" if any(x != "absent" for _, x in etats) else "absent"
    return s, f"{e['mode']} : " + ", ".join(f"{t} ({x})" for t, x in etats)


def evaluer_annees(e, cv, depot, pertinentes):
    """(statut, preuve, surqualifié) : mois réels des expériences pertinentes contre annees_min."""
    ps, _ = periodes(cv, depot)
    mois = union_mois([(d, f) for k, d, f, stage in ps if not stage and k in pertinentes])
    minimum = (e.get("annees_min") or 0) * 12
    s = ("satisfait" if mois >= minimum else "partiel" if mois >= 0.75 * minimum
         else "faible" if mois >= 0.25 * minimum else "absent")
    trop = bool(e.get("annees_max") and mois > e["annees_max"] * 12)
    return s, f"{mois // 12} ans {mois % 12} mois pertinents" + (" (surqualifié)" if trop else ""), trop


def evaluer_domaine(demandes, formation, cv, z):
    """(statut, preuve) du domaine d'UN diplôme : les mots de l'intitulé d'abord, le modèle s'ils ne disent rien."""
    voulus = [domaines_de(d) for d in demandes]
    obtenus = domaines_de(formation.get("diplome"))
    communs = obtenus & set().union(*voulus)
    if communs:
        return "satisfait", f"domaine reconnu : {', '.join(sorted(communs))}"
    if obtenus and all(voulus):                    # les deux côtés sont reconnus et ne se recoupent pas
        return "absent", f"autre domaine : {', '.join(sorted(obtenus))}"
    passage = decouper({"nom_complet": cv.get("nom_complet"), "telephone": cv.get("telephone"), "formation": [formation]})
    score = z.get(passage[0][1]) if passage else None
    s = "satisfait" if score is not None and score >= config.T_DOM_HAUT else "partiel" if score is not None and score >= config.T_DOM_BAS else "absent"
    return s, f"domaine z={'-' if score is None else f'{score:.2f}'}"


def evaluer_diplome(e, cv, z):
    """(statut, preuve) : le niveau Bac+N et le domaine doivent venir du MÊME diplôme ; on garde le meilleur."""
    diplomes = [(niveau_diplome(f.get("diplome"), f.get("status_realisation")), f) for f in cv.get("formation") or []]
    diplomes = [(n, f) for n, f in diplomes if n is not None]
    suffisants = [(n, f) for n, f in diplomes if e.get("niveau_min") is None or n >= e["niveau_min"]]
    if not suffisants:
        niveau = max((n for n, _ in diplomes), default=None)
        return "absent", f"niveau {'inconnu' if niveau is None else f'Bac+{niveau}'}"
    if not e.get("domaine"):
        return "satisfait", f"niveau Bac+{max(n for n, _ in suffisants)}"
    essais = []
    for n, f in suffisants:
        s, preuve = evaluer_domaine(e["domaine"], f, cv, z)
        essais.append((s, f"niveau Bac+{n}, {preuve}"))
    return max(essais, key=lambda x: VALEUR[x[0]])


def evaluer(exigences, lot, reference, poste="") -> list[dict]:
    """Score de chaque CV, trié du meilleur au moins bon. Les exigences « qualite » ne sont pas notées."""
    notees = [(j, e) for j, e in enumerate(exigences) if e.get("type") != "qualite"]
    comp = [j for j, e in notees if e.get("type") not in ("outil", "annees", "diplome")]
    if comp:
        Q = vectorisation.encoder([exigences[j]["texte"] for j in comp])
        Dref, _, Lref, _ = signaux(Q, reference)
        D, iD, L, iL = signaux(Q, lot)
        zD, zL = zscore(D, Dref), zscore(L, Lref)
    domaines = {j: z_domaine(e["domaine"], lot, reference) for j, e in notees if e.get("type") == "diplome" and e.get("domaine")}
    outils_offre = sorted({t for _, e in notees if e.get("type") == "outil" for t in e["outils"]})
    pertinentes = (experiences_pertinentes(poste, outils_offre, lot, reference)
                   if any(e.get("type") == "annees" for _, e in notees) else {})
    somme_poids = float(sum(poids(e) for _, e in notees))

    resultats = []
    for n, c in enumerate(lot):
        cv, verdicts, trop = cv_de(c), [], False
        for j, e in notees:
            type_, source = e.get("type", "competence"), None
            if type_ == "outil":
                s, preuve = evaluer_outil(e, cv)
            elif type_ == "annees":
                s, preuve, surqualifie = evaluer_annees(e, cv, depot_de(c), pertinentes.get(c["id"], set()))
                trop = trop or surqualifie
            elif type_ == "diplome":
                s, preuve = evaluer_diplome(e, cv, domaines[j][c["id"]] if j in domaines else {})
            else:
                k = comp.index(j)
                s, signal = statut(zD[n, k], zL[n, k], not np.isnan(D[n, k]), not np.isnan(L[n, k]))
                source, preuve = c["passages"][(iD if signal == "D" else iL)[n, k]] if signal else ("aucun", "")
            verdicts.append({"id": e.get("id", f"E{j + 1}"), "exigence": e["texte"], "categorie": e["categorie"],
                             "type": type_, "statut": s, "preuve": preuve, "source": source or type_, "_poids": poids(e)})
        departage = float(np.mean([zD[n, k] for k in range(len(comp))])) if comp else 0.0
        resultats.append({
            "cv": c,
            "score": round(sum(v["_poids"] * VALEUR[v["statut"]] for v in verdicts) * 100 / somme_poids, 1),
            "must_satisfaits": sum(v["statut"] == "satisfait" and v["categorie"] == "must_have" for v in verdicts),
            "departage": departage,
            "surqualifie": trop,
            "verdicts": [{k: x for k, x in v.items() if k != "_poids"} for v in verdicts],
        })
    # Ex aequo : plus d'indispensables satisfaits, puis meilleure position moyenne, puis identifiant.
    resultats.sort(key=lambda r: (-r["score"], -r["must_satisfaits"], -r["departage"], r["cv"]["id"]))
    return resultats


# ---------------------------------------------------------------- entrées / sorties

def lire_exigences(spec: dict) -> list[dict]:
    """Contrôle le fichier job_spec avant de l'utiliser."""
    exigences = spec.get("exigences")
    if not isinstance(exigences, list) or not exigences:
        raise ValueError("liste d'exigences vide")
    for i, e in enumerate(exigences, 1):
        if not isinstance(e, dict) or e.get("categorie") not in CATEGORIES:
            raise ValueError(f"exigence {i} : categorie attendue must_have ou nice_to_have")
        if not isinstance(e.get("texte"), str) or not e["texte"].strip():
            raise ValueError(f"exigence {i} : texte vide")
        if e.setdefault("type", "competence") not in TYPES:
            raise ValueError(f"exigence {i} : type attendu parmi {', '.join(TYPES)}")
        for champ in ("outils", "domaine"):
            v = e.setdefault(champ, [])
            if not isinstance(v, list) or not all(isinstance(m, str) and m.strip() for m in v):
                raise ValueError(f'exigence {i} : {champ} doit être une liste, par exemple ["Excel"]')
        if e["type"] == "outil" and not e["outils"]:
            raise ValueError(f"exigence {i} : type outil sans outils")
        e.setdefault("mode", "tous")
        e.setdefault("origine", "profil")
    if all(e["type"] == "qualite" for e in exigences):
        raise ValueError("aucune exigence notée (uniquement des qualités personnelles)")
    return exigences


def demandes_a_traiter() -> tuple[list[tuple], list[str]]:
    """Renvoie ([(nom, spec, exigences)] des demandes prêtes, erreurs)."""
    demandes, erreurs = [], []
    for fichier in sorted(config.JOB_SPEC.glob("*.json")):
        try:
            if lire_json(config.JOB_DESC / fichier.name)["statut"] != "ouvert":
                continue
            spec = lire_json(fichier)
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
                                              "matching": {"rang": rang, "score": r["score"], "surqualifie": r["surqualifie"],
                                                         "verdicts": r["verdicts"]}})

    n_must = sum(e["categorie"] == "must_have" and e.get("type") != "qualite" for e in spec["exigences"])
    ecrire_json(tmp / "_resume.json", {
        "id_demande": spec.get("id", nom),
        "poste": spec.get("poste"),
        "date": datetime.now().isoformat(timespec="seconds"),
        "modele": config.MODELE_EMBEDDING,
        "parametres": {"t1": config.T1, "t2": config.T2, "t_dom_haut": config.T_DOM_HAUT, "t_dom_bas": config.T_DOM_BAS,
                       "t_pert": config.T_PERT, "top_k": config.TOP_K, "score_min": config.SCORE_MIN},
        "cv_reference": n_reference,
        "cv_evalues": len(resultats),
        "cv_retenus": len(retenus),
        "classement": [{"rang": i, "cv": r["cv"]["id"], "score": r["score"],
                        "must_satisfaits": f"{r['must_satisfaits']}/{n_must}", "surqualifie": r["surqualifie"], "retenu": i <= len(retenus)}
                       for i, r in enumerate(resultats, 1)],
    })

    shutil.rmtree(dossier, ignore_errors=True)
    tmp.rename(dossier)
    return [r["cv"]["id"] for r in retenus]


def executer(contexte, entrees) -> Resultat:
    demandes, erreurs = demandes_a_traiter()
    if not demandes:
        print("[matching] aucune demande ouverte avec des exigences")
        return Resultat.de(erreurs=erreurs)
    lot = charger_stock(config.VECTEURS)
    if not lot:
        print("[matching] aucun CV dans le stock de vecteurs")
        return Resultat.de(erreurs=erreurs, message="stock vide")
    reference = charger_stock(config.REFERENCE / "vecteurs")
    if len(reference) < REFERENCE_MIN:
        message = (f"groupe de référence insuffisant : {len(reference)} CV dans {config.REFERENCE} "
                   f"(minimum {REFERENCE_MIN}). Y copier des CV au format JSON, par exemple ceux de notebook/Benshmark/cv_json/.")
        print(f"[matching] {message}")
        return Resultat.de(erreurs=erreurs, message=message)

    # Résultat de l'étape précédente : les CV vectorisés pendant ce lancement.
    nouveaux = set(entrees["vectorisation"].produits) if "vectorisation" in entrees else set()
    produits = []
    for nom, spec, exigences in demandes:
        try:
            retenus = ecrire(nom, spec, evaluer(exigences, lot, reference, spec.get("poste") or ""), len(reference))
        except (ValueError, OSError) as e:  # une demande en échec ne bloque pas les suivantes
            print(f"[matching] {nom} : échec ({type(e).__name__}: {e})")
            erreurs.append(f"{nom} : {type(e).__name__}: {e}")
            continue
        produits.append({"demande": nom, "retenus": len(retenus),
                         "nouveaux_retenus": [i for i in retenus if i in nouveaux]})
        print(f"[matching] {nom} : {len(lot)} CV évalués, {len(retenus)} retenus -> matching/{nom}/"
              + ("" if retenus else " (aucun CV au-dessus du score minimum)"))

    return Resultat.de(produits, erreurs)
