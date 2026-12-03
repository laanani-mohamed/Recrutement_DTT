# APP_ — Pipeline de recrutement local (parties 1 et 2)

> **Statut :** parties 1 (CV → JSON) et 2 (demandes de poste) en place, suite en construction.
> Ce document est mis à jour à chaque nouvelle partie
> (voir [Historique](#historique-des-modifications) et [Suite prévue](#suite-prévue)).

## 1. Contexte

Le projet **2-Recrutement** (GreenHire AI) vise à automatiser le traitement des candidatures :
lire des CV au format PDF, en extraire les informations sous forme structurée (JSON), puis, dans
les parties suivantes, les comparer à des demandes de poste et injecter le résultat dans le système RH.

`APP_` est la **nouvelle version, reconstruite partie par partie**, qui fonctionne **entièrement en local,
sur CPU**, sans appel à une API cloud (aucune clé, aucune donnée qui sort de la machine).
Elle remplace progressivement le dossier `APP/` (prototype qui utilisait Groq, Gemini, etc.).

Cette **partie 1** couvre un seul besoin :

> Des CV PDF sont déposés dans un dossier. Le système les range dans une file d'attente datée,
> puis les traite un par un dans l'ordre d'arrivée et produit pour chacun un fichier JSON structuré.

## 2. Vue d'ensemble

```
        consume_inbox.py                      process_queue.py
 ┌───────┐   (étape 1)    ┌───────────────┐    (étape 2)     ┌─────────────────────────────┐
 │ inbox │ ─────────────► │ queue/<date>/ │ ───────────────► │ candidats/<date>/C…01.pdf   │  succès
 └───────┘  déplace les   └───────────────┘  lit dans l'ordre │                    C…01.json│
  PDF déposés  PDF stables  HHMMSS_nom.pdf   + modèle NuExtract└─────────────────────────────┘
                                                      │
                                                      └──────► quarantaine/<date>/nom.pdf      échec
                                                               nom.pdf.erreur.txt
```

Deux scripts indépendants, à lancer l'un après l'autre (à terme par une tâche planifiée) :

| Étape | Script | Rôle |
|---|---|---|
| 1 | [consume_inbox.py](consume_inbox.py) | Déplace les PDF de `inbox` vers `queue/<date du jour>/`. |
| 2 | [process_queue.py](process_queue.py) | Traite la queue dans l'ordre : PDF → texte → modèle → JSON. |

## 3. Structure du dossier

```
APP_/
├── README.md            ce document
├── config.py            chemins et paramètres (modèle, contexte, pages, ...)
├── schemas.py           SCHEMA_CV : le gabarit du JSON produit
├── consume_inbox.py     étape 1 : inbox -> queue
├── process_queue.py     étape 2 : queue -> candidats / quarantaine
├── consume_demandes.py  partie 2 : demandes de poste -> job_desc
├── nuextract.py         moteur : lecture du PDF + appel du modèle NuExtract
├── requirements.txt     dépendances Python
├── .gitignore           exclut Storage/ (données personnelles)
└── Storage/             créé automatiquement, jamais versionné
    ├── inbox/           dépôt des PDF (point d'entrée)
    ├── queue/           file d'attente, un sous-dossier par date
    ├── candidats/       résultats réussis, un sous-dossier par date
    ├── quarantaine/     échecs, un sous-dossier par date
    ├── compteur_id.txt  dernier numéro de CV attribué
    ├── demandes/        dépôt des fichiers JSON de demandes de poste (partie 2)
    ├── demandes_archive/      fichiers de demandes traités sans erreur, par date
    ├── demandes_quarantaine/  fichiers de demandes en erreur, par date
    └── job_desc/        une demande = un JSON : état courant (voir §9)
```

> `Storage/` contient des CV, donc des **données personnelles**. Il est exclu de git
> (`.gitignore`) et ne doit jamais être commité ni partagé.

## 4. Fonctionnement détaillé

### Étape 1 — `consume_inbox.py` (inbox → queue)

1. Liste les fichiers `*.pdf` de `Storage/inbox/`, du plus ancien au plus récent (date de modification).
2. **Ignore** tout PDF modifié depuis moins de `STABILITE_S` secondes (5 s par défaut) : il est
   peut-être encore en cours de copie. Il sera pris au prochain passage.
3. Déplace chaque PDF stable vers `Storage/queue/<YYYY-MM-DD>/<HHMMSS>_<nom d'origine>.pdf`.
   - `<YYYY-MM-DD>` = date du jour du déplacement ;
   - le préfixe `HHMMSS` fait que **l'ordre alphabétique = l'ordre d'arrivée** ;
   - en cas de collision de nom dans la même seconde, un compteur est inséré.
4. Affiche le nombre de fichiers déplacés.

### Étape 2 — `process_queue.py` (queue → JSON)

1. Liste tous les PDF de `Storage/queue/*/` triés par chemin : d'abord par date, puis par heure d'arrivée.
   Si la queue est vide, le script s'arrête **sans charger le modèle**.
2. Charge le modèle NuExtract une seule fois (téléchargé au premier lancement, voir §6).
3. Pour chaque PDF, dans l'ordre :
   1. **Lecture du texte** avec PyMuPDF (`PAGES`, par défaut toutes les pages).
   2. Si le PDF ne contient **aucun texte** (probablement un scan) → quarantaine.
   3. **Extraction** : le texte et le gabarit `SCHEMA_CV` sont donnés au modèle, qui renvoie un JSON.
   4. En cas d'erreur de n'importe quel type → quarantaine, et on passe au CV suivant
      (**un CV en échec ne bloque jamais le reste de la queue**).
   5. En cas de succès :
      - un identifiant est attribué (voir §5) ;
      - le JSON est écrit en `.json.tmp` puis renommé, donc **jamais de JSON tronqué visible** ;
      - le PDF est déplacé et renommé avec le même identifiant.

### Cas qui envoient un CV en quarantaine

| Cause | Message dans le `.erreur.txt` |
|---|---|
| PDF sans texte (scan, image) | `Aucun texte extractible (PDF scanné ? un OCR est nécessaire).` |
| CV trop long pour le contexte du modèle | `Trop long : N tokens de prompt + 2048 de sortie > contexte 16384.` |
| Réponse du modèle coupée | `Sortie coupée (max_tokens atteint) : JSON incomplet.` |
| JSON invalide renvoyé par le modèle | erreur `JSONDecodeError` |
| PDF corrompu ou illisible | erreur PyMuPDF |

Pour retraiter un CV mis en quarantaine après correction du problème : replacer le PDF
dans `Storage/inbox/` et relancer les deux étapes.

## 5. Identifiants et nommage

- **Identifiant d'un CV :** `C` + 11 chiffres, séquentiel : `C00000000001`, `C00000000002`, …
- Le **JSON et le PDF d'un même CV portent exactement le même identifiant** :
  `candidats/2026-12-02/C00000000001.pdf` et `candidats/2026-12-02/C00000000001.json`.
- L'identifiant n'est attribué **qu'en cas de succès** : pas de trou dans la numérotation à cause des échecs.
- Le dernier numéro attribué est stocké dans `Storage/compteur_id.txt`.
- Le sous-dossier `<date>` de `candidats/` et de `quarantaine/` est la **date de dépôt dans la queue**
  (celle de l'étape 1), pas la date de traitement.

## 6. Le modèle d'extraction

| Élément | Valeur |
|---|---|
| Modèle | **NuExtract3** (NuMind), format GGUF, quantification `Q4_K_M` |
| Dépôt | `numind/NuExtract3-GGUF` sur Hugging Face |
| Moteur d'exécution | `llama-cpp-python` (llama.cpp) |
| Matériel | **CPU uniquement** (`N_GPU_LAYERS = 0`) |
| Téléchargement | automatique au premier lancement (plusieurs Go), mis en cache par `huggingface_hub` |

NuExtract est un modèle spécialisé dans l'extraction : on lui donne un **gabarit JSON** (les champs voulus
et leur type) et un texte, il remplit le gabarit. Un champ introuvable vaut `null`, une liste vide vaut `[]`.

### Le gabarit (`schemas.py`)

Types NuExtract utilisés : `verbatim-string` (texte recopié tel quel), `string` (reformulable), `email`.

```
nom_complet, email, telephone, localisation, titre_poste, synthèse
competences            : liste de textes
langues                : liste de { langue, niveau }
experience             : liste de { poste, entreprise, secteur_activite,
                                    date_debut_YYYY-MM, date_fin_YYYY-MM_ou_present,
                                    synthèse, citation_poste }
formation              : liste de { diplome, etablissement,
                                    date_debut_YYYY-MM, date_fin_YYYY-MM_ou_present,
                                    status_realisation : en cours | termine | abandonne | autre }
```

Le JSON écrit sur disque contient **uniquement ces champs** (pas de métadonnées). Les mesures
(tokens, temps) sont seulement affichées dans la console.

### Paramètres (`config.py`)

| Paramètre | Défaut | Effet |
|---|---|---|
| `N_CTX` | 16384 | Taille de la fenêtre du modèle (texte du CV + gabarit + réponse). Plus grand = plus de RAM. |
| `N_BATCH` | 512 | Taille de lot de traitement du prompt. |
| `N_GPU_LAYERS` | 0 | 0 = CPU pur. |
| `N_THREADS` | nb de cœurs | Threads CPU utilisés. |
| `USE_GRAMMAR` | `True` | `True` force un JSON valide conforme au gabarit, mais peut être plus lent sur CPU. |
| `MAX_TOKENS` | 2048 | Taille maximale de la réponse. Une réponse coupée part en quarantaine. |
| `PAGES` | `"all"` | Pages lues : `"all"`, `"1-2"`, `"1,3,5-6"`. |
| `STABILITE_S` | 5 | Délai (s) sans modification avant qu'un PDF de l'inbox soit pris. |

## 7. Installation et utilisation

Prérequis : Python 3.10+ (le projet utilise 3.10).

```bash
cd APP_
pip install -r requirements.txt        # llama-cpp-python, pymupdf, jinja2, huggingface_hub

cp mon_cv.pdf Storage/inbox/           # déposer un ou plusieurs CV (le dossier est créé au premier lancement)
python consume_inbox.py                # étape 1 : inbox -> queue
python process_queue.py                # étape 2 : queue -> candidats (1er lancement : téléchargement du modèle)
```

Résultat attendu dans la console, par exemple :

```
[inbox] mon_cv.pdf -> queue/2026-12-02/150626_mon_cv.pdf
[queue] 150626_mon_cv.pdf -> candidats/2026-12-02/C00000000001 | 1830 tok entrée, 940 tok sortie, 95.2 s
```

*(Exemple de format ; les chiffres dépendent du CV et de la machine.)*

## 8. Limites connues (partie 1)

- **Pas d'OCR :** un PDF scanné (image) est mis en quarantaine.
- **Pas de détection de doublons :** le même CV déposé deux fois reçoit deux identifiants.
- **Une seule instance à la fois :** le compteur d'identifiants n'est pas protégé contre deux
  exécutions simultanées de `process_queue.py`.
- **Ne jamais supprimer `compteur_id.txt`** : la numérotation repartirait à 1 et pourrait écraser
  d'anciens fichiers.
- **Pas de planification :** les deux scripts se lancent à la main.
- **Qualité d'extraction non mesurée sur cette version :** la précision n'a pas encore été évaluée sur
  un jeu de CV de référence. L'ancien harnais est dans `APP/eval/` (`run_eval.py`, CV de référence dans
  `APP/eval/gold/`). Lors d'un test précédent dans `APP/`, NuExtract a échoué avec l'erreur
  `llama_decode returned -3` : la cause n'est pas encore diagnostiquée.
- **Testé partiellement :** l'étape 1 a été exécutée sur un vrai PDF. L'étape 2 a été validée avec un
  faux modèle (numérotation, rangement par date, quarantaine), mais **pas encore avec NuExtract réel**.

## 9. Partie 2 — Demandes de poste (`consume_demandes.py`)

Une **demande de poste** est une offre à pourvoir (un identifiant, un poste, une description, un statut).
Cette partie les reçoit et tient à jour, pour chacune, un fichier d'état dans `Storage/job_desc/`.
Elle prépare la matière du futur matching avec les CV.

### Entrée

Des fichiers `.json` déposés dans `Storage/demandes/`. Chaque fichier contient **un objet ou une liste d'objets** :

```json
{ "id": "REQ-2026-014", "poste": "Data Engineer", "description": "…texte de l'offre…", "statut": "ouvert" }
```

- `id` : libre (texte ou nombre). Les espaces autour sont retirés, rien d'autre n'est imposé.
- `statut` : `ouvert` ou `cloture`. Les variantes sont acceptées (`Ouvert`, `ouverte`, `Clôturé`, `cloturer`, …) et normalisées.
  Toute autre valeur est une erreur.
- `description` et `poste` : texte non vide. Il n'y a **pas de taille maximale**.

### Sortie : `Storage/job_desc/<id>.json`

```json
{
  "id": "REQ-2026-014",
  "poste": "Data Engineer",
  "description": "…",
  "statut": "cloture",
  "date_reception": "2026-12-03T11:27:50",
  "date_statut": "2026-12-05T09:02:11"
}
```

- `date_reception` : première réception de la demande, **jamais modifiée**.
- `date_statut` : date du dernier changement de statut (égale à `date_reception` à la création).
- Le nom du fichier est l'id, avec les caractères non sûrs remplacés par `_` (`A/2` → `A_2.json`).

### Règles (la comparaison se fait sur l'**id seul**)

| Situation | Action |
|---|---|
| id inconnu | La demande est créée. |
| id connu, même statut | **Rien** : la description et le poste du fichier reçu sont ignorés. |
| id connu, statut différent | `statut` et `date_statut` sont mis à jour. |

La **description ne peut pas être modifiée** : après la première réception, elle n'est plus jamais réécrite.
Il n'y a pas d'historique des changements : seul l'état courant est conservé.

### Traitement des fichiers

1. Les fichiers de `Storage/demandes/` sont pris du plus ancien au plus récent (si deux fichiers concernent
   le même id, le plus récent s'applique en dernier). Un fichier modifié depuis moins de 5 s est ignoré.
2. Chaque élément est validé puis appliqué **indépendamment** : une demande invalide ne bloque pas les autres.
3. Fichier sans aucune erreur → `demandes_archive/<date>/<HHMMSS>_<nom>.json` (jamais supprimé).
4. Fichier avec au moins une erreur → `demandes_quarantaine/<date>/…` avec un `.erreur.txt` qui liste les
   problèmes (« élément 2 : id manquant »). Les éléments valides du même fichier ont quand même été appliqués ;
   pour corriger, redéposer un fichier ne contenant que les éléments corrigés.

| Cause d'erreur | Message |
|---|---|
| JSON illisible | `fichier illisible : JSONDecodeError: …` |
| Liste vide | `aucune demande dans le fichier` |
| Élément qui n'est pas un objet | `ce n'est pas un objet JSON` |
| `id`, `description` ou `poste` absent ou vide | `id manquant`, `description manquante ou vide`, … |
| Statut autre que ouvert/cloture | `statut inconnu ('fini' : attendu ouvert ou cloture)` |
| Deux ids différents qui donnent le même nom de fichier (`A/2` et `A_2`) | `nom de fichier A_2.json déjà utilisé par l'id 'A/2'` |

### Utilisation

```bash
cp ma_demande.json Storage/demandes/
python consume_demandes.py
# [demandes] REQ-2026-014 : créée (ouvert)
# [demandes] ma_demande.json -> demandes_archive/2026-12-03
```

*(Le statut `cloture` servira aux parties suivantes : une demande clôturée ne sera plus proposée de
nouveaux candidats. Cela n'est pas encore implémenté.)*

## 10. Suite prévue

À réaliser partie par partie (l'ordre peut évoluer) :

1. Tâche planifiée qui enchaîne l'étape 1, l'étape 2 et la consommation des demandes.
2. Script de matching : pour chaque demande **ouverte**, sélectionner environ 15 CV parmi les candidats et les
   copier dans un sous-dossier par demande, avec `id_demande` ajouté au JSON.
3. Codification des champs selon le système RH et injection en base.

## Historique des modifications

| Date | Modification |
|---|---|
| 2026-12-02 | Création de `APP_` : étape 1 (inbox → queue datée), étape 2 (queue → JSON avec NuExtract3 sur CPU). |
| 2026-12-02 | Identifiants séquentiels `C` + 11 chiffres ; rangement de `candidats/` et `quarantaine/` par date ; détection de doublons par hash retirée. |
| 2026-12-03 | Partie 2 : `consume_demandes.py` (demandes de poste JSON → `Storage/job_desc/<id>.json`, mise à jour du statut par id, archive et quarantaine par date). `USE_GRAMMAR` passé à `True` (valeur de `config.py`). |
