# Annotation des 100 CV pour les 5 offres (référence du benchmark)

**Annotateur : l'assistant, en jouant un recruteur expérimenté. Rien n'a été relu par un recruteur humain.** Commencer la relecture par `a_relire_par_un_recruteur.json`.

## Fichiers

| Fichier | Contenu |
|---|---|
| `attendu_final.json` | **Référence finale** : par offre et par CV, statut de chaque exigence, score 0-100, verdict A/B/C, raison, remarques. |
| `notes_attendues.csv` | Tableau 100 CV × 5 offres : score et verdict. |
| `attendu_passe1.json` | Première impression (avant critique), pour mesurer ce que la critique a changé. |
| `journal_critique.json` | Les 99 cellules corrigées en passe 2, avec le motif de chaque correction. |
| `a_relire_par_un_recruteur.json` | Paires à relire en priorité : corrigées en passe 2, proches d'un seuil de verdict, ou question de niveau. |

## Barème

- **satisfait** : démontré dans une expérience, un projet ou un diplôme ; **partiel** : listé seulement, indirect ou en deçà du seuil ; **absent** : aucune trace.
- **Score** = 100 × Σ(poids × statut) / Σ poids, avec indispensable = 3, souhaitable = 1 ; satisfait = 1, partiel = 0,5, absent = 0 (formule du scoring du projet).
- **Verdict** : A = à retenir, B = à étudier, C = écarté. Seuils, critère bloquant et critères essentiels par offre : voir `verdict_regles` dans `attendu_final.json`. Les profils nettement trop seniors pour le poste sont plafonnés à B (remarque `remarque_niveau`).

## Règles d'annotation à connaître (elles influencent la référence)

1. Un outil **nommé dans une expérience ou un projet** vaut *satisfait* ; **seulement listé** (compétences, certificats) vaut *partiel*. Pour un professionnel de plus de 2 ans dont le métier l'impose (Excel pour un comptable, par exemple), la liste suffit.
2. Angular et Vue comptent comme « front-end moderne » ; jQuery et Drupal non.
3. Une exigence composée (« sécurité, optimisation et déploiement ») n'est *satisfait* que si deux éléments sur trois sont démontrés.
4. Les qualités personnelles (RH E8, finance E7, comptabilité E8, dev E9) sont peu vérifiables sur un CV : elles ne sont notées que pour les CV du métier. Elles sont listées dans `exigences_peu_verifiables`.
5. Pour la comptabilité, « Excel ou bureautique » listé donne *partiel* à tout CV, quel que soit son métier : cela crée un petit score non nul pour des CV hors domaine.

## Limites

- La passe 2 est une **autocritique** : elle corrige des erreurs de lecture et d'incohérence, pas les biais de jugement de l'annotateur.
- Les règles 1 et 3 ressemblent à la vérification par mots-clés prévue dans le matching : elles peuvent avantager cette étape dans le benchmark.
- L'offre data (Data Engineer sénior, plus de 10 ans) n'a presque aucun candidat : 9 statuts *satisfait* sur 1 100.
