# Extraction des CV : du PDF au JSON (partie 1)

> **Statut : implémenté** (`etapes/cv_reception.py`, `etapes/cv_extraction.py`, `commun/nuextract.py`, `commun/schemas.py`, dans `src/`).
>
> Les exemples ci-dessous ont été produits en **exécutant le vrai code sur un PDF fictif**, avec une exception importante :
> le modèle NuExtract n'a **pas** été lancé pour rédiger cette documentation. Le JSON de l'étape 5 est **écrit à la main**
> (même forme que la sortie attendue) ; une vraie sortie du modèle peut différer. Chaque sortie est marquée
> **[exécuté]** (produite par le code) ou **[écrit à la main]**.
>
> Voir aussi : [README](README.md) (vue d'ensemble), [extraction_demande.md](extraction_demande.md) (demandes de poste),
> [MATCHING.md](MATCHING.md) (suite : comparaison CV / demande).

## 1. Objectif

Transformer chaque **CV au format PDF** déposé dans un dossier en un **fichier JSON structuré** (identité, compétences,
langues, expériences, formations), avec les garanties suivantes :

- ordre d'arrivée respecté ;
- **un CV en erreur ne bloque jamais les suivants** (il part en quarantaine avec la raison) ;
- identifiant unique et lisible par CV (`C00000000001`), partagé par le JSON et le PDF ;
- tout en **local, sur CPU** : aucun CV ne quitte la machine.

## 2. Les idées clés, en simple

| Idée | En une phrase |
|---|---|
| **File d'attente** | Les PDF déposés sont d'abord rangés par date d'arrivée, puis traités un par un dans l'ordre. |
| **Gabarit (template)** | On décrit au modèle la forme du JSON voulu (quels champs, de quel type) ; il remplit ce gabarit avec les informations du CV. |
| **Modèle spécialisé** | NuExtract n'est pas un assistant de conversation : il est entraîné à remplir un gabarit à partir d'un texte. |
| **Grammaire** | Pendant que le modèle écrit, on lui interdit tout caractère qui ferait sortir de la forme JSON voulue : le résultat est toujours un JSON valide. |
| **Quarantaine** | Un CV illisible, trop long ou mal traité est mis de côté avec un fichier qui explique pourquoi. |

### Comment NuExtract fonctionne

```
PDF → texte brut (PyMuPDF)  ─┐
                              ├→ NuExtract (llama.cpp, CPU) → JSON rempli
Gabarit JSON (schemas.py)   ─┘
```

1. **Le texte du PDF** est lu directement dans le PDF (pas d'image, pas d'OCR).
2. Le **gabarit** et le texte sont donnés au modèle sous la forme attendue par son format de conversation.
3. Le modèle écrit le JSON **mot par mot** (en réalité *token* par *token*, un token étant un morceau de mot).
4. À chaque token, la **grammaire** ne laisse choisir que ce qui garde le JSON valide et conforme au gabarit.
5. Un champ introuvable vaut `null` ; une liste sans élément vaut `[]`.

**Types du gabarit utilisés** (voir [schemas.py](../src/commun/schemas.py)) :

| Type | Sens |
|---|---|
| `verbatim-string` | Texte **recopié tel quel** du CV (nom, poste, entreprise, diplôme…). |
| `string` | Texte que le modèle peut **reformuler ou déduire** (localisation, secteur, dates normalisées…). |
| `email` | Une adresse électronique. |
| `["en cours", "termine", "abandonne", "autre"]` | Choix parmi une liste fermée. |
| `[ ... ]` | Une liste d'éléments du même type. |

**Le modèle utilisé** : NuExtract3, au format **GGUF** quantifié `Q4_K_M` (les nombres du modèle sont stockés avec
moins de précision pour tenir dans la mémoire d'un CPU, compromis qualité/vitesse recommandé ; éviter `Q2_K`),
exécuté par `llama-cpp-python`. Il est téléchargé automatiquement au premier lancement.

## 3. Vue d'ensemble du traitement

```
 Storage/inbox/            cv_reception.py               Storage/queue/<date>/
 cv.pdf  ───────────────►  (PDF stables seulement)  ───► 152845_cv.pdf
                                                                │
                                                                ▼   cv_extraction.py (ordre alphabétique = ordre d'arrivée)
                                      texte du PDF ──► NuExtract + gabarit ──► JSON ──► contrôles
                                                                │                          │
                                                       (erreur) │                          │ (succès)
                                                                ▼                          ▼
                                       Storage/quarantaine/<date>/            Storage/candidats/<date>/
                                       152845_cv.pdf + .erreur.txt            C00000000001.pdf + .json
```

## 4. Exemple complet, étape par étape

> Le PDF est **fictif** (créé pour l'exemple). Les deux CV de l'exemple sont déposés ensemble : un CV avec du texte
> (`cv_sara_exemple.pdf`) et un PDF sans texte, comme un scan (`scan_sans_texte.pdf`).

### Étape 0 : le dépôt

On copie les deux PDF dans `Storage/inbox/`. Ils doivent rester **5 secondes sans être modifiés** (`STABILITE_S`),
sinon le script considère qu'ils sont encore en cours de copie et les ignore jusqu'au prochain passage.

> Les deux étapes se lancent avec `python src/main.py cv`. Les sorties ci-dessous ont été produites avant la
> réorganisation du code ; les messages des étapes n'ont pas changé (`main.py` ajoute un résumé à la fin).

### Étape 1 (`cv_reception.py`) : de l'inbox à la queue

**[exécuté]**
```
[inbox] cv_sara_exemple.pdf -> queue/2026-12-04/152845_cv_sara_exemple.pdf
[inbox] scan_sans_texte.pdf -> queue/2026-12-04/152845_scan_sans_texte.pdf
[inbox] 2 fichier(s) déplacé(s)
```

Chaque PDF est déplacé vers `queue/<date du jour>/` avec l'heure `HHMMSS` en préfixe. Les fichiers sont pris du plus ancien
au plus récent ; l'ordre alphabétique du préfixe correspond donc à l'ordre d'arrivée.

### Étape 2 (`cv_extraction.py`) : lire le texte du PDF

Le script liste `queue/*/*.pdf` par ordre alphabétique (date, puis heure). S'il n'y a rien, il s'arrête **sans charger le modèle**.
Sinon, il charge NuExtract **une seule fois**, puis traite chaque PDF. Le texte est lu page par page (`PAGES = "all"` par défaut).

**[exécuté]** : texte extrait de `cv_sara_exemple.pdf` (1 page, 793 caractères) :
```
Sara Exemple
Data Engineer
sara.exemple@mail.test | +212 600 000 000 | Casablanca
PROFIL
Data Engineer avec 4 ans d'expérience sur des pipelines de données.
EXPÉRIENCE
Data Engineer - Atlas Data (Services numériques)                      03/2022 - présent
Développement de pipelines batch en Python orchestrés par Airflow.
Traitement de 500 Go par jour avec PySpark.
Optimisation de requêtes SQL sur l'entrepôt de données.
Développeur BI - Nord Soft (Édition de logiciels)                      09/2020 - 02/2022
Création de tableaux de bord Power BI pour le suivi des ventes. Écriture de requêtes SQL.
FORMATION
Master en informatique - ENSIAS                                      2018 - 2020
COMPÉTENCES
Python, SQL, PySpark, Airflow, Docker
LANGUES
Français : courant | Anglais : bon niveau
```

Si le PDF ne contient **aucun texte** (PDF scanné), le traitement s'arrête ici pour ce CV (voir étape 8).

### Étape 3 : préparer la demande au modèle

Le script construit une demande avec :
- le **gabarit** (`SCHEMA_CV` converti en JSON, indenté),
- le **texte** du CV comme message de l'utilisateur,
- le format de conversation propre à NuExtract (récupéré dans le fichier du modèle).

Il compte ensuite les **tokens** de cette demande. Si `tokens du prompt + MAX_TOKENS (2048)` dépassent la fenêtre
du modèle (`N_CTX = 16384`), le CV part en quarantaine avec « Trop long ».

Début du gabarit transmis (extrait de `schemas.py`) :
```json
{
    "nom_complet": "verbatim-string",
    "email": "email",
    "telephone": "verbatim-string",
    "localisation": "string",
    "titre_poste": "string",
    "synthèse": "string",
    "competences": ["string"],
    "langues": [{"langue": "string", "niveau": "string"}],
    "experience": [{ "poste": "verbatim-string", "entreprise": "verbatim-string", "..." : "..." }],
    "formation": [{ "diplome": "verbatim-string", "etablissement": "verbatim-string", "..." : "..." }]
}
```

### Étape 4 : contraindre la sortie avec une grammaire (`USE_GRAMMAR = True`)

Le gabarit est traduit en **JSON Schema**, puis en grammaire. **[exécuté]** : extraits de la conversion.

```
email           : {"type": ["string", "null"]}
competences     : {"type": "array", "items": {"type": ["string", "null"]}}
langues         : {"type": "array", "items": {"type": "object",
                    "properties": {"langue": {"type": ["string","null"]}, "niveau": {"type": ["string","null"]}},
                    "required": ["langue", "niveau"], "additionalProperties": false}}
statut formation: {"enum": ["en cours", "termine", "abandonne", "autre", null]}
champs obligatoires (required) : nom_complet, email, telephone, localisation, titre_poste, synthèse,
                    competences, langues, experience, formation
```

Ce que cela garantit :
- le JSON est **toujours valide** et contient **toutes les clés** (une information absente donne `null`) ;
- `status_realisation` ne peut valoir que l'une des 4 valeurs, ou `null`.

Ce que cela **ne garantit pas** :
- la **justesse** des valeurs (le modèle peut se tromper) ;
- le **format des dates** : la grammaire accepte n'importe quelle chaîne ; « YYYY-MM » n'est qu'une consigne contenue dans le nom de la clé ;
- que `verbatim-string` soit réellement recopié mot pour mot : c'est une consigne donnée au modèle, pas une contrainte de la grammaire.

Sans grammaire (`USE_GRAMMAR = False`), c'est plus rapide sur certains CPU mais le JSON n'est plus garanti.

### Étape 5 : génération du JSON par le modèle

Le modèle génère avec une température basse (0,2, donc peu de hasard), jusqu'à `MAX_TOKENS` tokens.

**[écrit à la main]** : JSON attendu pour ce CV (la vraie sortie peut différer) :
```json
{
  "nom_complet": "Sara Exemple",
  "email": "sara.exemple@mail.test",
  "telephone": "+212 600 000 000",
  "localisation": "Casablanca",
  "titre_poste": "Data Engineer",
  "synthèse": "Data Engineer avec 4 ans d'expérience sur des pipelines de données.",
  "competences": ["Python", "SQL", "PySpark", "Airflow", "Docker"],
  "langues": [{"langue": "Français", "niveau": "courant"}, {"langue": "Anglais", "niveau": "bon niveau"}],
  "experience": [
    {"poste": "Data Engineer", "entreprise": "Atlas Data", "secteur_activite": "Services numériques",
     "date_debut_YYYY-MM": "2022-03", "date_fin_YYYY-MM_ou_present": "present",
     "synthèse": "Développement de pipelines batch en Python orchestrés par Airflow. Traitement de 500 Go par jour avec PySpark. Optimisation de requêtes SQL sur l'entrepôt de données.",
     "citation_poste": "pipelines batch en Python orchestrés par Airflow"},
    {"poste": "Développeur BI", "entreprise": "Nord Soft", "secteur_activite": "Édition de logiciels",
     "date_debut_YYYY-MM": "2020-09", "date_fin_YYYY-MM_ou_present": "2022-02",
     "synthèse": "Création de tableaux de bord Power BI pour le suivi des ventes. Écriture de requêtes SQL.",
     "citation_poste": "tableaux de bord Power BI"}
  ],
  "formation": [
    {"diplome": "Master en informatique", "etablissement": "ENSIAS",
     "date_debut_YYYY-MM": "2018", "date_fin_YYYY-MM_ou_present": "2020", "status_realisation": "termine"}
  ]
}
```

*(Dans le texte, la formation est datée « 2018 - 2020 » : sans mois, le modèle doit choisir comment l'écrire ;
c'est le genre de cas où la grammaire ne contrôle rien. Le JSON ci-dessus garde l'année seule.)*

### Étape 6 : contrôles sur la sortie

| Contrôle | Si échec |
|---|---|
| La génération s'est terminée normalement (et non coupée par `MAX_TOKENS`) | `Sortie coupée (max_tokens atteint) : JSON incomplet.` |
| Le texte renvoyé se lit comme du JSON (les balises ```` ``` ```` et un éventuel « json » sont retirés ; à défaut, on garde ce qui est entre la première `{` et la dernière `}`) | erreur `JSONDecodeError` |

**[exécuté]** : la lecture tolérante accepte aussi bien ```` ```json {"a": 1} ``` ```` que `Voici le résultat : {"a": 1} fin`.

### Étape 7 : attribution de l'identifiant et écriture (succès)

Seulement après un succès : le script lit le dernier numéro dans `Storage/compteur_id.txt`, l'incrémente, puis écrit le
JSON **en `.json.tmp`, puis le renomme** (on ne voit jamais un JSON à moitié écrit). Le PDF est ensuite déplacé et renommé avec le même identifiant.

**[exécuté]** (avec un faux modèle qui renvoie un JSON du même gabarit, très proche de celui de l'étape 5) :
```
[queue] 152845_cv_sara_exemple.pdf -> candidats/2026-12-04/C00000000001 | 0 tok entrée, 0 tok sortie, 0.0 s
```
*(Les compteurs de tokens et de temps sont à zéro parce que le modèle a été remplacé ; avec NuExtract, ils affichent les vraies valeurs.)*

### Étape 8 : le PDF sans texte part en quarantaine

**[exécuté]**
```
[queue] 152845_scan_sans_texte.pdf -> quarantaine/2026-12-04 (ValueError: Aucun texte extractible (PDF scanné ? un OCR est nécessaire).)
```

### Résultat final

**[exécuté]**
```
Storage/
├── candidats/2026-12-04/
│   ├── C00000000001.json
│   └── C00000000001.pdf
├── quarantaine/2026-12-04/
│   ├── 152845_scan_sans_texte.pdf
│   └── 152845_scan_sans_texte.pdf.erreur.txt   →  "ValueError: Aucun texte extractible (PDF scanné ? un OCR est nécessaire)."
└── compteur_id.txt                              →  1
```

L'identifiant n'est attribué **qu'en cas de succès** : un CV en échec n'est pas numéroté, donc il n'y a pas de trou dans la
numérotation. Pour retraiter un CV mis en quarantaine, on remet le PDF dans `Storage/inbox/` après avoir corrigé la cause.

## 5. Cas qui envoient un CV en quarantaine

| Cause | Message dans le `.erreur.txt` |
|---|---|
| PDF sans texte (scan, image) | `Aucun texte extractible (PDF scanné ? un OCR est nécessaire).` |
| CV trop long pour la fenêtre du modèle | `Trop long : N tokens de prompt + 2048 de sortie > contexte 16384.` |
| Génération coupée par `MAX_TOKENS` | `Sortie coupée (max_tokens atteint) : JSON incomplet.` |
| Réponse qui n'est pas du JSON lisible | `JSONDecodeError: …` |
| PDF corrompu, pages demandées inexistantes | message de PyMuPDF ou `Pages [..] hors limites (le PDF a N pages)` |
| Format autre que PDF (`.docx`, image…) | `Format non pris en charge : seuls les PDF sont traités.` |
| Fichier de 0 octet | `Fichier vide.` |
| Autre fichier renommé en `.pdf` | `Ce n'est pas un PDF (fichier renommé ou abîmé).` |
| PDF protégé | `PDF protégé par un mot de passe.` |
| Arrêt brutal pendant le traitement, 2 fois (`MAX_ESSAIS`) | `2 essais sans aboutir : arrêt brutal pendant le traitement (modèle ou mémoire).` |

Le texte invisible du PDF (blanc sur blanc, transparent, minuscule, recouvert) est **ignoré** avant l'extraction, avec un
message dans la console ; la couche OCR d'une page scannée est gardée (`src/commun/pdf.py`).

## 6. Paramètres (`config.py`)

| Paramètre | Valeur | Effet |
|---|---|---|
| `REPO_ID`, `FICHIER_MODELE` | `numind/NuExtract3-GGUF`, `NuExtract3-Q4_K_M.gguf` | Quel modèle télécharger. |
| `N_CTX` | 16384 | Fenêtre du modèle (texte + gabarit + réponse). Plus grand = plus de RAM. |
| `N_BATCH` | 512 | Taille des lots de lecture du prompt. |
| `N_GPU_LAYERS` | 0 | 0 = CPU uniquement. |
| `N_THREADS` | nombre de cœurs | Threads CPU utilisés. |
| `USE_GRAMMAR` | `True` | Force un JSON valide conforme au gabarit (peut être plus lent sur CPU). |
| `MAX_TOKENS` | 2048 | Taille maximale de la réponse. |
| `PAGES` | `"all"` | Pages lues : `"all"`, `"1-2"`, `"1,3,5-6"`. |
| `STABILITE_S` | 5 | Délai sans modification avant qu'un fichier de l'inbox soit pris. |

## 7. Limites et points d'attention

- **Pas d'OCR** : un PDF scanné est mis en quarantaine.
- **Qualité non mesurée avec NuExtract dans `APP_`** : l'étape 5 de cette documentation est écrite à la main. Un essai
  précédent dans l'ancien dossier `APP/` avait échoué avec l'erreur `llama_decode returned -3` (cause non diagnostiquée) ;
  un harnais d'évaluation existe dans `APP/eval/` (`run_eval.py`, CV de référence dans `APP/eval/gold/`).
- **Ordre de lecture des CV à plusieurs colonnes** : le texte brut d'un PDF peut mélanger les colonnes (par exemple des
  dates qui apparaissent avant les titres auxquels elles appartiennent) : le texte d'un CV de test fourni en conversation
  présentait ce défaut. Le modèle peut alors associer de mauvaises dates à de mauvaises expériences.
- **Dates et valeurs libres** : seules les valeurs de choix fermé (`status_realisation`) sont contraintes ; le reste est
  du texte libre (voir étape 4).
- **Doublons** : même nom et même e-mail ou téléphone → le plus récent est gardé, l'ancien va dans `Storage/doublons/`.
- **Une seule instance à la fois** : le compteur d'identifiants n'est pas protégé contre deux exécutions simultanées.
  `main.py` pose un verrou. Un compteur vide ou perdu ne fait plus écraser de fichiers.
- **Pas de planification installée** : `python src/main.py cv` se lance à la main.

## 8. Fichiers du code

| Fichier | Rôle |
|---|---|
| [main.py](../src/main.py) | Orchestrateur : enchaîne les étapes (`python src/main.py cv`). |
| [cv_reception.py](../src/etapes/cv_reception.py) | Étape 1 : inbox → `queue/<date>/`. |
| [cv_extraction.py](../src/etapes/cv_extraction.py) | Étape 2 : lit la queue, appelle le modèle, attribue l'identifiant, range en `candidats/` ou `quarantaine/`. |
| [pdf.py](../src/commun/pdf.py) | Lecture du texte du PDF (PyMuPDF), sans le texte invisible. |
| [nuextract.py](../src/commun/nuextract.py) | Chargement du modèle, conversion du gabarit en grammaire, génération. |
| [schemas.py](../src/commun/schemas.py) | `SCHEMA_CV` : le gabarit du JSON produit. |
| [config.py](../src/config.py) | Chemins et paramètres. |
