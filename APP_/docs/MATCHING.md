# Matching CV / demande de poste : conception et exemple

> **Statut : implémentée dans `APP_` (§9), vérifiée avec de faux modèles, pas encore lancée avec les vrais.**
> (Les parties 1 et 2 sont décrites dans le [README](README.md), [extraction_cv.md](extraction_cv.md) et [extraction_demande.md](extraction_demande.md)).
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
| **Sélection** | Au plus 15 CV, parmi ceux dont le score est strictement positif. |

Les seuils **t1 et t2** ne sont pas calibrés (étape 3.3). `config.py` contient les valeurs de l'exemple (t1 = 1,0 ; t2 = 0,5), qui sont arbitraires et **provisoires**.

## 5. Exemple complet, étape par étape

> Candidat, offre et autres CV **fictifs** ; similarités **illustratives**.

### Étape 0 : les deux entrées

La demande, `Storage/job_desc/DEM-2026-017.json` (produite par `demande_reception.py`) :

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

NuExtract3 lit la description et en tire des phrases courtes, rangées en *indispensable* (`must_have`) ou *souhaitable* (`nice_to_have`). Résultat dans `Storage/job_spec/DEM-2026-017.json` (utilisé sans validation) :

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

Avec le modèle retenu (Granite R2 311M multilingue, voir §6), chaque passage et chaque exigence devient une liste de **768 nombres**, sans préfixe. Les vecteurs du CV et le texte de ses passages sont sauvegardés dans `Storage/vecteurs/C00000000012.npz` : les demandes suivantes ne les recalculent pas.

### Étape 5 : similarité entre chaque exigence et chaque passage

| Passage | m1 diplôme | m2 Python/SQL | m3 Spark | m4 Airflow | n1 dbt |
|---|---|---|---|---|---|
| P1 profil | 0,80 | 0,83 | 0,82 | 0,81 | 0,79 |
| P2 expérience | 0,79 | 0,88 | **0,90** | **0,91** | 0,80 |
| P3 expérience | 0,78 | 0,86 | 0,83 | 0,80 | 0,80 |
| P4 expérience | 0,78 | 0,84 | 0,81 | 0,79 | **0,81** |
| P5 compétence | 0,79 | 0,87 | 0,85 | 0,84 | 0,82 |
| P6 formation | **0,89** | 0,80 | 0,79 | 0,78 | 0,78 |

Les valeurs de ce tableau sont illustratives. Elles reprennent la plage étroite d'e5-small (premier essai), où même un texte sans rapport obtient environ 0,78 ; Granite R2 donne des valeurs plus étalées.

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

`_resume.json` contient le classement de tous les CV évalués, le modèle et les seuils utilisés. Les vecteurs des CV sont conservés : au passage suivant, seuls les nouveaux CV sont vectorisés, et les scores sont recalculés.

## 6. Choix du modèle : ce que les tests ont montré

### Verdict du 7 décembre 2026 : Granite Embedding 311M multilingual R2

