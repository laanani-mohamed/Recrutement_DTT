"""Étape 1 : déplace les PDF de Storage/inbox vers Storage/queue/<date>/.

Usage : python consume_inbox.py
"""

import shutil
import time
from datetime import datetime

import config


def est_stable(fichier) -> bool:
    """Faux si le fichier a été modifié très récemment (copie en cours)."""
    return time.time() - fichier.stat().st_mtime >= config.STABILITE_S


def consommer() -> int:
    config.creer_dossiers()
    maintenant = datetime.now()
    dossier = config.QUEUE / maintenant.strftime("%Y-%m-%d")
    deplaces = 0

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
        deplaces += 1

    print(f"[inbox] {deplaces} fichier(s) déplacé(s)")
    return deplaces


if __name__ == "__main__":
    consommer()
