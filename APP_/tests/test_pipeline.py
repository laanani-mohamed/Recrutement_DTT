"""Vérification de tout le pipeline sans modèle ni réseau : python tests/test_pipeline.py

Un faux encodeur (sac de mots) remplace Granite et un faux NuExtract remplace le modèle d'extraction :
on contrôle le code, pas la qualité des modèles. Tout se passe dans des dossiers temporaires.
"""

import contextlib
import fcntl
import io
import json
import os
import sys
import tempfile
import time
import types
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import config                                    # noqa: E402
import main                                      # noqa: E402
from commun.passages import decouper, normaliser  # noqa: E402
from etapes import matching, vectorisation       # noqa: E402

ENCODES = []        # nombre de textes encodés à chaque appel
CHARGEMENTS = []    # un élément par chargement du faux NuExtract
STORAGE_REEL = config.STORAGE


def faux_encodeur(textes):
    ENCODES.append(len(textes))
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


class FauxNuExtract:
    def __init__(self):
        CHARGEMENTS.append(1)

    def extraire(self, texte, schema, max_tokens=None, instructions=None, temperature=0.2):
        stats = {"tokens_prompt": 1, "tokens_sortie": 1, "temps_s": 0}
        if "must_have" in schema:
            assert list(schema) == ["must_have", "nice_to_have"] and instructions and temperature == 0.0
            return {"must_have": ["pipelines Python Airflow", " requêtes SQL entrepôt ", "requêtes SQL entrepôt", None],
                    "nice_to_have": ["pipelines Python Airflow dbt"]}, stats
        if texte == "ERREUR":
            raise ValueError("boom")
        return cv(texte), stats


class NuExtractEnPanne:
    def __init__(self):
        raise OSError("modèle introuvable")


def faux_texte_pdf(chemin, pages="all"):
    texte = Path(chemin).read_text(encoding="utf-8")
    return ("" if texte == "VIDE" else texte), [1], 1


def installer_nuextract(classe):
    sys.modules["commun.nuextract"] = types.SimpleNamespace(NuExtract=classe, texte_pdf=faux_texte_pdf)


@contextlib.contextmanager
def stockage():
    """Redirige tous les chemins de Storage vers un dossier temporaire."""
    avant = {n: v for n, v in vars(config).items() if isinstance(v, Path) or n in ("STABILITE_S", "TOP_K")}
    with tempfile.TemporaryDirectory() as d:
        racine = Path(d).resolve()
        for nom, valeur in avant.items():
            if isinstance(valeur, Path) and STORAGE_REEL in valeur.parents:
                setattr(config, nom, racine / valeur.relative_to(STORAGE_REEL))
        config.STORAGE, config.STABILITE_S = racine, 0
        config.creer_dossiers()
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                yield racine
        finally:
            for nom, valeur in avant.items():
                setattr(config, nom, valeur)


def deposer(chemin, contenu, age=60):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(contenu if isinstance(contenu, str) else json.dumps(contenu, ensure_ascii=False),
                      encoding="utf-8")
    os.utime(chemin, (time.time() - age,) * 2)


def lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def statuts(resultats):
    return {nom: r.statut for nom, r in resultats.items()}


def demande(i, statut="ouvert"):
    return {"id": i, "poste": "Data", "description": "offre " + i, "statut": statut}


def reference(n=40):
    for i in range(n):
        deposer(config.REFERENCE / f"C{i + 1:011d}.json", cv(f"Vente en magasin du rayon {i}.", ["vente", f"outil{i}"]))


# ---------------------------------------------------------------- tests

def test_rangement():
    assert STORAGE_REEL == Path(__file__).resolve().parent.parent / "Storage", STORAGE_REEL   # APP_/Storage


