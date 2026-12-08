"""Étape 1 : déplace les CV de Storage/inbox vers Storage/queue/<date>/.

Fichier valide (extension .pdf ou .PDF, non vide, vrai PDF) -> file d'attente.
Tout autre fichier -> quarantaine, avec la raison : rien ne reste dans inbox sans qu'on le sache.
Exceptions, laissées en place : fichiers cachés ou temporaires. Un sous-dossier est signalé.
(Un PDF protégé, abîmé ou sans texte est mis en quarantaine à l'étape suivante.)
"""

import shutil
from datetime import datetime

import config
from commun.contrat import Resultat
from commun.fichiers import a_ignorer, est_stable


def _libre(dossier, radical: str, extension: str):
    """<HHMMSS>_<nom> : l'ordre alphabétique est l'ordre d'arrivée. Un compteur évite d'écraser."""
    cible = dossier / f"{datetime.now():%H%M%S}_{radical}{extension}"
    i = 1
    while cible.exists():
        cible = dossier / f"{datetime.now():%H%M%S}_{i}_{radical}{extension}"
        i += 1
    return cible


def defaut(fichier) -> str | None:
    """Raison du rejet, ou None si le fichier peut être traité."""
    if fichier.suffix.lower() != ".pdf":
        return "Format non pris en charge : seuls les PDF sont traités."
    if fichier.stat().st_size == 0:
        return "Fichier vide."
    with open(fichier, "rb") as f:
        if b"%PDF-" not in f.read(1024):
            return "Ce n'est pas un PDF (fichier renommé ou abîmé)."
    return None


def executer(contexte, entrees) -> Resultat:
    jour = datetime.now().strftime("%Y-%m-%d")
    deplaces, erreurs = [], []

    for fichier in sorted(config.INBOX.iterdir(), key=lambda p: p.stat().st_mtime):
        if a_ignorer(fichier):
            continue
        if fichier.is_dir():
            message = f"{fichier.name} : un dossier n'est pas traité, déposer les PDF directement dans inbox"
            print(f"[inbox] {message}")
            erreurs.append(message)
            continue
        if not est_stable(fichier):
            print(f"[inbox] {fichier.name} : encore en copie, ignoré")
            continue
        raison = defaut(fichier)
        dossier = (config.QUARANTAINE if raison else config.QUEUE) / jour
        dossier.mkdir(exist_ok=True)
        cible = _libre(dossier, fichier.stem, fichier.suffix if raison else ".pdf")
        shutil.move(str(fichier), str(cible))
        if not raison:
            print(f"[inbox] {fichier.name} -> {cible.relative_to(config.STORAGE)}")
            deplaces.append(cible.name)
        else:
            (dossier / f"{cible.name}.erreur.txt").write_text(raison, encoding="utf-8")
            print(f"[inbox] {fichier.name} -> quarantaine/{jour} ({raison})")
            erreurs.append(f"{fichier.name} : {raison}")

    print(f"[inbox] {len(deplaces)} fichier(s) déplacé(s)")
    return Resultat.de(deplaces, erreurs)
