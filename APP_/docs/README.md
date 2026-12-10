# APP_ — Pipeline de recrutement local (parties 1 à 3)

> **Statut :** parties 1 (CV → JSON) et 2 (demandes de poste) en place ; partie 3 (matching) **codée et vérifiée avec de faux modèles, pas encore lancée avec les vrais** (§10).
> Ce document est mis à jour à chaque nouvelle partie
> (voir [Historique](#historique-des-modifications) et [Suite prévue](#11-suite-prévue)).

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
        cv_reception.py                       cv_extraction.py
 ┌───────┐   (étape 1)    ┌───────────────┐    (étape 2)     ┌─────────────────────────────┐
 │ inbox │ ─────────────► │ queue/<date>/ │ ───────────────► │ candidats/<date>/C…01.pdf   │  succès
 └───────┘  déplace les   └───────────────┘  lit dans l'ordre │                    C…01.json│
  PDF déposés  PDF stables  HHMMSS_nom.pdf   + modèle NuExtract└─────────────────────────────┘
                                                      │
                                                      └──────► quarantaine/<date>/nom.pdf      échec
                                                               nom.pdf.erreur.txt
```

Les deux étapes sont des modules appelés par l'orchestrateur, avec `python src/main.py cv` :

| Étape | Module | Rôle |
|---|---|---|
| 1 | [cv_reception.py](../src/etapes/cv_reception.py) | Déplace les PDF de `inbox` vers `queue/<date du jour>/`. |
| 2 | [cv_extraction.py](../src/etapes/cv_extraction.py) | Traite la queue dans l'ordre : PDF → texte → modèle → JSON. |

## 3. Structure du dossier

```
APP_/
├── docs/
│   ├── README.md              ce document
│   ├── extraction_cv.md       partie 1 : extraction des CV, exemple pas à pas
│   ├── extraction_demande.md  partie 2 : demandes de poste, exemple pas à pas
│   └── MATCHING.md            partie 3 : conception du matching, exemple pas à pas, résultats des tests
├── src/
│   ├── main.py               orchestrateur : le seul point d'entrée (§3 bis)
│   ├── config.py             chemins et paramètres
│   ├── purge.py              efface un candidat partout (§3 ter)
│   ├── commun/
│   │   ├── contrat.py        Resultat et Contexte : ce que s'échangent l'orchestrateur et les étapes
│   │   ├── fichiers.py       écriture sûre, fichier encore en copie
│   │   ├── identite.py       nom, e-mail, téléphone : doublons et purge
│   │   ├── nuextract.py      moteur : appel du modèle NuExtract
│   │   ├── passages.py       nettoyage et découpage d'un CV
│   │   ├── pdf.py            texte du PDF, sans le texte invisible
│   │   └── schemas.py        gabarits du CV et de l'offre
│   └── etapes/
│       ├── cv_reception.py        1. inbox -> queue
│       ├── cv_extraction.py       2. queue -> candidats / quarantaine
│       ├── demande_reception.py   3. demandes -> job_desc
│       ├── demande_exigences.py   4. job_desc -> job_spec (exigences)
│       ├── vectorisation.py       5. candidats -> vecteurs
│       └── matching.py            6. vecteurs + exigences -> matching/<id>/
├── tests/test_pipeline.py    tout le pipeline, sans modèle ni réseau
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
    ├── job_desc/        une demande = un JSON : état courant (voir §9)
    ├── job_spec/        exigences d'une demande (voir §10)
    ├── reference/       CV JSON du groupe de comparaison figé (à remplir une fois)
    ├── vecteurs/        vecteurs des CV, calculés une seule fois
    ├── doublons/        anciens CV remplacés par un plus récent de la même personne
    ├── journal/         une ligne de compteurs par lancement qui a fait quelque chose
    └── matching/        résultats : un dossier par demande
```

> `Storage/` contient des CV, donc des **données personnelles**. Il est exclu de git
> (`.gitignore`) et ne doit jamais être commité ni partagé.

## Les modules et leur rôle

Tout le code est dans `src/`. Une seule commande à connaître : `python src/main.py`.

### Pilotage

| Module | Fonctionnalité |
|---|---|
| [main.py](../src/main.py) | **Orchestrateur.** Lance les étapes dans l'ordre de leurs dépendances (`tout`, `cv`, `demandes`, `matching`) et la purge ; transmet les résultats ; ignore les étapes qui dépendent d'une étape en panne ; verrou contre deux lancements ; journal. |
| [config.py](../src/config.py) | Chemins des dossiers et réglages : modèles, `T1`, `T2`, `TOP_K`, `SCORE_MIN`, `MAX_ESSAIS`, `PAGES`. |

### Les six étapes (`etapes/`)

| # | Module | Fonctionnalité | Lit | Écrit |
|---|---|---|---|---|
| 1 | [cv_reception.py](../src/etapes/cv_reception.py) | Contrôle chaque fichier déposé ; met en file les PDF valides, les autres en quarantaine avec la raison. | `inbox/` | `queue/`, `quarantaine/` |
| 2 | [cv_extraction.py](../src/etapes/cv_extraction.py) | Extrait un JSON par CV (NuExtract), attribue l'identifiant, gère les 2 essais après un plantage et remplace l'ancien CV d'une même personne. | `queue/` | `candidats/`, `doublons/`, `quarantaine/` |
| 3 | [demande_reception.py](../src/etapes/demande_reception.py) | Valide les offres déposées, crée la demande ou change son statut. | `demandes/` | `job_desc/`, `demandes_archive/`, `demandes_quarantaine/` |
| 4 | [demande_exigences.py](../src/etapes/demande_exigences.py) | Tire de la description les exigences `must_have` / `nice_to_have` (NuExtract). | `job_desc/` | `job_spec/` |
| 5 | [vectorisation.py](../src/etapes/vectorisation.py) | Calcule une fois les vecteurs de chaque CV (Granite) ; supprime ceux des CV disparus. | `candidats/`, `reference/` | `vecteurs/`, `reference/vecteurs/` |
| 6 | [matching.py](../src/etapes/matching.py) | Compare exigences et CV, attribue les statuts et le score, livre au plus 15 CV avec leurs preuves. | `job_spec/`, `vecteurs/` | `matching/<id>/` |

### Effacement

| Module | Fonctionnalité |
|---|---|
| [purge.py](../src/purge.py) | **Efface un candidat partout** (identifiant, e-mail, téléphone ou nom) : candidats, doublons, vecteurs, résultats, fichiers en attente ou en quarantaine, référence. Montre la liste avant ; n'efface qu'avec `--confirmer` (§3 ter). |

### Modules partagés (`commun/`)

| Module | Fonctionnalité |
|---|---|
| [contrat.py](../src/commun/contrat.py) | `Resultat` (ce que renvoie chaque étape) et `Contexte` (NuExtract chargé une seule fois). |
| [fichiers.py](../src/commun/fichiers.py) | Écriture sûre d'un JSON, détection d'un fichier encore en copie, fichiers à ignorer. |
| [pdf.py](../src/commun/pdf.py) | Lit le texte d'un PDF sans le texte invisible ; refuse un PDF protégé. |
| [nuextract.py](../src/commun/nuextract.py) | Charge NuExtract et lui fait remplir un gabarit JSON. |
| [schemas.py](../src/commun/schemas.py) | Gabarits du CV et de l'offre, consignes données au modèle. |
| [passages.py](../src/commun/passages.py) | Retire identité et dates d'un CV et le découpe en passages. |
| [identite.py](../src/commun/identite.py) | Compare des noms, e-mails et téléphones (doublons et purge). |

Contrôle : [tests/test_pipeline.py](../tests/test_pipeline.py) vérifie tout le pipeline avec de faux modèles.

## 3 bis. L'orchestrateur (`src/main.py`)

```
inbox    ─► [1 cv_reception]      ─► [2 cv_extraction] ─► [5 vectorisation] ─────────┐
                                                                                     ├─► [6 matching]
demandes ─► [3 demande_reception] ─► [4 demande_exigences] ──────────────────────────┘
```

| Commande | Étapes | Si un lancement est déjà en cours |
|---|---|---|
| `python src/main.py` (ou `tout`) | 1 à 6 | attend son tour |
| `python src/main.py cv` | 1, 2 | renonce |
| `python src/main.py demandes` | 3, 4 | renonce |
| `python src/main.py matching` | 5, 6 | attend son tour |

- Chaque étape expose `executer(contexte, entrees)` et renvoie un `Resultat` (statut `ok`, `rien`, `echec` ou `ignoree`,
  éléments produits et en erreur). L'orchestrateur transmet ces résultats aux étapes qui en dépendent.
- **Les fichiers de `Storage/` restent la référence :** une étape relit tout son dossier d'entrée, pas seulement les nouveautés.
- Un élément en échec ne bloque pas l'étape ; une étape **en panne** fait ignorer celles qui en dépendent, l'autre branche continue.
- NuExtract est chargé une seule fois par lancement, puis libéré avant Granite.
- Code de sortie : 1 si une étape est en panne.

**Exemple de planification (non installée)** avec `cron`, en utilisant le chemin complet de Python :

```
*/15 * * * *  cd /chemin/APP_ && python src/main.py cv; python src/main.py demandes
0 22 * * *    cd /chemin/APP_ && python src/main.py matching
```

Sur macOS, `launchd` est préférable : `cron` ne rattrape pas une tâche manquée pendant la veille.

## 3 ter. Effacer un candidat (`src/purge.py`)

```bash
python src/main.py purge C00000000012                       # liste ce qui serait effacé, sans rien toucher
python src/main.py purge "prenom.nom@mail.com" --confirmer  # efface, définitivement
```

La cible est un identifiant, un e-mail, un téléphone ou un nom complet (au moins deux mots).

- **Effacé :** le PDF, le JSON, les vecteurs, les copies dans `matching/` (offres ouvertes **et clôturées**), les lignes
  des `_resume.json`, les fichiers encore dans `inbox/`, `queue/` et `quarantaine/`, la copie éventuelle dans `reference/`.
- **Autres CV de la même personne :** retrouvés par l'e-mail ou le téléphone, pas par le seul nom (homonymes).
- **Toujours lire la liste avant `--confirmer`**, surtout avec un nom.
- **À vérifier à la main :** les PDF sans texte (scans) sont signalés, car ils ne peuvent pas être reconnus.
- **Hors de portée :** les sauvegardes, les sorties de console redirigées dans un fichier et le dépôt git.
- Le journal garde la date, les identifiants effacés et le nombre de fichiers, sans donnée d'identité.
- Un effacement dans le groupe de référence peut changer légèrement les scores.

## 4. Fonctionnement détaillé

> Exemple complet pas à pas, avec les sorties réelles du code : **[extraction_cv.md](extraction_cv.md)**.

### Étape 1 — `etapes/cv_reception.py` (inbox → queue)

> Contrôle de validité : extension `.pdf` ou `.PDF`, fichier non vide, signature d'un PDF. Tout autre fichier part en
> quarantaine avec la raison. Les fichiers cachés ou temporaires sont laissés en place ; un sous-dossier est signalé.

1. Liste les fichiers `*.pdf` de `Storage/inbox/`, du plus ancien au plus récent (date de modification).
2. **Ignore** tout PDF modifié depuis moins de `STABILITE_S` secondes (5 s par défaut) : il est
   peut-être encore en cours de copie. Il sera pris au prochain passage.
3. Déplace chaque PDF stable vers `Storage/queue/<YYYY-MM-DD>/<HHMMSS>_<nom d'origine>.pdf`.
   - `<YYYY-MM-DD>` = date du jour du déplacement ;
   - le préfixe `HHMMSS` fait que **l'ordre alphabétique = l'ordre d'arrivée** ;
   - en cas de collision de nom dans la même seconde, un compteur est inséré.
4. Affiche le nombre de fichiers déplacés.

### Étape 2 — `etapes/cv_extraction.py` (queue → JSON)

1. Liste tous les PDF de `Storage/queue/*/` triés par chemin : d'abord par date, puis par heure d'arrivée.
   Si la queue est vide, le script s'arrête **sans charger le modèle**.
2. Charge le modèle NuExtract une seule fois (téléchargé au premier lancement, voir §6).
3. Pour chaque PDF, dans l'ordre :
   1. **Lecture du texte** avec PyMuPDF (`PAGES`, par défaut toutes les pages). Le texte invisible (blanc sur blanc,
      transparent, minuscule, recouvert) est ignoré ; la couche OCR d'un scan est gardée.
   2. Si le PDF ne contient **aucun texte** (probablement un scan) → quarantaine.
   3. **Extraction** : le texte et le gabarit `SCHEMA_CV` sont donnés au modèle, qui renvoie un JSON.
   4. En cas d'erreur de n'importe quel type → quarantaine, et on passe au CV suivant
      (**un CV en échec ne bloque jamais le reste de la queue**). Un arrêt brutal ne lève aucune erreur : chaque essai
      est noté avant le traitement, et après 2 essais (`MAX_ESSAIS`) le CV part en quarantaine.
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
| Format autre que PDF (`.docx`, image…) | `Format non pris en charge : seuls les PDF sont traités.` |
| Fichier de 0 octet | `Fichier vide.` |
| Autre fichier renommé en `.pdf` | `Ce n'est pas un PDF (fichier renommé ou abîmé).` |
| PDF protégé | `PDF protégé par un mot de passe.` |
| Arrêt brutal pendant le traitement, 2 fois (`MAX_ESSAIS`) | `2 essais sans aboutir : arrêt brutal pendant le traitement (modèle ou mémoire).` |

Pour retraiter un CV mis en quarantaine après correction du problème : replacer le PDF
dans `Storage/inbox/` et relancer les deux étapes.

## 5. Identifiants et nommage

- **Identifiant d'un CV :** `C` + 11 chiffres, séquentiel : `C00000000001`, `C00000000002`, …
- Le **JSON et le PDF d'un même CV portent exactement le même identifiant** :
  `candidats/2026-12-02/C00000000001.pdf` et `candidats/2026-12-02/C00000000001.json`.
- L'identifiant n'est attribué **qu'en cas de succès** : pas de trou dans la numérotation à cause des échecs.
- Le dernier numéro attribué est stocké dans `Storage/compteur_id.txt`. S'il est vide ou perdu, la numérotation
  reprend après le plus grand numéro présent sur le disque : aucun fichier n'est écrasé.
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

### Le gabarit (`commun/schemas.py`)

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
python src/main.py cv                  # étapes 1 et 2 (1er lancement : téléchargement du modèle)
```

Résultat attendu dans la console, par exemple :

```
[inbox] mon_cv.pdf -> queue/2026-12-02/150626_mon_cv.pdf
[queue] 150626_mon_cv.pdf -> candidats/2026-12-02/C00000000001 | 1830 tok entrée, 940 tok sortie, 95.2 s
```

*(Exemple de format ; les chiffres dépendent du CV et de la machine.)*

## 8. Limites connues (partie 1)

- **Pas d'OCR :** un PDF scanné (image) est mis en quarantaine.
- **Doublons :** reconnus après extraction par le même nom **et** le même e-mail ou téléphone ; le plus récent est gardé,
  l'ancien va dans `doublons/`. Sans nom ni contact, ou si le modèle les lit mal, les deux CV restent.
- **Une seule instance à la fois :** `main.py` pose un verrou (`Storage/.verrou`), qui ne fonctionne que sous
  macOS et Linux.
- **Pas de planification installée :** `main.py` se lance à la main (exemple de planification au §3 bis).
- **Qualité d'extraction non mesurée sur cette version :** la précision n'a pas encore été évaluée sur
  un jeu de CV de référence. L'ancien harnais est dans `APP/eval/` (`run_eval.py`, CV de référence dans
  `APP/eval/gold/`). Lors d'un test précédent dans `APP/`, NuExtract a échoué avec l'erreur
  `llama_decode returned -3` : la cause n'est pas encore diagnostiquée.
- **Testé partiellement :** l'étape 1 a été exécutée sur un vrai PDF. L'étape 2 a été validée avec un
  faux modèle (numérotation, rangement par date, quarantaine), mais **pas encore avec NuExtract réel**.

## 9. Partie 2 — Demandes de poste (`etapes/demande_reception.py`)

> Exemple complet pas à pas, avec les sorties réelles du code : **[extraction_demande.md](extraction_demande.md)**.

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

0. Tout fichier qui n'est pas un `.json` (ou `.JSON`) part dans `demandes_quarantaine/` avec la raison ; les fichiers
   cachés ou temporaires sont laissés en place.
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
python src/main.py demandes      # réception, puis préparation des exigences (NuExtract)
# [demandes] REQ-2026-014 : créée (ouvert)
# [demandes] ma_demande.json -> demandes_archive/2026-12-03
```

*(Une demande `cloture` n'est plus traitée par le matching ; son dossier de résultats existant est conservé.)*

## 10. Partie 3 — Matching CV / demande

> Le code existe et a été vérifié avec de **faux modèles** (`python tests/test_pipeline.py`). Il n'a **pas encore été lancé
> avec NuExtract3 ni avec Granite**. Le détail (principe, exemple pas à pas, résultats des tests) est dans
> **[MATCHING.md](MATCHING.md)**.

### Utilisation

```bash
cd APP_
pip install -r requirements.txt            # ajoute numpy et sentence-transformers

# une seule fois : le groupe de CV qui sert de point de comparaison (30 au minimum)
mkdir -p Storage/reference && cp ../notebook/Benshmark/cv_json/*.json Storage/reference/

python src/main.py demandes                # réception et exigences -> job_spec/ (utilisées sans validation)
python src/main.py matching                # vectorisation des nouveaux CV, puis matching/<id>/
```

Au premier lancement, les modèles absents du cache sont téléchargés par leurs bibliothèques.
Pour l'interdire : `HF_HUB_OFFLINE=1 python src/main.py matching` (l'étape échoue alors si le modèle manque).

| Étape | Entrée | Sortie |
|---|---|---|
| `demande_exigences` | `job_desc/<id>.json` ouvert | `job_spec/<id>.json` : exigences typées (`type`, `categorie`, `outils`, `annees_min`, `niveau_min`, `domaine`…) |
| `vectorisation` | `candidats/`, `reference/` | `vecteurs/C….npz` : vecteurs, passages, modèle |
| `matching` | `job_spec/`, `vecteurs/` | `matching/<id>/` : au plus 15 CV (PDF, JSON enrichi) et `_resume.json` |

Réglages dans `src/config.py` : `T1`, `T2`, `T_DOM_HAUT`, `T_DOM_BAS`, `T_PERT` (**provisoires**), `TOP_K`, `SCORE_MIN`, `MODELE_EMBEDDING`.

### But

Pour chaque demande `ouvert` de `Storage/job_desc/`, sélectionner parmi les CV de `Storage/candidats/` les
environ **15 meilleurs**, chacun avec un score de 0 à 100, un statut par exigence (*satisfait*, *partiel*, *absent*)
et une **preuve** (l'extrait du CV qui justifie le statut). Tout en local, sur CPU.

### Principe en bref

1. La description de la demande est transformée **une seule fois** par NuExtract3 en exigences **typées** (outil, années, diplôme, compétence, qualité ; *indispensable* / *souhaitable*), utilisées telles quelles.
2. Chaque CV est **assaini** (nom, email, téléphone et lieu retirés), **découpé en passages typés**
   (expérience, compétence, formation, profil) et chaque passage est transformé en **vecteur** par un modèle
   d'embeddings (une liste de nombres qui représente le sens du texte). Les vecteurs sont calculés **une seule
   fois par CV** puis conservés.
3. Pour chaque exigence, on mesure la **ressemblance** (similarité cosinus) avec chaque passage, on garde le meilleur
   passage **démontré** (expérience ou formation) et le meilleur passage **listé** (compétences).
4. On situe chaque CV **par rapport aux autres CV** pour la même exigence (décision relative, pas de seuil absolu).
5. Le **statut** dépend du type de passage : une preuve dans une expérience donne *satisfait*, une simple mention dans
   la liste de compétences donne *partiel*. Les outils sont cherchés **mot pour mot** ; les années, le diplôme
   et les stages ont leurs propres règles (voir [MATCHING.md §9](MATCHING.md)).
6. Le **score** est calculé en Python avec la formule du scoring actuel (indispensable ×3, souhaitable ×1 ;
   satisfait 1, partiel 0,5, absent 0 ; pour les années d'expérience, *faible* 0,25).
7. Résultats dans `Storage/matching/<id_demande>/` : copie du PDF, copie du JSON enrichi (`id_demande`,
   score, rang, verdicts avec preuves) et `_resume.json`. Le JSON d'origine reste inchangé.

### Modèle retenu après les tests

**Granite Embedding 311M multilingual R2** (`ibm-granite/granite-embedding-311m-multilingual-r2`), avec un
découpage des CV en groupes de 2 phrases (variante « B » : expériences coupées, compétences en une seule liste).
Sur 100 CV et 4 offres, il retrouve 86 % des bons profils dans les 15 premiers contre 55 % pour
multilingual-e5-small (méthode du plan). Il est plus coûteux sur CPU. Voir
[MATCHING.md §6](MATCHING.md#6-choix-du-modèle--ce-que-les-tests-ont-montré) pour les chiffres et les réserves.

### Ce qui est testé et ce qui ne l'est pas

| Testé (notebooks `notebook/Matching_*.ipynb` et `Benshmark/`) | Pas encore testé avec les vrais modèles |
|---|---|
| Temps de chargement, temps par CV, RAM de plusieurs modèles | Structuration des exigences d'une demande |
| Classement de 100 CV face à 5 offres réelles | Seuils de décision figés et validés |
| Statuts, fausses alertes, comparaison avec « un vecteur par CV » | Vérification par mots-clés intégrée au score |
| | Évaluation par un recruteur, CV en image passés par NuExtract |

Les statuts de référence du test ont été **annotés par l'assistant** et doivent être relus par un recruteur
avant la mise en production.

## 11. Suite prévue

À réaliser partie par partie (l'ordre peut évoluer) :

1. Tâche planifiée qui enchaîne l'étape 1, l'étape 2 et la consommation des demandes.
2. **Matching** (§10 et [MATCHING.md](MATCHING.md)) : le code des étapes 3.0 à 3.2 est écrit ; il reste à le lancer
   avec les vrais modèles, puis à évaluer sur des CV annotés par un recruteur et à calibrer les seuils (3.3).
3. Codification des champs selon le système RH et injection en base.

## Historique des modifications

| Date | Modification |
|---|---|
| 2026-12-02 | Création de `APP_` : étape 1 (inbox → queue datée), étape 2 (queue → JSON avec NuExtract3 sur CPU). |
| 2026-12-02 | Identifiants séquentiels `C` + 11 chiffres ; rangement de `candidats/` et `quarantaine/` par date ; détection de doublons par hash retirée. |
| 2026-12-03 | Partie 2 : `consume_demandes.py` (demandes de poste JSON → `Storage/job_desc/<id>.json`, mise à jour du statut par id, archive et quarantaine par date). `USE_GRAMMAR` passé à `True` (valeur de `config.py`). |
| 2026-12-04 | Documentation des parties 1 et 2 (`extraction_cv.md`, `extraction_demande.md`) et déplacement du README dans `docs/`. |
| 2026-12-07 | Benchmark à 100 CV et 5 offres : le matching utilisera Granite R2 311M à la place de multilingual-e5-small (verdict dans `MATCHING.md` §6). |
| 2026-12-04 | Documentation de la partie 3 (matching) : conception, exemple pas à pas et résultats des tests (`docs/MATCHING.md`, §10). Aucun code de matching dans `APP_`. |
| 2026-12-08 | Partie 3 codée : `structurer_demandes.py`, `passages.py`, `matching.py`, `test_matching.py`. Exigences limitées à `must_have` / `nice_to_have`. Vérifiée sans modèle. |
| 2026-12-08 | Réorganisation : `src/main.py` (orchestrateur), `src/etapes/`, `src/commun/`, `tests/`. Nouvelle étape `vectorisation` ; le matching lit le stock de vecteurs. `config.py` pointe de nouveau sur `APP_/Storage`. Les anciens scripts sont remplacés par `python src/main.py …`. |
| 2026-12-08 | Corrections : 2 essais puis quarantaine après un arrêt brutal ; numérotation qui n'écrase jamais ; `.PDF` accepté et autres formats signalés ; une demande abîmée ne bloque plus les autres ; texte invisible ignoré ; commande `purge` ; **validation humaine des exigences retirée** ; journal réduit à des compteurs. |
| 2026-12-08 | Tout fichier non valide (CV ou offre) part en quarantaine ; doublons : clé nom + e-mail ou téléphone, le plus récent est gardé (`doublons/`) ; description des modules ajoutée à ce document. |