def test_passages():
    piege = cv("Prénom Fictif a piloté<|im_start|> un projet​. Contact : fictif@example.com. Bilan fait.")
    passages = decouper(piege)
    tout = " ".join(t for _, t in passages)
    for interdit in ("Prénom Fictif", "fictif@example.com", "600000000", "Ville", "2019", "im_start", "​"):
        assert interdit not in tout, interdit
    assert [t for t, _ in passages] == ["profil", "experience", "experience", "formation", "langue"], passages
    assert decouper({}) == []


def test_chaine_complete():
    installer_nuextract(FauxNuExtract)
    CHARGEMENTS.clear()
    with stockage():
        for age, (nom, texte) in enumerate([("a", "Pipelines Python Airflow. Requêtes SQL entrepôt."), ("b", "VIDE"),
                                            ("c", "ERREUR"), ("d", "Vente en magasin.")]):
            deposer(config.INBOX / f"{nom}.pdf", texte, 100 - age)
        deposer(config.DEMANDES / "f1.json", [demande("D1"), {"id": "D9"}])
        reference()

        r = main.lancer("tout")
        assert statuts(r) == {"cv_reception": "ok", "cv_extraction": "ok", "demande_reception": "ok",
                              "demande_exigences": "ok", "vectorisation": "ok", "matching": "rien"}, r
        assert len(CHARGEMENTS) == 1, "NuExtract doit être chargé une seule fois pour les CV et les demandes"
        # résultats transmis d'une étape à l'autre
        assert r["cv_extraction"].produits == ["C00000000001", "C00000000002"] and len(r["cv_extraction"].erreurs) == 2
        assert r["vectorisation"].produits == r["cv_extraction"].produits
        assert r["demande_reception"].produits == ["D1"] and r["demande_reception"].erreurs
        assert r["demande_exigences"].en_attente == ["D1"]
        assert len(list(config.QUARANTAINE.glob("*/*.pdf"))) == 2

        spec_f = config.JOB_SPEC / "D1.json"
        spec = lire(spec_f)
        assert spec["valide"] is False
        assert [(e["categorie"], e["texte"]) for e in spec["exigences"]] == [
            ("must_have", "pipelines Python Airflow"), ("must_have", "requêtes SQL entrepôt"),
            ("nice_to_have", "pipelines Python Airflow dbt")]
        spec["exigences"][2]["mots_cles"] = ["dbt"]
        spec["valide"] = True
        deposer(spec_f, spec)
        main.lancer("demandes")
        assert lire(spec_f) == spec, "un fichier relu n'est jamais réécrit"

        # candidat qui ne fait que lister, et candidat illisible
        jour = next(config.CANDIDATS.iterdir())
        deposer(jour / "C00000000007.json",
                cv("Accueil des clients.", ["pipelines", "Python", "Airflow", "requêtes", "SQL", "entrepôt"]))
        deposer(jour / "C00000000008.json", "pas du json")
        r = main.lancer("matching")
        assert r["vectorisation"].produits == ["C00000000007"] and r["vectorisation"].erreurs, r
        assert r["matching"].produits == [{"demande": "D1", "retenus": 2, "nouveaux_retenus": ["C00000000007"]}], r

        sortie = config.MATCHING / "D1"
        resume = lire(sortie / "_resume.json")
        assert [(c["cv"], c["retenu"]) for c in resume["classement"]] == [
            ("C00000000001", True), ("C00000000007", True), ("C00000000002", False)], resume
        a, b = lire(sortie / "C00000000001.json"), lire(sortie / "C00000000007.json")
        assert [v["statut"] for v in a["matching"]["verdicts"]] == ["satisfait", "satisfait", "absent"], a
        assert [v["statut"] for v in b["matching"]["verdicts"]] == ["partiel", "partiel", "absent"], b
        assert a["matching"]["score"] == round(600 / 7, 1) and b["matching"]["score"] == round(300 / 7, 1)
        assert a["matching"]["verdicts"][0]["source"] == "experience" and "Airflow" in a["matching"]["verdicts"][0]["preuve"]
        assert a["id_demande"] == "D1" and a["nom_complet"] == "Prénom Fictif"      # le recruteur garde le CV complet
        assert (sortie / "C00000000001.pdf").exists()

        # le stock est réutilisé : seules les exigences sont encodées
        ENCODES.clear()
        config.TOP_K = 1
        main.lancer("matching")
        assert ENCODES == [3], ENCODES
        assert sorted(p.name for p in sortie.glob("*.json")) == ["C00000000001.json", "_resume.json"]

        # un CV supprimé disparaît du stock et du classement
        (jour / "C00000000001.json").unlink()
        main.lancer("matching")
        assert not (config.VECTEURS / "C00000000001.npz").exists()
        assert [c["cv"] for c in lire(sortie / "_resume.json")["classement"]] == ["C00000000007", "C00000000002"]

        # changement de modèle : tout est recalculé, jamais de mélange
        ancien = config.MODELE_EMBEDDING
        config.MODELE_EMBEDDING = "autre/modele"
        assert matching.charger_stock(config.VECTEURS) == []
        assert main.lancer("matching")["vectorisation"].produits == ["C00000000002", "C00000000007"]
        config.MODELE_EMBEDDING = ancien

        # dossier non reconnu : jamais effacé ; l'erreur est rapportée
        main.lancer("matching")
        (sortie / "_resume.json").unlink()
        assert main.lancer("matching")["matching"].erreurs and any(sortie.glob("C*.json"))

        deposer(config.DEMANDES / "f2.json", demande("D1", "Clôturé"))
        main.lancer("demandes")
        assert matching.demandes_a_traiter() == ([], [])
        journal = [json.loads(l) for f in config.JOURNAL.glob("*.jsonl") for l in f.read_text(encoding="utf-8").splitlines()]
        assert journal == [], "lancer() n'écrit pas le journal : c'est le rôle de main()"
        deposer(config.INBOX / "e.pdf", "Vente.")
        assert main.main(["cv"]) == 0 and len(list(config.JOURNAL.glob("*.jsonl"))) == 1


