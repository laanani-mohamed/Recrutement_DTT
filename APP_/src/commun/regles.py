"""Règles de calcul sur le JSON d'un CV : mois d'expérience, stages, niveau de diplôme, outils cités.

Pures (pas de modèle, pas de fichier) : elles servent à l'extraction (synthèse écrite dans le JSON) et au matching.
"""

import re
from datetime import date

import config
from commun.passages import normaliser as norm

PRESENT = {"present", "en cours", "actuel", "aujourd'hui", "now", "current"}
# Échelle marocaine : Bac+2 DUT/BTS, Bac+3 licence, Bac+5 master/ingénieur, Bac+8 doctorat.
NIVEAUX = [(8, r"doctorat|phd|doctorate"),
           (5, r"master|mastere|ingenieur|\bmba\b|\bdess\b|\bdesa\b|dencg"),
           (3, r"licence|bachelor"),
           (2, r"\bdut\b|\bbts\b|\bdeug\b|\bdeust\b|\bdts\b|technicien specialise"),
           (0, r"baccalaureat|\bbac\b")]


def indice_mois(valeur, fin_ouverte, est_debut):
    """'2021-03', '03/2021' ou '2021' -> numéro de mois ; 'présent' -> mois de dépôt ; None si illisible."""
    s = norm(valeur).strip() if isinstance(valeur, str) else ""
    if not s or s in ("null", "none"):
        return None
    if s in PRESENT:
        return fin_ouverte
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m:
        return int(m[1]) * 12 + int(m[2]) - 1
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", s)
    if m:
        return int(m[2]) * 12 + int(m[1]) - 1
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        return int(m[1]) * 12 + (0 if est_debut else 11)      # année seule : janvier au début, décembre à la fin
    return None


def union_mois(intervalles) -> int:
    """Nombre de mois couverts par des périodes [début, fin] bornes comprises, sans double comptage."""
    total, courant = 0, None
    for d, f in sorted(intervalles):
        if courant and d <= courant[1] + 1:
            courant[1] = max(courant[1], f)
        else:
            if courant:
                total += courant[1] - courant[0] + 1
            courant = [d, f]
    return total + (courant[1] - courant[0] + 1 if courant else 0)


def periodes(cv: dict, depot: date):
    """([(indice de l'expérience, début, fin, stage ?)], nombre d'expériences aux dates illisibles)."""
    fin_ouverte = depot.year * 12 + depot.month - 1
    sortie, inconnues = [], 0
    for i, e in enumerate(cv.get("experience") or []):
        d = indice_mois(e.get("date_debut_YYYY-MM"), fin_ouverte, True)
        f = indice_mois(e.get("date_fin_YYYY-MM_ou_present"), fin_ouverte, False)
        if d is None or f is None or f < d:
            inconnues += 1
        else:
            sortie.append((i, d, f, f - d + 1 <= config.SEUIL_STAGE_MOIS))
    return sortie, inconnues


def synthese_experience(cv: dict, depot: date) -> dict:
    ps, inconnues = periodes(cv, depot)
    return {"nb_experiences": len(cv.get("experience") or []),
            "nb_reelles": sum(not s for *_, s in ps), "nb_stages": sum(s for *_, s in ps),
            "dates_manquantes": inconnues,
            "mois_reels": union_mois([(d, f) for _, d, f, s in ps if not s]),
            "mois_stages": union_mois([(d, f) for _, d, f, s in ps if s])}


def niveau_diplome(diplome, statut=None):
    """Niveau Bac+N d'un diplôme. « en cours » compte ; « abandonné » est ignoré ; None si inconnu."""
    if norm(statut or "").startswith("abandon"):
        return None
    t = norm(diplome or "")
    m = re.search(r"bac\s*\+\s*(\d)", t)
    if m:
        return int(m[1])
    return next((n for n, motif in NIVEAUX if re.search(motif, t)), None)


# Mots qui signalent le domaine d'un diplôme. Un domaine non listé ici est jugé par le modèle d'embeddings.
DOMAINES = {
    "informatique": r"informatique|computer|software|logiciel|data science",
    "comptabilité": r"comptab|accounting|\baudit",
    "finance": r"financ|banque|banking",
    "gestion": r"gestion|management",
    "économie": r"economi",
    "commerce et marketing": r"marketing|commerc|\bvente|communication",
    "droit": r"\bdroit\b|juridique|\blaw\b",
    "ressources humaines": r"ressources humaines|human resources",
    "génie civil": r"genie civil|civil engineering",
    "logistique": r"logistique|supply chain",
}


def domaines_de(texte) -> set:
    """Domaines reconnus dans un intitulé. « Informatique de gestion » est de l'informatique, pas de la gestion."""
    t = norm(texte or "").replace("informatique de gestion", "informatique")
    return {nom for nom, motif in DOMAINES.items() if re.search(motif, t)}


def contient_mot(texte, terme) -> bool:
    """Le terme figure mot pour mot (casse et accents ignorés) : « Spark » n'est pas trouvé dans « PySpark »."""
    m = norm(terme).strip()
    return bool(m) and re.search(rf"(?<![a-z0-9+#.]){re.escape(m)}(?![a-z0-9+#])", norm(texte)) is not None


def texte_exp(e: dict) -> str:
    return " ".join(str(e.get(k) or "") for k in ("poste", "entreprise", "synthèse"))
