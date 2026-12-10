"""Chemins et paramètres : CV (partie 1), demandes (partie 2), matching (partie 3)."""

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent   # le dossier APP_/ (le code est dans APP_/src/)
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

# Partie 3 : matching
JOB_SPEC = STORAGE / "job_spec"      # job_spec/<id>.json : exigences d'une demande, utilisées telles quelles
VECTEURS = STORAGE / "vecteurs"      # un .npz par CV candidat, calculé une seule fois
REFERENCE = STORAGE / "reference"    # CV (JSON) du groupe figé qui sert de comparaison (z-scores)
MATCHING = STORAGE / "matching"      # matching/<id>/ : CV retenus + _resume.json
DOUBLONS = STORAGE / "doublons"      # anciens CV remplacés par un plus récent de la même personne
JOURNAL = STORAGE / "journal"        # une ligne par lancement de main.py qui a fait quelque chose

MODELE_EMBEDDING = "ibm-granite/granite-embedding-311m-multilingual-r2"
T1 = 1.0        # satisfait : z du meilleur passage démontré >= T1   (PROVISOIRE, à calibrer)
T2 = 0.5        # partiel : z démontré ou listé >= T2                (PROVISOIRE, à calibrer)
T_DOM_HAUT = 1.0   # domaine du diplôme : satisfait si z >= T_DOM_HAUT (PROVISOIRE)
T_DOM_BAS = 0.5    # partiel si z >= T_DOM_BAS, sinon absent             (PROVISOIRE)
T_PERT = 1.5       # une expérience compte pour les années exigées si elle cite un outil de l'offre ou si z >= T_PERT (PROVISOIRE)
SEUIL_STAGE_MOIS = 6         # une expérience de 6 mois ou moins est un stage (années non comptées)
SEUIL_LETTRES_CACHEES = 10   # plus de 10 lettres invisibles dans le PDF : CV signalé et ignoré
TOP_K = 15      # nombre maximal de CV livrés par demande
SCORE_MIN = 0   # un CV n'est retenu que si son score est strictement supérieur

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
MAX_ESSAIS = 2       # après tant d'arrêts brutaux sur un même CV : quarantaine


def creer_dossiers() -> None:
    for d in (INBOX, QUEUE, CANDIDATS, QUARANTAINE,
              DEMANDES, DEMANDES_ARCHIVE, DEMANDES_QUARANTAINE, JOB_DESC,
              JOB_SPEC, VECTEURS, REFERENCE, MATCHING, JOURNAL, DOUBLONS):
        d.mkdir(parents=True, exist_ok=True)
