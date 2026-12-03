"""Chemins et paramètres de la partie 1 : inbox -> queue -> JSON."""

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent
STORAGE = RACINE / "Storage"

INBOX = STORAGE / "inbox"                   # dépôt des PDF
QUEUE = STORAGE / "queue"                   # queue/<YYYY-MM-DD>/<HHMMSS>_<nom>.pdf
CANDIDATS = STORAGE / "candidats"           # candidats/<YYYY-MM-DD>/C00000000001.pdf + .json
QUARANTAINE = STORAGE / "quarantaine"       # quarantaine/<YYYY-MM-DD>/<nom>.pdf + <nom>.pdf.erreur.txt
COMPTEUR_ID = STORAGE / "compteur_id.txt"   # dernier numéro de CV attribué

# Partie 2 : demandes de poste
DEMANDES = STORAGE / "demandes"                          # dépôt des fichiers .json de demandes
DEMANDES_ARCHIVE = STORAGE / "demandes_archive"          # demandes_archive/<YYYY-MM-DD>/<HHMMSS>_<nom>.json
DEMANDES_QUARANTAINE = STORAGE / "demandes_quarantaine"  # fichier en erreur + <nom>.json.erreur.txt
JOB_DESC = STORAGE / "job_desc"                          # job_desc/<id>.json : état courant de chaque demande

# Un fichier modifié depuis moins de N secondes est considéré comme encore en cours de copie.
STABILITE_S = 5

# Modèle NuExtract (GGUF, CPU)
REPO_ID = "numind/NuExtract3-GGUF"
FICHIER_MODELE = "NuExtract3-Q4_K_M.gguf"  # éviter Q2_K
N_CTX = 16384        # prompt + réponse
N_BATCH = 512
N_GPU_LAYERS = 0     # 0 = CPU pur
N_THREADS = os.cpu_count()
USE_GRAMMAR = True  # True = JSON garanti mais parfois plus lent sur CPU
MAX_TOKENS = 2048
PAGES = "all"        # "all", "1-2", "1,3"


def creer_dossiers() -> None:
    for d in (INBOX, QUEUE, CANDIDATS, QUARANTAINE,
              DEMANDES, DEMANDES_ARCHIVE, DEMANDES_QUARANTAINE, JOB_DESC):
        d.mkdir(parents=True, exist_ok=True)
