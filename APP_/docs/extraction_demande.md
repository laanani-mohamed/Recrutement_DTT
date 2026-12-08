# Extraction des demandes de poste : du fichier JSON à `job_desc` (partie 2)

> **Statut : implémenté** (`src/etapes/demande_reception.py`).
>
> Les exemples ci-dessous ont été produits en **exécutant le vrai code sur des fichiers fictifs** : toutes les sorties
> de ce document sont marquées **[exécuté]**. Ici, **aucun modèle d'IA n'intervient** : c'est de la lecture, de la
> validation et de la mise à jour de fichiers. La transformation de la description en exigences est une étape
> **ultérieure** (étape 3.1 du [matching](MATCHING.md), module `etapes/demande_exigences.py`).
>
> Voir aussi : [README](README.md) (vue d'ensemble), [extraction_cv.md](extraction_cv.md) (CV),
> [MATCHING.md](MATCHING.md) (suite : comparaison CV / demande).

## 1. Objectif

Recevoir les **demandes de poste** (une offre à pourvoir : un identifiant, un poste, une description, un statut) sous forme
de fichiers JSON, et tenir à jour, **pour chaque demande, un fichier qui donne son état courant**
dans `Storage/job_desc/`. Ces fichiers sont la matière première du futur matching avec les CV.

## 2. Les idées clés, en simple

| Idée | En une phrase |
|---|---|
| **L'identifiant fait foi** | Une demande est reconnue **uniquement par son `id`** : mêmes `id` = même demande, quel que soit le reste. |
| **La description est figée** | Une fois reçue, la description n'est **jamais réécrite**, même si un nouveau fichier en contient une autre. |
| **Seul le statut évolue** | Si l'`id` existe déjà et que le statut est différent, on met à jour le statut et la date du changement. |
| **Statut contrôlé** | Deux valeurs seulement : `ouvert` et `cloture`. Les variantes d'écriture sont reconnues ; le reste est une erreur. |
| **État courant, sans historique** | Un seul fichier par demande, qui reflète la situation actuelle. Les changements passés ne sont pas conservés. |
| **Rien ne bloque rien** | Une demande invalide n'empêche pas de traiter les autres du même fichier. |

## 3. Les entrées et les sorties

### Entrée : un fichier `.json` déposé dans `Storage/demandes/`

Tout autre type de fichier part dans `demandes_quarantaine/` avec la raison (les fichiers cachés ou temporaires sont
laissés en place).

Un objet **ou** une liste d'objets, avec 4 champs :

```json
{ "id": "DEM-2026-017", "poste": "Data Engineer", "description": "…texte de l'offre…", "statut": "ouvert" }
```

| Champ | Règle |
|---|---|
| `id` | Libre (texte ou nombre). Les espaces autour sont retirés. Rien d'autre n'est imposé. |
| `poste` | Texte non vide. |
| `description` | Texte non vide, **sans taille maximale**. |
| `statut` | `ouvert` ou `cloture`. Acceptés : `Ouvert`, `ouverte`, `Clôturé`, `Clôturée`, `cloturer`… (accents et majuscules ignorés ; tout ce qui commence par « ouvert » ou « clotur »). |

### Sortie : `Storage/job_desc/<id>.json`

```json
{
  "id": "DEM-2026-017",
  "poste": "Data Engineer",
  "description": "…",
  "statut": "cloture",
  "date_reception": "2026-12-04T15:28:20",
  "date_statut": "2026-12-04T15:28:22"
}
```

- `date_reception` : première réception de la demande, **jamais modifiée**.
- `date_statut` : date du dernier changement de statut ; égale à `date_reception` à la création.
- Le nom du fichier est l'`id` dont les caractères non sûrs sont remplacés par `_` (`DEM/2026/018` → `DEM_2026_018.json`).

## 4. Les règles (la comparaison se fait sur l'`id` seul)

| Situation | Action |
|---|---|
| `id` inconnu | La demande est **créée** (`date_reception` = `date_statut` = maintenant). |
| `id` connu, **même statut** | **Rien** : `description` et `poste` du fichier reçu sont ignorés. |
| `id` connu, **statut différent** | `statut` et `date_statut` mis à jour ; le reste est inchangé. |

## 5. Vue d'ensemble du traitement

```
 Storage/demandes/          demande_reception.py               Storage/job_desc/<id>.json
 fichier.json  ──────────►  1. lire le fichier (objet ou liste)  ──►  créée / statut mis à jour / inchangée
 (stable depuis > 5 s)      2. valider chaque élément
                            3. appliquer chaque élément valide
                            4. ranger le fichier :
                               ├─ aucune erreur ─► Storage/demandes_archive/<date>/
                               └─ ≥ 1 erreur ───► Storage/demandes_quarantaine/<date>/  (+ .erreur.txt)
```

## 6. Exemple complet, étape par étape

> Les fichiers sont **fictifs**. Les trois passages ci-dessous sont exécutés l'un après l'autre sur le même dossier.

### Passage 1 : un fichier de trois demandes (une créée, une avec un id à caractères spéciaux, une invalide)

Fichier `demandes_2026-12-04.json` déposé dans `Storage/demandes/` :
```json
[
  { "id": "DEM-2026-017", "poste": "Data Engineer", "statut": "Ouvert",
    "description": "Nous recherchons un Data Engineer. Profil : Bac+5 en informatique ou data. Maîtrise de Python et SQL. Expérience avec Apache Spark pour le traitement de gros volumes. Orchestration avec Airflow. La connaissance de dbt est un plus." },
  { "id": "DEM/2026/018", "poste": "Chargé de recrutement", "statut": "ouverte",
    "description": "Pilotage du recrutement de profils techniques, sourcing, entretiens de présélection." },
  { "id": "DEM-2026-019", "poste": "Comptable", "statut": "fini", "description": "" }
]
```

Commande : `python src/main.py demandes`. Elle enchaîne la réception (décrite ici, sans modèle) puis la préparation
des exigences (NuExtract). Les sorties ci-dessous datent d'avant la réorganisation ; les messages de réception n'ont pas changé.

**[exécuté]**
```
[demandes] DEM-2026-017 : créée (ouvert)
[demandes] DEM/2026/018 : créée (ouvert)
[demandes] demandes_2026-12-04.json -> demandes_quarantaine/2026-12-04 (1 erreur(s))
```

Ce qui s'est passé :
1. **Élément 1** : `id` inconnu, statut « Ouvert » normalisé en `ouvert` → `job_desc/DEM-2026-017.json` créé.
2. **Élément 2** : `id` inconnu, statut « ouverte » normalisé en `ouvert` ; l'`id` contient des `/`, donc le fichier s'appelle `DEM_2026_018.json`.
3. **Élément 3** : description vide **et** statut `fini` (inconnu) → erreur ; cette demande n'est pas créée.
4. Le fichier contient une erreur : il est déplacé en **quarantaine** (les éléments 1 et 2, valides, **ont quand même été appliqués**).

**[exécuté]** contenu de `demandes_quarantaine/2026-12-04/…demandes_2026-12-04.json.erreur.txt` :
```
élément 3 : description manquante ou vide; statut inconnu ('fini' : attendu ouvert ou cloture)
```

Pour corriger, on redépose **seulement** l'élément corrigé : relancer les éléments déjà appliqués est sans effet (voir passage 3).

### Passage 2 : un nouveau fichier avec le même `id`, un autre statut et une autre description

Fichier `maj_statut.json` déposé deux secondes plus tard :
```json
{ "id": "DEM-2026-017", "poste": "Data Engineer (texte modifié)", "statut": "Clôturée",
  "description": "Autre texte, qui doit être ignoré." }
```

**[exécuté]**
```
[demandes] DEM-2026-017 : statut ouvert -> cloture
[demandes] maj_statut.json -> demandes_archive/2026-12-04
```

Seul le statut a changé. Le poste (« Data Engineer (texte modifié) ») et la description (« Autre texte… ») du fichier reçu ont été **ignorés**.

### Passage 3 : renvoi d'un fichier sans changement

Fichier `renvoi.json` avec le même `id` et le même statut (`cloture`) :

**[exécuté]**
```
[demandes] DEM-2026-017 : inchangée
[demandes] renvoi.json -> demandes_archive/2026-12-04
```

Rien n'est modifié : renvoyer un fichier est toujours sans danger.

### Résultat final

**[exécuté]** `Storage/job_desc/DEM-2026-017.json` :
```json
{
  "id": "DEM-2026-017",
  "poste": "Data Engineer",
  "description": "Nous recherchons un Data Engineer. Profil : Bac+5 en informatique ou data. Maîtrise de Python et SQL. Expérience avec Apache Spark pour le traitement de gros volumes. Orchestration avec Airflow. La connaissance de dbt est un plus.",
  "statut": "cloture",
  "date_reception": "2026-12-04T15:28:20",
  "date_statut": "2026-12-04T15:28:22"
}
```

On y lit que la demande a été reçue à 15:28:20, que son statut a changé à 15:28:22, et que le poste et la description sont ceux
de la **première** réception.

**[exécuté]** arborescence obtenue :
```
Storage/
├── job_desc/
│   ├── DEM-2026-017.json
│   └── DEM_2026_018.json
├── demandes_archive/2026-12-04/
│   ├── 152822_maj_statut.json
│   └── 152822_renvoi.json
└── demandes_quarantaine/2026-12-04/
    ├── 152820_demandes_2026-12-04.json
    └── 152820_demandes_2026-12-04.json.erreur.txt
```

Le préfixe `HHMMSS` est l'heure du rangement ; les fichiers source ne sont **jamais supprimés**.

## 7. Cas qui produisent une erreur

| Cause | Message dans le `.erreur.txt` |
|---|---|
| JSON illisible | `fichier illisible : JSONDecodeError: …` |
| Liste vide | `aucune demande dans le fichier` |
| Élément qui n'est pas un objet | `élément N : ce n'est pas un objet JSON` |
| `id` absent ou vide | `élément N : id manquant` |
| `description` ou `poste` absent ou vide | `élément N : description manquante ou vide` / `poste manquant ou vide` |
| Statut autre que `ouvert` / `cloture` | `élément N : statut inconnu ('fini' : attendu ouvert ou cloture)` |
| Deux `id` différents qui donnent le même nom de fichier (`DEM/2026/018` et `DEM_2026_018`) | `élément N (id …) : ValueError: nom de fichier DEM_2026_018.json déjà utilisé par l'id 'DEM/2026/018'` |

Plusieurs erreurs sur un même élément sont réunies sur une ligne (voir le passage 1).

## 8. Comment ces fichiers servent ensuite

- Le **statut** décidera quelles demandes sont traitées par le matching : seules les demandes `ouvert` seront
  comparées aux CV (`etapes/matching.py`).
- La **description** est transformée **une seule fois** en liste d'exigences (indispensables / souhaitables) :
  étape 1 de l'[exemple de matching](MATCHING.md#étape-1--transformer-la-description-en-exigences-une-seule-fois-par-demande).
  Comme la description ne change jamais, ce calcul n'aura jamais à être refait.

## 9. Limites et points d'attention

- **Pas d'historique** : seul le dernier statut est conservé.
- **La description n'est pas comparée** : un fichier reçu avec une description différente pour un `id` connu est
  silencieusement ignoré (aucun avertissement). C'est voulu (la description « ne peut pas être modifiée »), mais cela
  signifie qu'une correction de texte ne sera jamais prise en compte.
- **Le poste est lui aussi figé** : comme la description, il n'est écrit qu'à la création.
- **Un fichier partiellement invalide est mis en quarantaine alors que ses éléments valides ont été appliqués** : bien lire
  le `.erreur.txt` avant de redéposer.
- **Un `id` est sensible à la casse** après suppression des espaces autour (`DEM-1` et `dem-1` sont deux demandes ; sur un
  disque insensible à la casse, le second serait refusé pour collision de nom de fichier).
- **Pas de planification** : le script se lance à la main.
- **Si deux fichiers concernent le même `id`**, le plus récent (date de modification) est appliqué en dernier.

## 10. Fichiers du code

| Fichier | Rôle |
|---|---|
| [demande_reception.py](../src/etapes/demande_reception.py) | Lecture, validation, mise à jour de `job_desc`, rangement des fichiers sources. |
| [config.py](../src/config.py) | Chemins (`DEMANDES`, `DEMANDES_ARCHIVE`, `DEMANDES_QUARANTAINE`, `JOB_DESC`) et délai de stabilité (`STABILITE_S`). |
| [fichiers.py](../src/commun/fichiers.py) | Fournit `est_stable()`, utilisée pour ignorer les fichiers encore en cours de copie. |
