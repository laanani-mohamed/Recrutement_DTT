# Matching CV / demande de poste : conception et exemple

> **Statut : conception validée par des tests, pas encore implémentée.**
> Rien dans ce document n'est du code existant dans `APP_` (les parties 1 et 2 sont décrites dans le [README](README.md), [extraction_cv.md](extraction_cv.md) et [extraction_demande.md](extraction_demande.md)).
> Les **chiffres de l'exemple de la section 5 sont illustratifs** (inventés pour expliquer le calcul). Les chiffres de la section 6 viennent des tests réalisés dans les notebooks.

## 1. Objectif

Pour chaque demande de poste **ouverte** (`Storage/job_desc/<id>.json`), trouver parmi tous les CV traités (`Storage/candidats/`) les environ **15 meilleurs**, avec pour chacun :

- un **score de 0 à 100** ;
- un **statut par exigence** (*satisfait*, *partiel*, *absent*) ;
- une **preuve** : l'extrait exact du CV qui justifie le statut.

Contraintes du projet : tout en **local**, sur **CPU**, léger en ressources, explicable (on doit pouvoir dire pourquoi un candidat est classé ainsi).

## 2. Les idées clés, en simple

| Idée | En une phrase |
|---|---|
| **Embedding (vecteur)** | Un modèle transforme un texte en une liste de nombres qui représente son *sens* : deux textes qui veulent dire la même chose ont des listes proches, même avec des mots différents. |
| **Passage** | Un CV est découpé en morceaux (une expérience, une formation, une liste de compétences…). Chaque passage a son vecteur. |
| **Similarité cosinus** | Mesure de ressemblance entre deux vecteurs (angle entre deux flèches) : proche de 1 = même sens, proche de 0 = aucun rapport. |
| **Type de passage** | Une preuve dans une **expérience** (« j'ai utilisé Airflow pour… ») vaut plus qu'un mot dans une **liste de compétences**. |
| **Décision relative** | On ne juge pas un score isolé : on regarde où se situe le CV **par rapport aux autres CV** pour la même exigence (z-score). |

### Comment un modèle d'embeddings fonctionne

```
Texte  →  morceaux de mots (tokens)  →  réseau de neurones  →  liste de nombres
                                          lit les mots avec      (384, 768 ou 1024 nombres
                                          leur contexte           selon le modèle)
```

- Il a appris sur des millions de paires de textes qui se correspondent, en rapprochant leurs vecteurs et en éloignant ceux sans rapport.
- L'exigence et le passage du CV sont transformés **séparément** : le modèle ne les lit jamais ensemble. C'est ce qui permet de calculer le vecteur d'un CV **une seule fois** et de le réutiliser pour toutes les demandes. En contrepartie, il est moins fin qu'un modèle qui lirait les deux textes côte à côte.
- Plus le modèle est gros (plus de nombres, plus de couches), plus il est précis en général, mais plus il est lent et lourd en RAM.

### Ce que ces modèles ne savent pas faire

1. **Comparer des chiffres** : « 1 an de Python » et « 8 ans de Python » ont presque le même vecteur.
2. **Distinguer « démontré » de « listé »** : mesuré à 61–71 % de réussite aux tests (50 % = hasard). D'où la règle par type de passage.
3. **Vérifier un nom précis** : un passage sur « data et machine learning » ressemble à l'exigence « Python » sans contenir le mot Python. D'où la vérification par mots-clés.
4. **Comprendre une négation** : « pas d'expérience en cloud » ressemble au mot « cloud ».

## 3. Vue d'ensemble du traitement

```
Demande (job_desc)                       CV (candidats)
      │                                       │
      ▼                                       ▼
 1. Exigences                           2. Assainissement (retrait nom, email, tél., lieu)
 (indispensable / souhaitable)          3. Découpage en passages typés
      │                                  4. Vecteurs (calculés une seule fois par CV)
      │                                       │
      └──────────────┬────────────────────────┘
                     ▼
        5. Similarité exigence × passage
        6. Meilleur passage « démontré » et meilleur « listé » par exigence
        7. Situer le CV parmi les autres (z-score par exigence)
        8. Statut par exigence + 8 bis. vérification par mots-clés
        9. Score (Python, formule du scoring actuel)
       10. Classement, top ~15, écriture du dossier matching/<id_demande>/
```

- Les étapes 2 à 4 sont faites **une fois par CV** ; les étapes 1 et 5 à 10 sont rapides, donc une nouvelle demande se traite presque instantanément.
- L'étape 1 est faite **une fois par demande** (la description ne change jamais).

## 4. Règles de décision proposées

| Règle | Détail |
|---|---|
| **Signal « démontré »** | Meilleure similarité parmi les passages de type **expérience** et **formation**. |
| **Signal « listé »** | Meilleure similarité parmi les passages de type **compétence**. |
| **Profil exclu** | Le passage « profil » (titre + synthèse) est un résumé, pas une preuve : il n'est jamais retenu comme preuve. |
| **Z-score par exigence** | Chaque signal est centré et réduit sur l'ensemble des CV pour la même exigence (on compare les candidats entre eux, pas à un seuil absolu). |
| **Statut** | **satisfait** si le signal démontré ≥ t1 ; **partiel** si le signal démontré ou listé ≥ t2 ; sinon **absent**. |
| **Vérification par mots-clés** | Si l'exigence nomme un outil (dbt, Airflow, Spark…), le mot doit apparaître dans le CV (ou être contenu dans un mot du CV : « spark » dans « PySpark ») ; sinon le statut est abaissé à *absent*. |
| **Score** | Formule du scoring actuel : poids de catégorie indispensable 3 / souhaitable 1 ; poids de statut satisfait 1 / partiel 0,5 / absent 0 ; score = 100 × Σ(poids × statut) / Σ poids. |
| **Sélection** | Les ~15 meilleurs au-dessus d'un score minimum (moins de 15 si peu passent le seuil). |

Les seuils **t1 et t2** ne sont pas fixés : ils seront calibrés sur des CV annotés (étape 3.3). Les valeurs de l'exemple (t1 = 1,0 ; t2 = 0,5) sont arbitraires.

## 5. Exemple complet, étape par étape

> Candidat, offre et autres CV **fictifs** ; similarités **illustratives**.

### Étape 0 : les deux entrées

La demande, `Storage/job_desc/DEM-2026-017.json` (produite par `consume_demandes.py`) :

```json
{
  "id": "DEM-2026-017",
  "poste": "Data Engineer",
  "description": "Nous recherchons un Data Engineer. Profil : Bac+5 en informatique ou data. Maîtrise de Python et SQL. Expérience avec Apache Spark pour le traitement de gros volumes. Orchestration avec Airflow. La connaissance de dbt est un plus.",
  "statut": "ouvert",
  "date_reception": "2026-12-04T09:12:03",
  "date_statut": "2026-12-04T09:12:03"
}
```

Le CV, `Storage/candidats/2026-12-04/C00000000012.json` (produit par NuExtract) :

```json
{
  "nom_complet": "Sara Exemple",
  "email": "sara.exemple@mail.test",
  "telephone": "+212600000000",
  "localisation": "Casablanca",
  "titre_poste": "Data Engineer",
  "synthèse": "Data Engineer avec 4 ans d'expérience sur des pipelines de données.",
  "competences": ["Python", "SQL", "PySpark", "Airflow", "Docker"],
  "langues": [{"langue": "Français", "niveau": "Courant"}, {"langue": "Anglais", "niveau": "Bon niveau"}],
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
     "date_debut_YYYY-MM": "2018-09", "date_fin_YYYY-MM_ou_present": "2020-07", "status_realisation": "termine"}
  ]
}
```

### Étape 1 : transformer la description en exigences (une seule fois par demande)

Un modèle lit la description et en tire des phrases courtes, rangées en *indispensable* ou *souhaitable*. Résultat dans `Storage/job_spec/DEM-2026-017.json` (fichier modifiable à la main) :

| id | Catégorie | Exigence |
|---|---|---|
| m1 | indispensable | Bac+5 en informatique ou data |
| m2 | indispensable | Maîtrise de Python et SQL |
| m3 | indispensable | Expérience avec Apache Spark pour le traitement de gros volumes |
| m4 | indispensable | Orchestration avec Airflow |
| n1 | souhaitable | Connaissance de dbt |

### Étape 2 : assainir le CV

On retire ce qui ne sert pas au matching ou peut biaiser : **nom, email, téléphone, localisation**. On enlève aussi les caractères invisibles et les balises (anti-injection de prompt). Il reste : titre, synthèse, compétences, langues, expériences, formations.

### Étape 3 : découper le CV en passages (variante B)

| # | Type | Texte |
|---|---|---|
| P1 | profil | Data Engineer — Data Engineer avec 4 ans d'expérience sur des pipelines de données. |
| P2 | expérience | Data Engineer — Atlas Data — Développement de pipelines batch en Python orchestrés par Airflow. Traitement de 500 Go par jour avec PySpark. |
| P3 | expérience | Data Engineer — Atlas Data — Optimisation de requêtes SQL sur l'entrepôt de données. |
| P4 | expérience | Développeur BI — Nord Soft — Création de tableaux de bord Power BI pour le suivi des ventes. Écriture de requêtes SQL. |
| P5 | compétence | Compétences : Python, SQL, PySpark, Airflow, Docker |
| P6 | formation | Master en informatique — ENSIAS |

L'expérience d'Atlas Data a 3 phrases : elle devient deux passages (2 phrases, puis 1). Chaque passage garde « poste — entreprise » en tête pour conserver le contexte. Les dates n'entrent pas dans le texte.

### Étape 4 : calculer les vecteurs (une seule fois par CV)

Avec multilingual-e5-small, chaque passage et chaque exigence devient une liste de **384 nombres**. Ce modèle demande un préfixe : `query: ` devant les exigences, `passage: ` devant les passages. Les vecteurs du CV sont sauvegardés (par exemple `C00000000012.npy`) : les demandes suivantes ne les recalculent pas.

### Étape 5 : similarité entre chaque exigence et chaque passage

| Passage | m1 diplôme | m2 Python/SQL | m3 Spark | m4 Airflow | n1 dbt |
|---|---|---|---|---|---|
| P1 profil | 0,80 | 0,83 | 0,82 | 0,81 | 0,79 |
| P2 expérience | 0,79 | 0,88 | **0,90** | **0,91** | 0,80 |
| P3 expérience | 0,78 | 0,86 | 0,83 | 0,80 | 0,80 |
| P4 expérience | 0,78 | 0,84 | 0,81 | 0,79 | **0,81** |
| P5 compétence | 0,79 | 0,87 | 0,85 | 0,84 | 0,82 |
| P6 formation | **0,89** | 0,80 | 0,79 | 0,78 | 0,78 |

Les valeurs sont dans la plage étroite typique d'e5-small, où même un texte sans rapport obtient environ 0,78.

### Étape 6 : meilleur passage « démontré » par exigence

« Démontré » = meilleur passage parmi **expérience et formation**. Le profil est exclu ; les compétences listées sont suivies à part.

| Exigence | Meilleur passage démontré | Similarité D |
|---|---|---|
| m1 | P6 (formation) | 0,89 |
| m2 | P2 | 0,88 |
| m3 | P2 | 0,90 |
| m4 | P2 | 0,91 |
| n1 | P4 | 0,81 |

### Étape 7 : situer le CV parmi les autres (décision relative)

On compare aux autres CV déjà évalués pour la même exigence (z-score = nombre d'écarts-types au-dessus de la moyenne). Pool illustratif de 5 CV :

| Exigence | D du candidat | Moyenne du pool | Écart-type | **z** |
|---|---|---|---|---|
| m1 | 0,89 | 0,864 | 0,024 | **+1,08** |
| m2 | 0,88 | 0,848 | 0,028 | **+1,15** |
| m3 | 0,90 | 0,846 | 0,044 | **+1,24** |
| m4 | 0,91 | 0,828 | 0,050 | **+1,65** |
| n1 | 0,81 | 0,804 | 0,010 | **+0,59** |

### Étape 8 : attribuer un statut (t1 = 1,0 ; t2 = 0,5)

| Exigence | z | Statut | Preuve retenue |
|---|---|---|---|
| m1 | +1,08 | satisfait | « Master en informatique — ENSIAS » |
| m2 | +1,15 | satisfait | « …pipelines batch en Python… » |
| m3 | +1,24 | satisfait | « …avec PySpark » |
| m4 | +1,65 | satisfait | « …orchestrés par Airflow » |
| n1 | +0,59 | partiel | « …tableaux de bord Power BI… » |

**Étape 8 bis : vérification par mots-clés.** La similarité a donné *partiel* pour dbt parce qu'un passage de BI ressemble au thème. On vérifie que le nom de l'outil apparaît dans le CV :
- Python, SQL, Spark (dans « PySpark »), Airflow : trouvés, rien ne change ;
- **dbt : introuvable dans tout le texte → corrigé en `absent`.**

C'est la raison pour laquelle la similarité seule ne suffit pas.

### Étape 9 : calculer le score

```
indispensables : 4 exigences × poids 3 × statut 1,0 = 12
souhaitable    : dbt absent → 1 × 0 = 0
total possible : 4×3 + 1 = 13
score = 100 × 12 / 13 = 92,3
```

Points forts : les 4 exigences satisfaites. Lacune : dbt.

### Étape 10 : classer et écrire les résultats

Le même calcul est fait pour les autres CV de la demande (scores illustratifs : 92,3 ; 69,2 ; 46,2 ; 30,8 ; 0). On garde les ~15 meilleurs au-dessus d'un score minimum, ici les 5.

```
Storage/matching/DEM-2026-017/
├── C00000000012.pdf          copie du PDF
├── C00000000012.json         copie enrichie du JSON (l'original reste inchangé)
└── _resume.json              classement, paramètres, liste des CV déjà évalués
```

Début de `C00000000012.json` :

```json
{
  "id_demande": "DEM-2026-017",
  "...": "tous les champs du CV d'origine",
  "matching": {
    "score": 92.3,
    "rang": 1,
    "verdicts": [
      {"exigence": "Orchestration avec Airflow", "categorie": "must_have", "statut": "satisfait",
       "preuve": "Développement de pipelines batch en Python orchestrés par Airflow.", "source": "experience"},
      {"exigence": "Connaissance de dbt", "categorie": "nice_to_have", "statut": "absent",
       "preuve": "", "source": "aucun"}
    ]
  }
}
```

`_resume.json` contient le classement, le modèle et sa version, les seuils utilisés, et la liste des CV déjà évalués, pour ne traiter que les nouveaux au prochain passage.

## 6. Choix du modèle : ce que les tests ont montré

Trois modèles ont été comparés, sur CPU, sur **5 CV** (3 réels, 2 fictifs hors domaine finance/RH) face à **une offre réelle** (Data Scientist / IA / ML, Capgemini, en anglais), avec deux découpages :

- **A** : une expérience = un passage, compétences une par une ;
- **B** : expériences coupées en groupes de 2 phrases, compétences en une seule liste.

**Coût** (variante B, secondes par CV en moyenne ; machine et CV de l'essai) :

| Modèle | s / CV | RAM pic | Pour 100 CV |
|---|---|---|---|
| multilingual-e5-small | **1,6** | 1,2 Go | ≈ 3 min |
| bge-m3 | 16,4 | 2,4 Go | ≈ 27 min |
| gte-multilingual-base | 37,0 | 1,3 Go | ≈ 1 h |

(En variante A : e5-small 3,4 s ; bge-m3 34,8 s ; gte 88,7 s, jusqu'à 226 s pour un CV.) Le découpage B divise le temps par 2 à 2,4.

**Qualité** (variante B ; part des comparaisons correctes, 50 % = hasard) :

| Question | e5-small | gte | bge-m3 |
|---|---|---|---|
| Présent ou absent ? (seuil fixe) | 65 % | 91 % | 79 % |
| Présent ou absent ? (relatif aux autres CV) | 84 % | 83 % | 85 % |
| Démontré ou non ? (relatif) | 81 % | 79 % | 82 % |
| Satisfait ou seulement partiel ? (relatif) | 70 % | 64 % | 66 % |

**Constats :**
- Les trois modèles placent les CV data devant la finance et les RH, dans les deux variantes (6 comparaisons sur 6).
- Avec une décision **relative**, les trois se valent (écarts de l'ordre de 0,01, non significatifs sur 5 CV). Avec un **seuil fixe**, e5-small est nettement moins bon : ses similarités sont toutes entre 0,76 et 0,87, même pour un texte sans rapport.
- Aucun modèle ne sépare bien *satisfait* de *partiel* (61 à 71 %).
- Le passage de type « profil » obtient parfois le meilleur score alors que c'est un résumé : il faut l'exclure des preuves.

**Choix : multilingual-e5-small avec le découpage B**, parce que la qualité est équivalente en décision relative pour un coût 10 à 25 fois plus faible. Il est conditionné à : décisions relatives, statut par type de passage, profil exclu, mots-clés pour les outils nommés, filtres éliminatoires pour les cas où la marge d'e5-small est faible (la finance est à 0,015 du CV data le plus faible en variante B). **bge-m3** reste une réserve possible comme second étage sur les CV présélectionnés. **gte** (trop lent) et **CareerBERT** (classe un comptable en tête dans un test) sont écartés.

## 7. Limites et suite

- **5 CV, une seule offre, une exécution par modèle** : les écarts de 0,01 à 0,03 entre modèles ne sont pas significatifs.
- **Statuts de référence annotés par l'assistant** d'après le texte des CV : à relire par un recruteur.
- **CV extraits à la main** (pas par NuExtract) pour le test ; le schéma `APP_` n'a pas de champ « certifications ».
- Les découpages A et B changent deux choses à la fois : on ne sait pas laquelle explique les écarts.
- Les seuils t1 et t2, la vérification par mots-clés et la structuration des exigences (étape 1) ne sont **pas encore testés**.

Étapes prévues :

| Étape | Contenu |
|---|---|
| 3.0 | Adapter assainissement, contrats et score aux champs du JSON de `APP_`. |
| 3.1 | Structurer la description d'une demande en exigences (une fois par demande). |
| 3.2 | Présélection par e5-small (découpage B), statuts, score, dossier `matching/`. |
| 3.3 | Évaluer sur des CV annotés par un recruteur ; calibrer t1 et t2 ; décider si un second étage (modèle plus fin ou LLM sur les cas douteux) est nécessaire. |

## 8. Notebooks et données de test

| Fichier (dans `notebook/`) | Rôle |
|---|---|
| `Matching_embeddings_CPU.ipynb` | Premier banc d'essai : bge-m3, gte, CareerBERT, e5-small, mots-clés (BM25). Temps de chargement, temps par CV, RAM. |
| `Matching_cas_reel_CPU.ipynb` | Cas réel : 3 CV réels + 2 CV fictifs, une offre réelle, variantes A et B, AUC, précision par statut (section « 6 bis »). |
| `donnees_test_reel/` | Données du cas réel : CV (sans nom, email, téléphone), `demande.json`, `attendu.json`. **Ignoré par git** : CV de tiers. |