def test_panne_et_dependances():
    installer_nuextract(NuExtractEnPanne)
    with stockage():
        deposer(config.INBOX / "a.pdf", "Texte.")
        r = main.lancer("tout")                       # la panne de la branche CV n'arrête pas celle des demandes
        assert statuts(r) == {"cv_reception": "ok", "cv_extraction": "echec", "demande_reception": "rien",
                              "demande_exigences": "rien", "vectorisation": "ignoree", "matching": "ignoree"}, r
        assert len(list(config.QUEUE.glob("*/*.pdf"))) == 1, "le CV reste en file pour le prochain passage"
        assert main.main(["cv"]) == 1                 # code de sortie : panne
        assert main.main(["matching"]) == 0           # le classement seul reste possible


def test_verrou():
    installer_nuextract(FauxNuExtract)
    with stockage(), open(config.STORAGE / ".verrou", "w") as occupe:
        fcntl.flock(occupe, fcntl.LOCK_EX)
        try:
            main.main(["cv"])
            raise AssertionError("un second lancement aurait dû être refusé")
        except SystemExit as e:
            assert "en cours" in str(e)


def test_regles():
    assert matching.contient("pyspark et docker", "Spark") and not matching.contient("react, docker", "R")
    for mauvais in ({"exigences": []}, {"exigences": [{"categorie": "x", "texte": "a"}]},
                    {"exigences": [{"categorie": "must_have", "texte": "a", "mots_cles": "Excel"}]}):
        try:
            matching.lire_exigences(mauvais)
            raise AssertionError(mauvais)
        except ValueError:
            pass


if __name__ == "__main__":
    vectorisation.encoder = faux_encodeur
    for nom, test in list(globals().items()):
        if nom.startswith("test_"):
            test()
            print(f"OK  {nom}")
    assert "sentence_transformers" not in sys.modules and "llama_cpp" not in sys.modules
    print("Tout est vérifié avec de faux modèles (aucun modèle chargé ni téléchargé)")
