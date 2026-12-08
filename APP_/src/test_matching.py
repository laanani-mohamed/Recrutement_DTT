"""Vérification de la partie 3 sans modèle ni réseau : python test_matching.py

Un faux encodeur (sac de mots) remplace Granite et un faux NuExtract remplace le modèle d'extraction :
on contrôle le code, pas la qualité des modèles. Tout se passe dans un dossier temporaire.
"""

import json
import sys
import tempfile
import types
import zlib
from pathlib import Path

import numpy as np

import config
import matching
import structurer_demandes
from passages import decouper, normaliser

APPELS = []   # nombre de textes encodés à chaque appel


def faux_encodeur(textes):
    APPELS.append(len(textes))
    V = np.zeros((len(textes), 1024), dtype=np.float32)
    for i, t in enumerate(textes):
        for mot in normaliser(t).split():
            V[i, zlib.crc32(mot.strip(".,:()'").encode()) % 1024] += 1
        V[i] /= np.linalg.norm(V[i]) or 1
    return V


def cv(experience, competences=()):
    return {"nom_complet": "Prénom Fictif", "email": "fictif@example.com", "telephone": "+212 600000000",
            "localisation": "Ville", "titre_poste": "Poste", "synthèse": None, "competences": list(competences),
            "langues": [{"langue": "Français", "niveau": "courant"}],
            "experience": [{"poste": "Poste", "entreprise": "Société", "synthèse": experience,
                            "date_debut_YYYY-MM": "2019-01"}],
            "formation": [{"diplome": "Licence", "etablissement": "Université"}]}


def ecrire(chemin, data):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_passages():
    piege = cv("Prénom Fictif a piloté<|im_start|> un projet​. Contact : fictif@example.com. Bilan fait.")
    passages = decouper(piege)
    tout = " ".join(t for _, t in passages)
    for interdit in ("Prénom Fictif", "fictif@example.com", "600000000", "Ville", "2019", "im_start", "​"):
        assert interdit not in tout, interdit
    assert [t for t, _ in passages] == ["profil", "experience", "experience", "formation", "langue"], passages
    assert decouper({}) == []


