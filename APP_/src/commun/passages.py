"""Partie 3.0 : nettoie un CV (JSON de APP_) et le découpe en passages typés.

Le nom, l'e-mail, le téléphone, le lieu et les dates ne sont jamais envoyés au modèle d'embeddings.
Même découpage que le benchmark (Benshmark/, « variante B »), plus un passage « langue ».
"""

import re
import unicodedata

PHRASES_PAR_PASSAGE = 2


def normaliser(texte: str) -> str:
    """Minuscules sans accents, pour la recherche de mots-clés."""
    return unicodedata.normalize("NFKD", texte.lower()).encode("ascii", "ignore").decode()


def _propre(valeur, identite) -> str:
    if not isinstance(valeur, str):
        return ""
    t = "".join(c for c in valeur if c.isspace() or unicodedata.category(c)[0] != "C")  # caractères invisibles
    t = re.sub(r"</?[A-Za-z|!][^<>]*>", " ", t)      # balises (HTML ou marqueurs de prompt)
    t = re.sub(r"\S+@\S+\.\w+", " ", t)              # adresses e-mail
    for v in identite:                               # nom ou téléphone recopiés dans un texte
        t = re.sub(re.escape(v), " ", t, flags=re.IGNORECASE)
    return " ".join(t.split())


def _joindre(*parties) -> str:
    return " — ".join(p for p in parties if p)


def decouper(cv: dict) -> list[tuple[str, str]]:
    """CV -> [(type, texte)] ; types : profil, experience, formation, competence, langue."""
    identite = [v.strip() for v in (cv.get("nom_complet"), cv.get("telephone"))
                if isinstance(v, str) and len(v.strip()) >= 6]

    def p(v):
        return _propre(v, identite)

    passages = [("profil", _joindre(p(cv.get("titre_poste")), p(cv.get("synthèse"))))]

    for e in cv.get("experience") or []:
        entete = _joindre(p(e.get("poste")), p(e.get("entreprise")))
        phrases = [x for x in re.split(r"(?<=[.!?])\s+", p(e.get("synthèse"))) if x]
        for i in range(0, max(len(phrases), 1), PHRASES_PAR_PASSAGE):
            passages.append(("experience", _joindre(entete, " ".join(phrases[i:i + PHRASES_PAR_PASSAGE]))))

    competences = [x for x in map(p, cv.get("competences") or []) if x]
    if competences:
        passages.append(("competence", "Compétences : " + ", ".join(competences)))

    for f in cv.get("formation") or []:
        passages.append(("formation", _joindre(p(f.get("diplome")), p(f.get("etablissement")))))

    langues = [_joindre(p(x.get("langue")), p(x.get("niveau"))) for x in cv.get("langues") or []]
    if any(langues):
        passages.append(("langue", "Langues : " + ", ".join(x for x in langues if x)))

    return [(t, texte) for t, texte in passages if texte]
