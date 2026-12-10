# Graph Report - .  (2026-12-10)

## Corpus Check
- 77 files · ~49,298 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 707 nodes · 1038 edges · 48 communities (42 shown, 6 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 139 edges (avg confidence: 0.77)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- APP_ Contrat et réception demandes
- APP_ Matching et règles
- APP Conversion CV en JSON
- APP Pipeline de scoring
- Doc extraction CV et demandes
- APP Génération de questions
- APP Providers LLM évaluation
- APP_ Passages, vectorisation, purge
- APP_ Tests du pipeline
- Doc APP_ README
- APP Extraction texte et évaluation OCR
- Doc Matching CV-demande
- APP Moteur entretien live
- APP_ Extraction des CV
- APP Évaluation d'une réponse
- APP Contrats entretien
- APP Pipeline d'évaluation
- APP Interface Streamlit
- Architecture GreenHire
- Module 2 Matching sémantique
- Module 7 Entretien live
- Module 1 Parsing CV
- Module 3 Score et classement
- Annotation du benchmark
- APP Orchestration évaluation
- Module 8 Vérification faciale
- Sécurité et RGPD
- Module 5 Entretien vidéo
- Module 9 Green Score
- Module 4 Résumé CV
- Module 6 Proctoring
- Ollama évaluation
- Ollama questions
- Ollama scoring
- Module 10 Notifications
- Différenciation concurrentielle
- APP Fragments de prompts
- __init__.py
- __init__.py
- __init__.py
- __init__.py
- __init__.py

## God Nodes (most connected - your core abstractions)
1. `🌿 GreenHire AI — Architecture Technique Complète` - 20 edges
2. `run()` - 16 edges
3. `APP_ — Pipeline de recrutement local (parties 1 à 3)` - 16 edges
4. `Question` - 15 edges
5. `executer()` - 15 edges
6. `evaluer()` - 14 edges
7. `_evaluer_question()` - 13 edges
8. `run()` - 12 edges
9. `CleApiManquante` - 12 edges
10. `installer_nuextract()` - 12 edges

## Surprising Connections (you probably didn't know these)
- `contient_mot()` --calls--> `norm()`  [INFERRED]
  APP_/src/commun/regles.py → APP/eval/run_eval.py
- `indice_mois()` --calls--> `norm()`  [INFERRED]
  APP_/src/commun/regles.py → APP/eval/run_eval.py
- `niveau_diplome()` --calls--> `norm()`  [INFERRED]
  APP_/src/commun/regles.py → APP/eval/run_eval.py
- `main()` --calls--> `convert_cv()`  [INFERRED]
  APP/eval/run_eval.py → APP/src/convert_json/main_convert_json.py
- `soumettre_reponse()` --calls--> `AnswerRecord`  [INFERRED]
  APP/src/entretien/live/moteur.py → APP/src/entretien/contracts.py

## Import Cycles
- None detected.

## Communities (48 total, 6 thin omitted)

### Community 0 - "APP_ Contrat et réception demandes"
Cohesion: 0.05
Nodes (45): Contexte, Le contrat entre l'orchestrateur (main.py) et les étapes.  Chaque module de etap, ok' s'il y a eu du travail (réussi ou non), sinon 'rien'., Ressources partagées entre les étapes d'un même lancement., Rend la mémoire de NuExtract avant le chargement de Granite., Resultat, a_ignorer(), est_stable() (+37 more)

### Community 1 - "APP_ Matching et règles"
Cohesion: 0.06
Nodes (53): ecrire_json(), lire_json(), Lecture et écriture de fichiers, partagées par les étapes., .tmp puis renommage : jamais de JSON tronqué visible., contient_mot(), indice_mois(), niveau_diplome(), periodes() (+45 more)

### Community 2 - "APP Conversion CV en JSON"
Cohesion: 0.05
Nodes (41): Any, _contraste(), parse_pages(), Lecture du texte d'un PDF, sans le texte qu'un lecteur humain ne voit pas.  Écar, 1' | '1-2' | '1,3,5-6' | 'all' -> liste de numéros de page (à partir de 1)., Plus grand écart de couleur dans la zone de l'image (0 = uniforme : rien à voir), (texte lisible de la page, nombre de lettres écartées)., Renvoie (texte lisible, pages lues, nombre de pages, lettres invisibles écartées (+33 more)

### Community 3 - "APP Pipeline de scoring"
Cohesion: 0.06
Nodes (36): BaseModel, Contrats de données pour le scoring CV / fiche de poste.  Principe directeur : l, Verdict du LLM sur UNE exigence du poste, jamais un score global., Évaluation complète d'un CV face à un poste, exigence par exigence., Score 0-100, pondéré must_have > nice_to_have. Calcul Python pur., RequirementVerdict, ScoreCard, Progression (+28 more)

### Community 4 - "Doc extraction CV et demandes"
Cohesion: 0.05
Nodes (37): 1. Objectif, 2. Les idées clés, en simple, 3. Vue d'ensemble du traitement, 4. Exemple complet, étape par étape, 5. Cas qui envoient un CV en quarantaine, 6. Paramètres (`config.py`), 7. Limites et points d'attention, 8. Fichiers du code (+29 more)

### Community 5 - "APP Génération de questions"
Cohesion: 0.07
Nodes (36): InterviewBrief, Ce que le planificateur doit savoir avant de rédiger les questions., generate_question_plan(), Progression, main_question.py ================ Module principal d'orchestration des providers, Construit un plan d'entretien structuré à partir du CV et de la fiche de poste., _assembler(), _avancer() (+28 more)

### Community 6 - "APP Providers LLM évaluation"
Cohesion: 0.05
Nodes (30): call_llm(), Provider Google Gemini pour l'évaluation des réponses d'entretien., Appelle Gemini et retourne le texte brut de la réponse., call_llm(), Provider Groq pour l'évaluation des réponses d'entretien., Appelle Groq et retourne le texte brut de la réponse., call_llm(), Provider OpenRouter pour l'évaluation des réponses d'entretien. (+22 more)

### Community 7 - "APP_ Passages, vectorisation, purge"
Cohesion: 0.09
Nodes (33): identite(), meme_personne(), mots(), Identité d'un candidat sous une forme comparable : sert aux doublons et à la pur, Clé de doublon : même nom ET (même e-mail OU même téléphone). Sans ces champs, j, Mots d'un nom, sans accents ni casse ni ordre : « BENALI Amal » = « Amal Benali, telephone(), decouper() (+25 more)

### Community 8 - "APP_ Tests du pipeline"
Cohesion: 0.14
Nodes (32): ArretBrutal, cv(), demande(), deposer(), faux_encodeur(), faux_texte_pdf(), FauxNuExtract, installer_nuextract() (+24 more)

### Community 9 - "Doc APP_ README"
Cohesion: 0.06
Nodes (35): 10. Partie 3 — Matching CV / demande, 11. Suite prévue, 1. Contexte, 2. Vue d'ensemble, 3 bis. L'orchestrateur (`src/main.py`), 3. Structure du dossier, 3 ter. Effacer un candidat (`src/purge.py`), 4. Fonctionnement détaillé (+27 more)

### Community 10 - "APP Extraction texte et évaluation OCR"
Cohesion: 0.08
Nodes (29): afficher(), apparier(), compact(), _dict_items(), eval_cv(), _liste(), main(), norm() (+21 more)

### Community 11 - "Doc Matching CV-demande"
Cohesion: 0.07
Nodes (28): 1. Objectif, 2. Les idées clés, en simple, 3. Vue d'ensemble du traitement, 4. Règles de décision proposées, 5. Exemple complet, étape par étape, 6. Choix du modèle : ce que les tests ont montré, 7. Limites et suite, 8. Notebooks et données de test (+20 more)

### Community 12 - "APP Moteur entretien live"
Cohesion: 0.15
Nodes (19): InterviewSession, État de la conduite d'un entretien : progression dans le plan + réponses collect, demarrer(), _duree_secondes(), formater_duree(), formater_horodatage(), _maintenant(), question_courante() (+11 more)

### Community 13 - "APP_ Extraction des CV"
Cohesion: 0.20
Nodes (14): Gabarit NuExtract du CV (types : verbatim-string, string, email, ...)., _en_quarantaine(), essais(), executer(), _jour(), _lire_fiche(), _marque(), _mettre_de_cote() (+6 more)

### Community 14 - "APP Évaluation d'une réponse"
Cohesion: 0.18
Nodes (13): EvaluatedAnswer, Question, Une question évaluée : ses verdicts par critère + le score qui en découle., Score 0-100 : Σ(poids du critère × statut). Poids déjà normalisés à 1.0., Une question d'entretien, indissociable de son barème et de ses relances., _evaluer_question(), Note une question. Les appels LLM ne sont jamais dans un bloc qui avalerait, criteres_avec_id() (+5 more)

### Community 15 - "APP Contrats entretien"
Cohesion: 0.17
Nodes (13): AnswerRecord, CriterionVerdict, InterviewEvaluation, BaseModel, QuestionPlan, Contrats de données partagés par les phases préparation, entretien et évaluation, Une réponse du candidat, horodatée — à une question principale ou à une relance., Verdict du LLM sur UN critère du barème d'une question, jamais un score. (+5 more)

### Community 16 - "APP Pipeline d'évaluation"
Cohesion: 0.21
Nodes (13): _avancer(), _completer_criteres_manquants(), _evaluer_avec_isolation(), _maintenant(), AppelLLM, Progression, Pipeline d'évaluation : note chaque réponse d'entretien contre son barème, quest, Isole l'échec d'une question : les autres questions restent évaluées.     Seule (+5 more)

### Community 17 - "APP Interface Streamlit"
Cohesion: 0.22
Nodes (5): empty_state(), debug.py ========= Interface Streamlit — Pipeline CV en 4 sections verticales. -, Affiche un en-tête de section numéroté., Affiche un placeholder vide., section_header()

### Community 18 - "Architecture GreenHire"
Cohesion: 0.22
Nodes (8): 1. Vision du Projet, 2. Stack Technique Global, 3. Architecture en 5 Couches, Flux de Données Typique, 🌿 GreenHire AI — Architecture Technique Complète, Planning de Réalisation (Méthodologie Agile), Récapitulatif des Verdicts, 📋 Table des Matières

### Community 19 - "Module 2 Matching sémantique"
Cohesion: 0.29
Nodes (7): Approche technique, Module 2 — Matching Sémantique CV/Offre, Objectif, Score composite pondéré, Seuils configurables, Technologies, Verdict

### Community 20 - "Module 7 Entretien live"
Cohesion: 0.29
Nodes (7): Architecture, Défi principal : La latence, Module 7 — Entretien LIVE avec IA Générant Questions, Objectif *(Cœur du projet)*, Solutions, Technologies, Verdict

### Community 21 - "Module 1 Parsing CV"
Cohesion: 0.29
Nodes (7): Export Excel (multi-onglets), Flux de données, Module 1 — Upload CV + Parsing IA, Objectif, Schema JSON de sortie (extraction), Technologies, Verdict

### Community 22 - "Module 3 Score et classement"
Cohesion: 0.33
Nodes (6): Classement, Explicabilité (XAI — Explainable AI), Module 3 — Score & Classement Automatique, Objectif, Technologies, Verdict

### Community 23 - "Annotation du benchmark"
Cohesion: 0.33
Nodes (5): Annotation des 100 CV pour les 5 offres (référence du benchmark), Barème, Fichiers, Limites, Règles d'annotation à connaître (elles influencent la référence)

### Community 24 - "APP Orchestration évaluation"
Cohesion: 0.40
Nodes (4): evaluate_interview(), Progression, main_evaluation.py =================== Module principal d'orchestration des prov, Note chaque réponse enregistrée dans la session contre le barème de sa question.

### Community 25 - "Module 8 Vérification faciale"
Cohesion: 0.40
Nodes (5): Approche, Module 8 — Vérification Faciale en Temps Réel, Objectif, RGPD — Données biométriques, Verdict

### Community 26 - "Sécurité et RGPD"
Cohesion: 0.40
Nodes (5): Audit de biais IA, Authentification & Autorisation, Protection des données, RGPD — Points clés, Sécurité & RGPD

### Community 27 - "Module 5 Entretien vidéo"
Cohesion: 0.40
Nodes (5): Flux, Module 5 — Entretien Vidéo Asynchrone par IA, Objectif, Technologies, ⚠️ Verdict

### Community 28 - "Module 9 Green Score"
Cohesion: 0.40
Nodes (5): Fonctionnalités, Formule de calcul, Module 9 — Green Score / ESG, Objectif *(Votre arme secrète)*, Verdict

### Community 29 - "Module 4 Résumé CV"
Cohesion: 0.40
Nodes (5): Module 4 — Résumé IA du CV, Objectif, Prompt structuré (LangChain), Sortie, Verdict

### Community 30 - "Module 6 Proctoring"
Cohesion: 0.40
Nodes (5): Module 6 — Proctoring (Caméra, Anti-Copier, Anti-IA), Objectif, Règle d'or, Tableau des détections, Verdict

### Community 31 - "Ollama évaluation"
Cohesion: 0.50
Nodes (3): call_llm(), Provider Ollama (local) pour l'évaluation des réponses d'entretien., Appelle Ollama en local et retourne le texte brut de la réponse.      api_key es

### Community 32 - "Ollama questions"
Cohesion: 0.50
Nodes (3): call_llm(), Provider Ollama (local) pour la génération du plan d'entretien., Appelle Ollama en local et retourne le texte brut de la réponse.      api_key es

### Community 33 - "Ollama scoring"
Cohesion: 0.50
Nodes (3): call_llm(), Provider Ollama (local) pour le scoring CV / fiche de poste., Appelle Ollama en local et retourne le texte brut de la réponse.      api_key es

### Community 34 - "Module 10 Notifications"
Cohesion: 0.50
Nodes (4): Canaux, Module 10 — Notification Service, Objectif, Verdict

### Community 35 - "Différenciation concurrentielle"
Cohesion: 0.50
Nodes (4): Ce que personne ne fait (votre territoire), Ce qui existe déjà (saturé), Différenciation Concurrentielle, Pitch final ajusté

## Knowledge Gaps
- **146 isolated node(s):** `1. Objectif`, `Comment un modèle d'embeddings fonctionne`, `Ce que ces modèles ne savent pas faire`, `3. Vue d'ensemble du traitement`, `4. Règles de décision proposées` (+141 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `CleApiManquante` connect `APP Providers LLM évaluation` to `APP Conversion CV en JSON`?**
  _High betweenness centrality (0.072) - this node is a cross-community bridge._
- **Why does `executer()` connect `APP_ Extraction des CV` to `APP_ Contrat et réception demandes`, `APP_ Matching et règles`, `APP Conversion CV en JSON`, `APP_ Passages, vectorisation, purge`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Why does `extract_text()` connect `APP Extraction texte et évaluation OCR` to `APP Conversion CV en JSON`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._
- **Are the 24 inferred relationships involving `ValueError` (e.g. with `.extraire()` and `parse_pages()`) actually correct?**
  _`ValueError` has 24 INFERRED edges - model-reasoned connections that need verification._
- **Are the 7 inferred relationships involving `run()` (e.g. with `score_cv()` and `system_verdict()`) actually correct?**
  _`run()` has 7 INFERRED edges - model-reasoned connections that need verification._
- **What connects `run_eval.py — précision / métriques d'un provider de conversion CV -> JSON.  Usa`, `05/2026' | '2026-05' | '2026' -> 'YYYY-MM' / 'YYYY' ; présent/vide -> None.`, `Appariement glouton 1-1 : renvoie [(i_gold, j_pred, score)].` to the rest of the system?**
  _341 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `APP_ Contrat et réception demandes` be split into smaller, more focused modules?**
  _Cohesion score 0.05141242937853107 - nodes in this community are weakly interconnected._