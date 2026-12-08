"""Étape 1 : déplace les PDF de Storage/inbox vers Storage/queue/<date>/."""

import shutil
from datetime import datetime

import config
from commun.contrat import Resultat
from commun.fichiers import est_stable


def executer(contexte, entrees) -> Resultat:
    dossier = config.QUEUE / datetime.now().strftime("%Y-%m-%d")
    deplaces = []

    for pdf in sorted(config.INBOX.glob("*.pdf"), key=lambda p: p.stat().st_mtime):
        if not est_stable(pdf):
            print(f"[inbox] {pdf.name} : encore en copie, ignoré")
            continue
        dossier.mkdir(exist_ok=True)
        # L'horodatage en préfixe fait de l'ordre alphabétique l'ordre d'arrivée.
        cible = dossier / f"{datetime.now():%H%M%S}_{pdf.name}"
        i = 1
        while cible.exists():
            cible = dossier / f"{datetime.now():%H%M%S}_{i}_{pdf.name}"
            i += 1
        shutil.move(str(pdf), str(cible))
        print(f"[inbox] {pdf.name} -> {cible.relative_to(config.STORAGE)}")
        deplaces.append(cible.name)

    print(f"[inbox] {len(deplaces)} fichier(s) déplacé(s)")
    return Resultat.de(deplaces)