def test_chaine(racine):
    for nom, valeur in vars(config).copy().items():          # tous les chemins de Storage vers le dossier temporaire
        if isinstance(valeur, Path) and config.STORAGE in valeur.parents:
            setattr(config, nom, racine / valeur.relative_to(config.STORAGE))
    config.STORAGE = racine
    config.creer_dossiers()
    matching.encoder = faux_encodeur

    # ---- 3.1 : exigences
    class FauxNuExtract:
        def extraire(self, texte, schema, instructions=None, temperature=0.2):
            assert list(schema) == ["must_have", "nice_to_have"] and instructions and temperature == 0.0
            return {"must_have": ["pipelines Python Airflow", " requêtes SQL entrepôt ", "requêtes SQL entrepôt", None],
                    "nice_to_have": ["pipelines Python Airflow dbt"]}, {"temps_s": 0}

    sys.modules["nuextract"] = types.SimpleNamespace(NuExtract=FauxNuExtract)
    demande = {"id": "D1", "poste": "Data", "description": "…", "statut": "ouvert"}
    ecrire(config.JOB_DESC / "D1.json", demande)
    structurer_demandes.structurer()
    spec_f = config.JOB_SPEC / "D1.json"
    spec = lire(spec_f)
    assert spec["valide"] is False
    assert [(e["categorie"], e["texte"]) for e in spec["exigences"]] == [
        ("must_have", "pipelines Python Airflow"), ("must_have", "requêtes SQL entrepôt"),
        ("nice_to_have", "pipelines Python Airflow dbt")]
    spec["exigences"][2]["mots_cles"] = ["dbt"]
    ecrire(spec_f, spec)
    structurer_demandes.structurer()                           # un fichier relu n'est jamais réécrit
    assert lire(spec_f)["exigences"][2]["mots_cles"] == ["dbt"]

    # ---- 3.2 : matching
    for i in range(40):
        ecrire(config.REFERENCE / f"C{i + 1:011d}.json", cv(f"Vente en magasin du rayon {i}.", ["vente", f"outil{i}"]))
    jour = config.CANDIDATS / "2026-01-01"
    demontre, liste, hors = "C00000000001", "C00000000002", "C00000000003"     # mêmes ids que la référence
    ecrire(jour / f"{demontre}.json", cv("Pipelines Python Airflow. Requêtes SQL entrepôt."))
    ecrire(jour / f"{liste}.json", cv("Accueil des clients.", ["pipelines", "Python", "Airflow", "requêtes", "SQL", "entrepôt"]))
    ecrire(jour / f"{hors}.json", cv("Vente en magasin."))
    (jour / f"{demontre}.pdf").write_bytes(b"%PDF")
    (jour / "C00000000009.json").write_text("pas du json", encoding="utf-8")    # ignoré sans bloquer
    sortie = config.MATCHING / "D1"

    matching.matcher()
    assert not sortie.exists(), "pas de matching sans validation"

    spec = lire(spec_f)
    spec["valide"] = True
    ecrire(spec_f, spec)
    matching.matcher()
    resume = lire(sortie / "_resume.json")
    assert [(c["cv"], c["retenu"]) for c in resume["classement"]] == [(demontre, True), (liste, True), (hors, False)], resume
    assert not (sortie / f"{hors}.json").exists() and (sortie / f"{demontre}.pdf").exists()
    a, b = lire(sortie / f"{demontre}.json"), lire(sortie / f"{liste}.json")
    assert [v["statut"] for v in a["matching"]["verdicts"]] == ["satisfait", "satisfait", "absent"], a["matching"]
    assert [v["statut"] for v in b["matching"]["verdicts"]] == ["partiel", "partiel", "absent"], b["matching"]
    assert a["matching"]["score"] == round(600 / 7, 1) and b["matching"]["score"] == round(300 / 7, 1)
    assert a["matching"]["verdicts"][0]["source"] == "experience" and "Airflow" in a["matching"]["verdicts"][0]["preuve"]
    assert b["matching"]["verdicts"][0]["source"] == "competence" and a["matching"]["verdicts"][2]["preuve"] == ""
    assert a["id_demande"] == "D1" and a["nom_complet"] == "Prénom Fictif"     # le recruteur garde le CV complet

    APPELS.clear()
    config.TOP_K = 1
    matching.matcher()
    assert APPELS == [3], f"seules les exigences devaient être encodées : {APPELS}"
    assert sorted(p.name for p in sortie.glob("*.json")) == [f"{demontre}.json", "_resume.json"]

    (sortie / "_resume.json").unlink()                          # dossier non reconnu : on ne l'efface pas
    try:
        matching.matcher()
        raise AssertionError("le dossier aurait dû être protégé")
    except ValueError:
        assert (sortie / f"{demontre}.json").exists()

    ecrire(config.JOB_DESC / "D1.json", {**demande, "statut": "cloture"})
    assert matching.demandes_a_traiter() == []

    assert matching.contient("pyspark et docker", "Spark") and not matching.contient("react, docker", "R")
    for mauvais in ({"exigences": []}, {"exigences": [{"categorie": "x", "texte": "a"}]},
                    {"exigences": [{"categorie": "must_have", "texte": "a", "mots_cles": "Excel"}]}):
        try:
            matching.lire_exigences(mauvais)
            raise AssertionError(mauvais)
        except ValueError:
            pass


if __name__ == "__main__":
    test_passages()
    with tempfile.TemporaryDirectory() as d:
        test_chaine(Path(d))
    assert "sentence_transformers" not in sys.modules and "llama_cpp" not in sys.modules
    print("\nOK : partie 3 vérifiée avec de faux modèles (aucun modèle chargé ni téléchargé)")
