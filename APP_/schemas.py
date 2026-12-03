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
