"""Étape 2 : lit la queue dans l'ordre (date puis heure d'arrivée) et génère un JSON par CV.

Succès : Storage/candidats/<date>/C00000000001.pdf + .json   (<date> = date de dépôt dans la queue)
Échec  : Storage/quarantaine/<date>/<nom>.pdf + <nom>.pdf.erreur.txt

Doublon (même nom ET même e-mail ou téléphone qu'un candidat) : le CV le plus récent est gardé,
l'ancien est déplacé dans Storage/doublons/ (rien n'est effacé).

Arrêt brutal (le modèle plante, mémoire pleine) : aucune erreur Python ne remonte. Chaque essai est donc noté
dans <nom>.pdf.essais AVANT le traitement ; après MAX_ESSAIS essais sans aboutir, le CV part en quarantaine.
"""

import shutil
from datetime import date

import config
from commun.contrat import Resultat
from commun.fichiers import ecrire_json, lire_json
from commun.identite import meme_personne
from commun.regles import synthese_experience
from commun.schemas import SCHEMA_CV


def prochain_id() -> str:
    """Attribue l'identifiant suivant : C + 11 chiffres (C00000000001, C00000000002, ...).

    Un numéro déjà présent sur le disque n'est jamais réutilisé, même si le compteur est vide ou perdu."""
    try:
        dernier = int(config.COMPTEUR_ID.read_text().strip())
    except (FileNotFoundError, ValueError):
        dernier = 0
    # ponytail: parcourt les fichiers à chaque nouveau CV ; à revoir au-delà de dizaines de milliers de CV.
    presents = [int(p.stem[1:]) for dossier in (config.CANDIDATS, config.DOUBLONS, config.MATCHING)
                for p in dossier.glob("*/C*.*") if p.stem[1:].isdigit()]
    plus_grand = max(presents, default=0)
    if plus_grand > dernier:
        print(f"[queue] compteur en retard sur les fichiers : reprise après C{plus_grand:011d}")
    numero = max(dernier, plus_grand) + 1
    tmp = config.COMPTEUR_ID.with_suffix(".tmp")
    tmp.write_text(str(numero))
    tmp.replace(config.COMPTEUR_ID)
    return f"C{numero:011d}"


def _marque(pdf):
    return pdf.with_name(pdf.name + ".essais")


def essais(pdf) -> int:
    try:
        return int(_marque(pdf).read_text())
    except (FileNotFoundError, ValueError):
        return 0


def _en_quarantaine(pdf, raison: str) -> None:
    dossier = config.QUARANTAINE / pdf.parent.name
    dossier.mkdir(parents=True, exist_ok=True)
    shutil.move(str(pdf), str(dossier / pdf.name))
    (dossier / f"{pdf.name}.erreur.txt").write_text(raison, encoding="utf-8")
    _marque(pdf).unlink(missing_ok=True)
    print(f"[queue] {pdf.name} -> quarantaine/{dossier.name} ({raison})")


def _jour(pdf) -> date:
    """Date de dépôt (nom du dossier de la queue) : sert de « présent » aux expériences en cours."""
    try:
        return date.fromisoformat(pdf.parent.name)
    except ValueError:
        return date.today()


def _lire_fiche(chemin) -> dict:
    try:
        fiche = lire_json(chemin)
        return fiche if isinstance(fiche, dict) else {}
    except (OSError, ValueError):
        return {}


def _mettre_de_cote(ancien, id_nouveau: str) -> None:
    """Déplace le PDF et le JSON d'un CV remplacé vers doublons/<date>/, avec le motif."""
    dossier = config.DOUBLONS / ancien.parent.name
    dossier.mkdir(parents=True, exist_ok=True)
    for fichier in ancien.parent.glob(f"{ancien.stem}.*"):
        shutil.move(str(fichier), str(dossier / fichier.name))
    (dossier / f"{ancien.stem}.remplace.txt").write_text(
        f"Remplacé par {id_nouveau} : même nom et même e-mail ou téléphone.", encoding="utf-8")
    print(f"[queue] {id_nouveau} remplace {ancien.stem} (même personne) -> doublons/{dossier.name}/")


def executer(contexte, entrees) -> Resultat:
    produits, erreurs, pdfs = [], [], []
    for pdf in sorted(config.QUEUE.glob("*/*.pdf")):   # ordre alphabétique = ordre d'arrivée
        if essais(pdf) >= config.MAX_ESSAIS:
            raison = f"{config.MAX_ESSAIS} essais sans aboutir : arrêt brutal pendant le traitement (modèle ou mémoire)."
            _en_quarantaine(pdf, raison)
            erreurs.append(f"{pdf.name} : {raison}")
        else:
            pdfs.append(pdf)
    if not pdfs:
        print("[queue] vide")
        return Resultat.de(erreurs=erreurs)

    modele = contexte.nuextract()      # chargé avant de compter les essais : sa panne n'incrimine aucun CV
    from commun.pdf import texte_pdf
    connus = {p: _lire_fiche(p) for p in config.CANDIDATS.glob("*/C*.json")}   # lus une fois par lancement
    remplaces = 0
    # Un CV déjà essayé passe après les autres : il ne retarde pas la file.
    for pdf in sorted(pdfs, key=essais):
        _marque(pdf).write_text(str(essais(pdf) + 1))
        try:
            texte, pages, n_pages, caches = texte_pdf(pdf, config.PAGES)
            if caches:
                print(f"[queue] {pdf.name} : {caches} lettres invisibles ignorées")
            if not texte.strip():
                raise ValueError("Aucun texte extractible (PDF scanné ? un OCR est nécessaire).")
            data, stats = modele.extraire(texte, SCHEMA_CV)
            data["synthese_experience"] = synthese_experience(data, _jour(pdf))
            data["alertes"] = {"texte_cache": caches} if caches > config.SEUIL_LETTRES_CACHEES else {}
        except Exception as e:  # un CV en échec ne doit pas bloquer le reste de la queue
            _en_quarantaine(pdf, f"{type(e).__name__}: {e}")
            erreurs.append(f"{pdf.name} : {type(e).__name__}: {e}")
            continue

        # L'id n'est attribué qu'en cas de succès : pas de trou dans la numérotation.
        id_cv = prochain_id()
        dossier = config.CANDIDATS / pdf.parent.name
        dossier.mkdir(parents=True, exist_ok=True)
        ecrire_json(dossier / f"{id_cv}.json", data)
        shutil.move(str(pdf), str(dossier / f"{id_cv}.pdf"))
        _marque(pdf).unlink(missing_ok=True)
        # Après l'écriture du nouveau CV : un arrêt ici laisse deux CV, jamais aucun.
        for ancien in [p for p, fiche in connus.items() if meme_personne(data, fiche)]:
            _mettre_de_cote(ancien, id_cv)
            del connus[ancien]
            remplaces += 1
        connus[dossier / f"{id_cv}.json"] = data
        produits.append(id_cv)
        if data["alertes"]:
            print(f"[queue] {id_cv} : texte caché ({caches} lettres) : CV signalé, il sera ignoré du matching")
        print(f"[queue] {pdf.name} -> candidats/{dossier.name}/{id_cv} | {stats['tokens_prompt']} tok entrée, "
              f"{stats['tokens_sortie']} tok sortie, {stats['temps_s']} s")

    return Resultat.de(produits, erreurs, message=f"{remplaces} ancien(s) CV remplacé(s)" if remplaces else "")