**Le modèle retenu est `ibm-granite/granite-embedding-311m-multilingual-r2`** (découpage B). Il remplace multilingual-e5-small. La décision porte **sur la qualité seulement** (les ressources n'entrent pas dans ce verdict) et suit une règle écrite avant de voir les résultats.

**Le test.** 100 CV (50 CV réels, 30 CV fictifs en RH, comptabilité et finance, 20 CV tirés d'exemples publics), 5 offres réelles de Casablanca (RH, contrôle de gestion, comptabilité, développement full stack, data engineer), exécuté sur GPU avec `Benshmark/Matching_benchmark_100cv_GPU.ipynb`. Les moyennes portent sur 4 offres : l'offre data n'a qu'un seul CV pertinent. Un « bon profil » est un CV de verdict A (à retenir) ou B (à étudier) dans la référence, annotée par l'assistant et **non relue par un recruteur**.

**En chiffres lisibles**

| La question | e5-small | Granite R2 |
|---|---|---|
| Sur les 15 CV que le recruteur lit, part des bons profils retrouvés (méthode du plan) | 55 % | **86 %** |
| Même question, avec la meilleure méthode de chaque modèle | 59 % | **92 %** |
| Parmi les 13 meilleurs candidats (verdict A) des 4 offres, combien sont dans les 15 premiers (classement par z-scores) | 4 sur 13 | **13 sur 13** |
| Un bon CV et un mauvais pris au hasard : le bon est classé devant dans… (méthode du plan) | 72 % des cas | **95 % des cas** |
| Note de qualité de la présélection, 100 = présélection idéale (méthode du plan) | 62 | **91** |

Exemples : en RH, Granite R2 place les deux meilleurs candidats aux rangs 1 et 2, e5-small met le second au rang 29 (hors des 15 CV lus) ; en contrôle de gestion, le meilleur profil est au rang 1 avec Granite R2 et au rang 25 avec e5-small.

**Chiffres détaillés** (moyenne sur 4 offres ; nDCG@15 = qualité du top 15, 1 = idéal ; rappel@15 = part des bons profils dans le top 15)

| Modèle | Façon de classer | nDCG@15 | Rappel@15 | Spearman |
|---|---|---|---|---|
| e5-small | cosinus bruts | 0,707 | 0,593 | 0,410 |
| e5-small | z-scores continus | 0,416 | 0,292 | 0,216 |
| e5-small | statuts (plan) | 0,618 | 0,545 | 0,302 |
| e5-small | 1 vecteur par CV (moyenne des passages) | 0,753 | 0,576 | 0,455 |
| Granite R2 | cosinus bruts | 0,904 | 0,879 | 0,733 |
| Granite R2 | z-scores continus | 0,916 | 0,917 | 0,703 |
| Granite R2 | statuts (plan) | 0,908 | 0,862 | 0,690 |
| Granite R2 | 1 vecteur par CV (moyenne des passages) | 0,862 | 0,723 | 0,618 |

| Par paire (CV, exigence) | e5-small | Granite R2 |
|---|---|---|
| AUC démonstration (satisfait contre le reste) | 0,670 | 0,869 |
| Exactitude sur 3 statuts (référence « toujours absent » : 0,799) | 0,768 | 0,799 |
| Fausses alertes (absent prédit présent) | 7,3 % | 5,8 % |
| « Partiel » retrouvés | 18 % | 13 % |

**Solidité.** Écart de nDCG@15 Granite R2 − e5-small, intervalle à 95 % par bootstrap sur les CV (2 000 tirages) : +0,500 [+0,376 ; +0,578] en z-scores, +0,197 [+0,099 ; +0,326] en cosinus bruts, +0,290 [+0,170 ; +0,383] en statuts. Exactitude sur 3 statuts : +0,031 (p corrigé = 0,0004).

**Décisions de la règle**

| Question | Résultat | Décision |
|---|---|---|
| Modèle | écart de +0,500 (seuil +0,03), borne basse +0,376, exactitude non dégradée | **Granite R2 remplace e5-small** |
| Façon de classer (Granite R2) | z-scores continus − statuts = +0,008 [−0,029 ; +0,048] | **garder le score par statuts du plan** |
| Découpage en passages | passages (z-scores) − 1 vecteur par CV = +0,054 [−0,016 ; +0,111] | gain de classement **non établi** ; découpage conservé, seul à donner un statut et une preuve par exigence |

**Ce que ce verdict ne permet pas d'affirmer**

- La référence n'est pas relue par un recruteur, et sa règle (« outil nommé dans une expérience = satisfait, seulement listé = partiel ») ressemble à une vérification par mots-clés. À valider avant la production : `Benshmark/annotation/a_relire_par_un_recruteur.json` (112 paires).
- Seulement 4 offres exploitables ; les CV sont des JSON, donc ni l'OCR ni NuExtract ne sont mesurés.
- **Les statuts par exigence sont indicatifs** : l'exactitude de Granite R2 égale celle de « toujours absent » et il retrouve peu de « partiel ». Toujours afficher la preuve à côté du statut ; ne pas présenter ce chiffre comme un gage de fiabilité.
- Le développement full stack est le point le plus faible (rappel@15 de 0,67 ; un classement parfait par score plafonne à 0,75, car le verdict tient compte de l'expérience minimale).
- Le score par statuts produit beaucoup d'ex æquo (environ 18 valeurs distinctes sur 100 CV) : un départage (par z-score, par exemple) reste à tester.

**À prévoir pour l'implémentation** (hors verdict de qualité) : sur CPU, Granite R2 coûte environ 17 fois plus que e5-small (mesure précédente sur une machine à 2 cœurs : environ 4,7 h contre 17 min pour 1 000 CV, une seule fois par CV) ; licence annoncée Apache 2.0, **à vérifier** ; vecteurs de 768 nombres, sans préfixe.

### Tests précédents (5 puis 20 CV), remplacés par le verdict ci-dessus

Trois modèles ont été comparés, sur CPU, sur **5 CV** (3 réels, 2 fictifs hors domaine finance/RH) face à **une offre réelle** (Data Scientist / IA / ML, Capgemini, en anglais), avec deux découpages :

- **A** : une expérience = un passage, compétences une par une ;
- **B** : expériences coupées en groupes de 2 phrases, compétences en une seule liste.

### Principe de la comparaison

Les modèles (et les façons de combiner leurs résultats) sont comparés à une **réponse de référence** : pour chaque CV et chaque exigence, un statut attendu (*satisfait*, *partiel*, *absent*), annoté d'après le texte du CV. Le score attendu d'un CV s'en déduit avec la même formule de score que celle du traitement (§4). Cette référence est annotée par l'assistant et **n'est pas relue par un recruteur** (voir §7).

Dans le benchmark à 20 CV, les CV sont répartis en trois groupes (à ne pas confondre avec les découpages A et B ci-dessus) : **A** (data / IA), **B** (informatique voisine) et **C** (hors domaine : RH, comptabilité, enseignement, vente, santé).

**Trois mesures, trois questions**

| Mesure | Question posée | Lecture |
|---|---|---|
| **Spearman** | La méthode range-t-elle les CV dans le même ordre que le score attendu ? | Compare les **rangs**, pas les valeurs. 1 = même ordre ; 0 = aucun lien ; −1 = ordre inversé. Mesure aussi l'ordre fin, flou dans la référence : un écart de 0,03 à 0,05 entre deux méthodes n'est pas significatif. |
| **AUC domaine** | La méthode évite-t-elle les grosses erreurs (un CV hors domaine classé devant un CV data) ? | Sur toutes les paires « CV des groupes A+B contre CV du groupe C » (14 × 6 = 84 paires), part des paires où le premier a le meilleur score. 1 = toutes correctes ; 0,5 = hasard. |
| **Valeurs distinctes** | La méthode départage-t-elle les CV ? | Nombre de scores différents parmi les 20 CV. Beaucoup d'ex æquo rendent arbitraire la coupure du top ~15. |

**Trois façons de combiner les similarités d'un CV en un score** (poids 3 pour les exigences indispensables, 1 pour les souhaitables) :

1. **Cosinus bruts** : moyenne pondérée des similarités telles quelles.
2. **Z-scores** : chaque similarité est d'abord convertie en « écart par rapport aux autres CV pour cette exigence », puis moyenne pondérée.
3. **Statuts** : conversion en *satisfait / partiel / absent* avec t1 et t2, puis points 1 / 0,5 / 0 (méthode décrite au §4). Elle **perd de l'information** : tout ce qui est sous le seuil vaut 0, qu'on en soit proche ou très loin.

**Mesures sur les statuts.** Exactitude sur les 3 statuts, comparée à la référence sans modèle « toujours *absent* » ; part de fausses alertes (attendu *absent*, prédit présent) ; part de *partiel* retrouvés. Les seuils t1 et t2 sont choisis en **laissant un CV de côté** à chaque fois (grille de −1,5 à +1,5, pas de 0,25), pour ne jamais les juger sur le CV qui les a fixés.

**Statistiques (20 CV).** Les modèles sont comparés **CV par CV** (différences appariées) : test de permutation par inversion de signes, correction de Holm pour les comparaisons multiples, intervalle de confiance par bootstrap sur les CV. La règle de décision est fixée avant de regarder les résultats (dernière cellule du notebook).

**Points d'attention**

- Comparer deux modèles avec **une seule** méthode de combinaison peut fausser le verdict : le verdict ci-dessus les compare avec trois méthodes. (Le test à 20 CV suggérait qu'e5-small avait besoin du z-score ; **ce n'est pas confirmé** sur 100 CV.)
- Le z-score dépend du lot de CV (un CV seul n'a pas d'écart-type) : les statuts « relatifs » changent avec le lot, d'où la nécessité de statistiques de référence figées en production.
- **Statut de ces mesures dans les notebooks** : `Benshmark/Matching_benchmark_100cv_GPU.ipynb` calcule les trois méthodes, le nombre de valeurs distinctes, nDCG@15 et rappel@15. (`Matching_benchmark_20cv_CPU.ipynb` ne calculait le classement que pour la méthode 1.)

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

**Choix initial, remplacé par le verdict ci-dessus : multilingual-e5-small avec le découpage B**, parce que la qualité est équivalente en décision relative pour un coût 10 à 25 fois plus faible. Il est conditionné à : décisions relatives, statut par type de passage, profil exclu, mots-clés pour les outils nommés, filtres éliminatoires pour les cas où la marge d'e5-small est faible (la finance est à 0,015 du CV data le plus faible en variante B). **bge-m3** reste une réserve possible comme second étage sur les CV présélectionnés. **gte** (trop lent) et **CareerBERT** (classe un comptable en tête dans un test) sont écartés.

## 7. Limites et suite

- **Référence annotée par l'assistant** : à relire par un recruteur avant la production.
- **4 offres exploitables** : le verdict ne vaut pas pour d'autres métiers sans nouveau test.
- **CV déjà au format JSON** : l'extraction par NuExtract et les CV en image ne sont pas mesurés ; le schéma `APP_` n'a pas de champ « certifications ».
- Les seuils t1 et t2 sont choisis automatiquement dans le notebook (un CV de côté) mais **ni figés ni validés** pour la production.
- La vérification par mots-clés n'est **pas évaluée**. La structuration des exigences a été essayée sur 5 offres (`Benshmark/Exigences_NuExtract3_CPU.ipynb`) : les exigences écrites dans le profil sont bien retrouvées, les **missions ne le sont pas**, et les qualités personnelles sont découpées une par une.

Étapes prévues :

| Étape | Contenu |
|---|---|
| 3.0 | Adapter assainissement, contrats et score aux champs du JSON de `APP_`. |
| 3.1 | Structurer la description d'une demande en exigences (une fois par demande). |
| 3.2 | Présélection par **Granite R2** (découpage B), statuts, score, dossier `matching/`. |
| 3.3 | Évaluer sur des CV annotés par un recruteur ; calibrer t1 et t2 ; décider si un second étage (modèle plus fin ou LLM sur les cas douteux) est nécessaire. |

### Le traitement de l'étape 3.2, en 10 étapes

Même numérotation que la [vue d'ensemble (§3)](#3-vue-densemble-du-traitement), regroupée selon la fréquence de chaque étape.

**Une fois par demande**

1. **Exigences.** Structurer la description en exigences (indispensable / souhaitable), puis calculer le vecteur de chaque exigence (étape 3.1).

**Une fois par CV** (le résultat est stocké et réutilisé pour toutes les demandes)

2. **Assainir** le CV : retrait du nom, de l'email, du téléphone et du lieu.
3. **Découper** en passages typés : profil, expérience, compétence, formation.
4. **Calculer les vecteurs** de tous les passages, puis les stocker.

**À chaque matching** (rapide, aucun modèle à recharger pour les CV déjà vectorisés)

5. **Similarité.** Calculer le cosinus entre chaque exigence et chaque passage.
6. **Meilleur passage.** Garder, par exigence, le meilleur passage « démontré » (expérience ou formation) et le meilleur passage « listé » (compétence). Le profil n'est jamais retenu comme preuve.
7. **Situer le CV parmi les autres.** Z-score par exigence, sur l'ensemble des CV évalués.
8. **Statut.** *Satisfait* si le signal démontré ≥ t1 ; *partiel* si le signal démontré ou listé ≥ t2 ; sinon *absent*. Si l'exigence nomme un outil (dbt, Airflow, Spark…), le mot doit apparaître dans le CV, sinon le statut passe à *absent*.
9. **Score.** `100 × Σ(poids × statut) / Σ poids`, avec poids de catégorie 3 (indispensable) / 1 (souhaitable) et poids de statut 1 (satisfait) / 0,5 (partiel) / 0 (absent).
10. **Classement et écriture.** Garder les ~15 meilleurs au-dessus d'un score minimum et écrire `Storage/matching/<id_demande>/` : copie du PDF, JSON enrichi (`matching.verdicts`) et `_resume.json` (modèle, seuils, classement de tous les CV évalués).

## 8. Notebooks et données de test

| Fichier (dans `notebook/`) | Rôle |
|---|---|
| `Matching_embeddings_CPU.ipynb` | Premier banc d'essai : bge-m3, gte, CareerBERT, e5-small, mots-clés (BM25). Temps de chargement, temps par CV, RAM. |
| `Matching_cas_reel_CPU.ipynb` | Cas réel : 3 CV réels + 2 CV fictifs, une offre réelle, variantes A et B, AUC, précision par statut (section « 6 bis »). |
| `Matching_categorie2_CPU.ipynb` | Même banc d'essai sur des modèles plus récents (EmbeddingGemma, Qwen3-Embedding, Granite R2, harrier, KaLM, Nemotron). Garde-fous RAM/disque : les modèles trop lourds sont ignorés. Conclusion sur 5 CV : aucun ne bat e5-small de façon établie ; écarts dans le bruit. |
| `Matching_benchmark_20cv_CPU.ipynb` | Benchmark sur **20 CV** (e5-small, Granite R2 311M, bge-m3, variante B) avec comparaison **appariée** (test de permutation, correction de Holm, bootstrap sur les CV) et règle de décision fixée à l'avance. |
| `donnees_test_reel/` | Données du cas réel : CV (sans nom, email, téléphone), `demande.json`, `attendu.json`. **Ignoré par git** : CV de tiers. |
| `donnees_test_20cv/` | 20 CV au format JSON du projet, tirés d'exemples de CV publics (jeu « Resume Dataset », CC0 déclarée par l'auteur du dépôt, source livecareer.com), `demande.json`, `attendu.json` (annoté par l'assistant, **à faire relire par un recruteur**), `sources.json`. Les `cv_*.json` sont **ignorés par git**. |

| Élément (dans `Benshmark/`) | Rôle |
|---|---|
| `Matching_benchmark_100cv_GPU.ipynb` | Benchmark à **100 CV et 5 offres** sur GPU : verdict du §6. |
| `cv_json/`, `demande_json/`, `annotation/` | 100 CV au gabarit `APP_`, 5 offres, référence annotée (voir `annotation/LISEZMOI.md`). |
| `cv_pdf/`, `cv_json_avant_conversion/` | CV d'origine. **Données personnelles de tiers : ne pas versionner ni diffuser** (c'est aussi le cas des 50 premiers fichiers de `cv_json/`). |

## 9. Implémentation dans `APP_` (8 décembre 2026)

| Étape | Fichier (dans `src/`) | Rôle |
|---|---|---|
| 3.0 | `commun/passages.py` | Retire identité, dates, balises et caractères invisibles ; découpe en passages typés. |
| 3.1 | `etapes/demande_exigences.py` | `job_desc/` → `job_spec/` avec NuExtract3 : exigences **typées** (outil, années, diplôme, compétence, qualité). |
| 3.2 a | `etapes/vectorisation.py` | Vecteurs Granite de chaque CV, calculés une fois, rangés avec leurs passages ; purge des CV supprimés. |
| 3.2 b | `etapes/matching.py` | Une règle par type d'exigence, score, `matching/<id>/`. |
| règles | `commun/regles.py` | Mois d'expérience, stages, niveau de diplôme, outil cité mot pour mot (fonctions pures). |
| orchestration | `main.py` | Enchaîne les étapes selon leurs dépendances (voir [README §3 bis](README.md)). |
| contrôle | `../tests/test_pipeline.py` | Tout le pipeline avec de faux modèles. |

**Choix faits à l'implémentation**

- **Aucune validation humaine** (choix du 8 décembre 2026) : les exigences de NuExtract sont utilisées telles quelles. Ses défauts éventuels pèsent donc directement sur les scores. Un `job_spec` existant n'est jamais réécrit : le supprimer pour le régénérer (obligatoire après le passage aux exigences typées du 9 décembre).
- **Groupe de référence figé** (`Storage/reference/`, 30 CV au minimum) : la moyenne et l'écart-type viennent de ce groupe, pas des CV reçus. Le score d'un CV ne change donc pas quand d'autres CV arrivent.
- **Passage « Langues »** ajouté (type listé). Il n'était pas dans le benchmark, et une exigence de langue ne peut atteindre que *partiel*, sauf si une expérience ou une formation la démontre.
- **Aucun passage, aucun statut :** un CV sans liste de compétences ne reçoit rien par le signal listé.
- **Ex æquo :** nombre d'indispensables satisfaits, puis position moyenne pondérée (z démontré), puis identifiant. Non évalué.
- **Dossier de résultats régénéré** à chaque exécution ; un dossier sans `_resume.json` n'est jamais effacé.
- **Vectorisation séparée du matching :** elle peut tourner la nuit. Le matching la relance d'abord pour les retardataires, et ne rouvre le JSON et le PDF que des CV retenus.
- **Changement de modèle :** tous les vecteurs sont recalculés ; deux modèles ne sont jamais mélangés.

**Vérifié sans modèle :** découpage identique à celui du benchmark sur les 100 CV (hors passage « Langues ») ; statuts et scores identiques à ceux du notebook sur des vecteurs aléatoires ; demande envoyée à NuExtract identique à la variante testée.

**Pas vérifié :** exécution avec NuExtract3 et Granite, temps et mémoire sur la machine cible, qualité avec les exigences produites par NuExtract (le benchmark du §6 utilisait des exigences structurées par l'assistant).

### Règles par type d'exigence (9 décembre 2026, validées sur Colab, seuils provisoires)

Chaque exigence du `job_spec` porte `type`, `origine` (profil ou mission), `categorie`, `outils`, `mode` (tous ou un_parmi), `annees_min`, `annees_max`, `niveau_min` et `domaine` (liste). Poids : indispensable du profil 3, souhaitable ou mission 1, qualité non notée.

| Type | Règle |
|---|---|
| `outil` | Mot pour mot, sans alias. Cité dans une expérience : *démontré* ; dans les compétences seulement : *listé*. `un_parmi` : un seul outil suffit. Satisfait si démontré, partiel si listé, sinon absent. |
| `annees` | Mois réels des expériences **pertinentes** (cite un outil de l'offre, ou z ≥ `T_PERT` de ressemblance au poste), périodes qui se chevauchent comptées une fois, stages (≤ 6 mois) exclus, « présent » = date de dépôt. Satisfait si ≥ `annees_min`, partiel (0,5) si ≥ 75 %, faible (0,25) si ≥ 25 %, sinon absent. Au-delà de `annees_max` : `surqualifie`, sans pénalité. |
| `diplome` | Niveau Bac+N lu dans l'intitulé (Bac+2 DUT/BTS, Bac+3 licence, Bac+5 master ou ingénieur, Bac+8 doctorat ; « en cours » compte, « abandonné » non). Aucun diplôme au niveau : absent. Le domaine est jugé sur **chaque diplôme qui a le niveau** et le meilleur est gardé. Domaine reconnu par ses mots (`DOMAINES` dans `commun/regles.py`) : satisfait ; autre domaine reconnu : absent ; intitulé ou domaine inconnu de la liste : z, satisfait ≥ `T_DOM_HAUT`, partiel ≥ `T_DOM_BAS`, sinon absent. |
| `competence` | Similarité des passages et z-scores, comme avant (T1, T2). |

**À l'extraction du CV :** `synthese_experience` (nombre d'expériences, réelles, stages, dates manquantes, mois réels et de stage) et `alertes` sont ajoutés au JSON. Plus de 10 lettres invisibles dans le PDF : `alertes.texte_cache`, le CV n'est pas vectorisé et n'apparaît pas dans le matching.

**Limites connues :** le CDD de 5 mois compte comme stage ; les variantes (MySQL pour SQL, Node pour Node.js) ne sont pas reconnues ; le domaine du diplôme dépend du nombre de termes donnés par NuExtract ; `T_PERT`, `T_DOM_*` et le poids des missions ne sont pas calibrés.
