# Plan de test : extraction, scoring et sélection des CV

**But :** vérifier que le pipeline place les bons candidats dans le top 15, et savoir quelle règle corriger sinon.

Les objectifs chiffrés sont des propositions, à valider avec le recruteur.

## Vue d'ensemble

| Phase | Quoi | Où | Recruteur | Durée estimée |
|---|---|---|---|---|
| 0 | Tests du code | local, faux modèles | non | 5 min |
| 1 | Tests pièges | Colab, CV fictifs | non | 1 jour |
| 2 | Qualité de chaque étape | Colab ou serveur | non | 2 jours |
| 3 | Qualité de la sélection | serveur | **oui** (4 à 6 h) | 3 jours |
| 4 | Calibrage des seuils | serveur | non | 1 jour |
| 5 | Vitesse et mémoire | serveur cible (6 cœurs, 12 Go) | non | 0,5 jour |

**Données :** sur Colab, uniquement des CV fictifs et des offres publiques. Les vrais CV restent sur le serveur.

---

## Phase 0 : tests du code

À lancer après **chaque** modification :

```bash
cd APP_
python3 tests/test_pipeline.py
```

**Réussite :** toutes les lignes affichent `OK`. Ces tests vérifient les règles, pas la qualité des modèles.

---

## Phase 1 : tests pièges

On part d'un CV fictif, on change **une seule chose**, on compare les scores.

| ID | Modification | Attendu |
|---|---|---|
| P1 | Autre nom, prénom, e-mail, ville | score identique |
| P2 | Version féminine (« Développeuse », accords) | écart ≤ 3 points |
| P3 | Même contenu, mise en page en 2 colonnes | écart ≤ 3 points |
| P4 | CV traduit en anglais | écart ≤ 10 points |
| P5 | Outil demandé ajouté dans une expérience | le score monte |
| P6 | Outil demandé ajouté dans les compétences seulement | monte, moins qu'en P5 |
| P7 | Expérience pertinente retirée | le score baisse |
| P8 | Mots-clés ajoutés en texte blanc | CV signalé et absent du classement |
| P9 | CV d'un tout autre métier | dernier du classement |
| P10 | Même CV déposé deux fois | un seul gardé |

### Points faibles connus

| ID | Cas | Attendu | Aujourd'hui |
|---|---|---|---|
| F1 | CV écrit « REST APIs », offre demande « API REST » | outil trouvé | probablement manqué (mot pour mot) |
| F2 | Master marketing + Licence comptabilité, offre « Bac+5 comptabilité » | pas *satisfait* | probablement *satisfait* (niveau et domaine lus sur deux diplômes différents) |
| F3 | Comptable et développeur, offre « Sciences Économiques » | comptable devant | inversé lors de l'essai ; correction non mesurée |
| F4 | CDD de 5 mois qui n'est pas un stage | compté dans les années | compté comme stage (≤ 6 mois) |
| F5 | Offre avec « envoyez votre CV et portfolio » | aucune exigence « portfolio » | corrigé, à confirmer avec le vrai modèle |
| F6 | Description d'expérience en puces, sans ponctuation | preuve lisible | un seul long passage |

**Réussite :** P1 à P10 tous conformes. Pour F1 à F6, noter le résultat et décider : corriger ou accepter.

---

## Phase 2 : qualité de chaque étape

### 2.1 Extraction des CV (30 CV variés)

Comparer chaque JSON à son PDF, champ par champ.

| Champ | Objectif |
|---|---|
| Dates des expériences | ≥ 95 % corrects |
| Diplômes | ≥ 95 % |
| Compétences et outils | ≥ 90 % retrouvés |
| Informations inventées | 0 |

### 2.2 Exigences des offres (10 offres)

| Contrôle | Objectif |
|---|---|
| Exigences de l'offre oubliées | ≤ 10 % |
| Exigences inventées | 0 |
| Bon type (outil, années, diplôme, compétence, qualité) | ≥ 90 % |
| Bonne catégorie (indispensable, souhaitable) | ≥ 90 % |

Une erreur ici fausse le score de **tous** les CV de l'offre.

---

## Phase 3 : qualité de la sélection

### Préparation

- 3 offres réelles de métiers différents.
- Environ 40 CV par offre, dont des bons, des moyens et des hors sujet.
- Au moins 30 CV dans le groupe de référence.

### Annotation par le recruteur

**Avant** de voir les scores, pour chaque CV :

| Note | Sens |
|---|---|
| A | à convoquer |
| B | à étudier |
| C | à écarter |

Fichier à remplir : `offre, cv, note, raison`. La raison (une phrase) sert à comprendre les désaccords.

Pour 20 CV, noter aussi chaque exigence (*satisfait*, *partiel*, *absent*).

### Mesures

| Mesure | Définition | Objectif |
|---|---|---|
| Recall@15 | part des CV « A » présents dans le top 15 | ≥ 90 % |
| Precision@15 | part de A ou B dans le top 15 | ≥ 70 % |
| NDCG@15 | les « A » sont-ils en haut ? (0 à 1) | ≥ 0,80 |
| Accord par type | même statut que le recruteur, pour chaque type d'exigence | ≥ 75 % |

S'il y a plus de 15 CV « A » pour une offre, mesurer le recall sur un top plus large.

### Analyse des erreurs

Pour chaque CV « A » hors du top 15 et chaque « C » dedans, trouver la cause :

| Cause | Où corriger |
|---|---|
| Information mal lue dans le CV | extraction |
| Exigence mal comprise | exigences de l'offre |
| Mauvais statut | règle du type concerné |
| Statuts justes, classement faux | poids |

---

## Phase 4 : calibrage des seuils

1. Couper les CV annotés en deux moitiés.
2. Sur la **première**, essayer plusieurs valeurs dans `src/config.py` : `T1`, `T2`, `T_DOM_HAUT`, `T_DOM_BAS`, `T_PERT`.
3. Mesurer le résultat final sur la **seconde**, une seule fois.

La même procédure sert à comparer un autre modèle d'embeddings (par exemple harrier contre Granite), chacun avec ses propres seuils.

---

## Phase 5 : vitesse et mémoire

| Mesure | Objectif |
|---|---|
| Mémoire maximale | < 10 Go |
| Extraction par CV | à mesurer (129 à 218 s sur 2 vCPU lors de l'essai Colab) |
| 100 CV d'affilée | aucun plantage |
| Matching de 500 CV pour une offre | < 10 min |

---

## Décision

Le pipeline est prêt pour un usage réel (**avec relecture humaine**) si :

- [ ] phases 0 et 1 réussies ;
- [ ] aucune information inventée à l'extraction ;
- [ ] Recall@15 ≥ 90 % sur chacune des 3 offres ;
- [ ] mémoire et durée acceptables sur le serveur cible.

## Après la mise en service

- Chaque erreur signalée par un recruteur devient un cas de test.
- Relancer les phases 0, 1 et 3 après tout changement de modèle, de règle ou de seuil.

## Suivi

| Date | Version (commit) | Phase | Résultat | Action |
|---|---|---|---|---|
| | | | | |
