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

# Partie 3.1 : exigences d'une offre (variante « V3 reformulation + consignes » de
# Benshmark/Exigences_NuExtract3_CPU.ipynb)
SCHEMA_OFFRE = {"must_have": ["string"], "nice_to_have": ["string"]}

CONSIGNES_OFFRE = (
    "The document is a job offer. Extract the requirements a candidate must satisfy: degree, years of experience, "
    "technical skills, tools, methods, knowledge and personal qualities. "
    "must_have: required or expected requirements. nice_to_have: only those the offer presents as optional, "
    "for example 'apprécié', 'souhaitable', 'un atout', 'un plus', 'si disponible', 'would be an advantage'. "
    "One requirement per list item. Do not include company presentation, benefits, contract type, location, "
    "salary or application instructions. Do not invent anything. Keep the language of the offer."
)
