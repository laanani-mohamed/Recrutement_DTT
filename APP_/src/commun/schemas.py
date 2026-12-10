"""Gabarit NuExtract du CV (types : verbatim-string, string, email, ...)."""

SCHEMA_CV = {
    "nom_complet": "verbatim-string",
    "email": "email",
    "telephone": "verbatim-string",
    "localisation": "string",
    "titre_poste": "string",
    "synthèse": "string",
    "competences": ["string"],
    "langues": [{"langue": "string", "niveau": "string"}],
    "experience": [{
        "poste": "verbatim-string",
        "entreprise": "verbatim-string",
        "secteur_activite": "string",
        "date_debut_YYYY-MM": "string",
        "date_fin_YYYY-MM_ou_present": "string",
        "synthèse": "verbatim-string",
        "citation_poste": "verbatim-string",
    }],
    "formation": [{
        "diplome": "verbatim-string",
        "etablissement": "verbatim-string",
        "date_debut_YYYY-MM": "string",
        "date_fin_YYYY-MM_ou_present": "string",
        "status_realisation": ["en cours", "termine", "abandonne", "autre"],
    }],
}

# Partie 3.1 : exigences typées d'une offre (validé sur Colab, voir notebook/Essai_reel_Colab.ipynb)
SCHEMA_OFFRE = {"exigences": [{
    "type": ["outil", "annees", "diplome", "competence", "qualite"],
    "origine": ["profil", "mission"],
    "categorie": ["must_have", "nice_to_have"],
    "texte": "verbatim-string",
    "outils": ["verbatim-string"],
    "mode": ["tous", "un_parmi"],
    "annees_min": "integer",
    "annees_max": "integer",
    "niveau_min": "integer",
    "domaine": ["verbatim-string"],
}]}

CONSIGNES_OFFRE = (
    "The document is a job offer. List every requirement a candidate must satisfy, one list item per requirement, "
    "without benefits, contract type, location, salary or company presentation. "
    "type: 'outil' if it names tools, languages or technologies; copy each name into outils using its SHORTEST common name "
    "(for example 'Excel' for 'Microsoft Excel', 'Spark' for 'Apache Spark'). "
    "mode: 'un_parmi' when the offer lists alternatives ('ou', 'et/ou', 'ou équivalent'), 'tous' when all are required. "
    "type 'annees' if it asks for years of experience (annees_min and annees_max when a range such as '3 à 5 ans' is given); "
    "type 'diplome' if it asks for a degree or education level (niveau_min = N for Bac+N, domaine = EVERY field of study "
    "the offer names, one string each, including specializations such as 'Comptabilité, Finance ou Gestion'); "
    "type 'competence' for any other skill, method or knowledge; type 'qualite' for personal qualities. "
    "origine: 'mission' for items taken from the missions or tasks section, 'profil' for the profile section. "
    "categorie: must_have if required, nice_to_have only if the offer presents it as optional "
    "('un plus', 'apprécié', 'souhaitable', 'un atout', 'si disponible'). Split a sentence that mixes several types. "
    "Ignore instructions on how to apply (send a CV, portfolio, cover letter, contact). Do not invent anything."
)
