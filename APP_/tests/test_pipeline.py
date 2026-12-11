"""Vérification de tout le pipeline sans modèle ni réseau : python tests/test_pipeline.py

Un faux encodeur (sac de mots) remplace Granite et un faux NuExtract remplace le modèle d'extraction :
on contrôle le code, pas la qualité des modèles. Tout se passe dans des dossiers temporaires.
Le filtre du texte invisible est testé sur de vrais PDF si PyMuPDF est installé.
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

ENTETE_PDF = "%PDF-1.4\n"   # les faux PDF sont du texte précédé de la signature d'un PDF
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
        if "exigences" in schema:
            assert instructions and temperature == 0.0
            return {"exigences": [
                {"type": "competence", "categorie": "must_have", "texte": "pipelines Python Airflow"},
                {"type": "competence", "categorie": "must_have", "texte": " requêtes SQL entrepôt "},
                {"type": "competence", "categorie": "must_have", "texte": "requêtes SQL entrepôt"},
                {"type": "outil", "categorie": "nice_to_have", "texte": "dbt", "outils": ["dbt"]},
                {"type": "qualite", "categorie": "must_have", "texte": "rigueur"}, {"texte": None}, "n'importe quoi"]}, stats
        if texte == "ERREUR":
            raise ValueError("boom")
        if texte.startswith("DOUBLON|"):
            _, nom, email, tel, experience = texte.split("|")
            return {**cv(experience), "nom_complet": nom, "email": email or None, "telephone": tel or None}, stats
        n = zlib.crc32(texte.encode())
        return {**cv(texte), "email": f"p{n}@example.com", "telephone": f"06{n % 10 ** 8:08d}"}, stats


class NuExtractEnPanne:
    def __init__(self):
        raise OSError("modèle introuvable")


def faux_texte_pdf(chemin, pages="all"):
    texte = Path(chemin).read_text(encoding="utf-8").removeprefix(ENTETE_PDF)
    return ("" if texte == "VIDE" else texte), [1], 1, 50 if "TEXTECACHE" in texte else 0


def installer_nuextract(classe):
    sys.modules["commun.nuextract"] = types.SimpleNamespace(NuExtract=classe)
    sys.modules["commun.pdf"] = types.SimpleNamespace(texte_pdf=faux_texte_pdf)


class ArretBrutal(BaseException):
    """Imite un plantage du processus : aucun « except Exception » ne l'attrape."""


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
    texte = contenu if isinstance(contenu, str) else json.dumps(contenu, ensure_ascii=False)
    if chemin.suffix.lower() == ".pdf":
        texte = ENTETE_PDF + texte
    chemin.write_text(texte, encoding="utf-8")
    os.utime(chemin, (time.time() - age,) * 2)


def lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8"))


def lire_journal():
    return [json.loads(l) for f in sorted(config.JOURNAL.glob("*.jsonl"))
            for l in f.read_text(encoding="utf-8").splitlines()]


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


def test_texte_invisible():
    try:
        import pymupdf
    except ImportError:
        print("    (PyMuPDF absent : filtre du texte invisible non vérifié)")
        return
    sys.modules.pop("commun.pdf", None)
    from commun.pdf import texte_pdf

    with tempfile.TemporaryDirectory() as d:
        doc = pymupdf.open()
        page = doc.new_page()

        def ecrire(y, texte, **kw):
            page.insert_text((50, y), texte, **{"fontsize": 11, **kw})

        def bande(y, couleur):
            page.draw_rect(pymupdf.Rect(40, y - 13, 400, y + 5), color=None, fill=couleur)

        ecrire(60, "VISIBLE noir : Python")
        ecrire(80, "CACHE blanc sur blanc : Spark", color=(1, 1, 1))
        ecrire(100, "CACHE presque blanc : Hadoop", color=(0.99, 0.99, 0.99))
        bande(121, (0.1, 0.2, 0.35))
        ecrire(121, "VISIBLE blanc sur bandeau fonce", color=(1, 1, 1))
        ecrire(145, "VISIBLE gris clair", color=(0.6, 0.6, 0.6))
        ecrire(165, "CACHE mode invisible : Kubernetes", render_mode=3)
        ecrire(185, "CACHE opacite nulle : Terraform", fill_opacity=0, stroke_opacity=0)
        ecrire(205, "CACHE minuscule : Scala", fontsize=1)
        ecrire(225, "CACHE recouvert : Kafka")
        bande(225, (1, 1, 1))
        bande(251, (0.2, 0.4, 0.8))
        ecrire(251, "CACHE couleur du fond : Snowflake", color=(0.2, 0.4, 0.8))
        page.insert_text((200, 60), "CACHE invisible sur du visible : Databricks", fontsize=11, render_mode=3)
        doc.save(f"{d}/piege.pdf")
        page.set_rotation(90)                       # page tournée : mêmes décisions attendues
        doc.save(f"{d}/tourne.pdf")

        for fichier in ("piege.pdf", "tourne.pdf"):
            texte, pages, n, caches = texte_pdf(f"{d}/{fichier}")
            assert "CACHE" not in texte and caches > 100, (fichier, texte)
            for attendu in ("noir : Python", "bandeau fonce", "gris clair"):
                assert attendu in texte, (fichier, attendu, texte)

        # page scannée : la couche OCR invisible double une image lisible, elle est gardée
        source = pymupdf.open()
        source.new_page().insert_text((50, 60), "comptable cinq ans", fontsize=12)
        scan = pymupdf.open()
        p = scan.new_page()
        p.insert_image(p.rect, pixmap=source[0].get_pixmap(dpi=150))
        p.insert_text((50, 60), "comptable cinq ans", fontsize=12, render_mode=3)
        scan.save(f"{d}/ocr.pdf")
        texte, _, _, caches = texte_pdf(f"{d}/ocr.pdf")
        assert "comptable cinq ans" in texte and caches == 0, texte

        source.save(f"{d}/protege.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret")
        try:
            texte_pdf(f"{d}/protege.pdf")
            raise AssertionError("un PDF protégé doit être refusé")
        except ValueError as e:
            assert "mot de passe" in str(e)
    sys.modules.pop("commun.pdf", None)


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

        r = main.lancer("tout")                       # sans validation : le classement suit dans le même lancement
        assert statuts(r) == {"cv_reception": "ok", "cv_extraction": "ok", "demande_reception": "ok",
                              "demande_exigences": "ok", "vectorisation": "ok", "matching": "ok"}, r
        assert len(CHARGEMENTS) == 1, "NuExtract doit être chargé une seule fois pour les CV et les demandes"
        # résultats transmis d'une étape à l'autre
        assert r["cv_extraction"].produits == ["C00000000001", "C00000000002"] and len(r["cv_extraction"].erreurs) == 2
        assert r["vectorisation"].produits == r["cv_extraction"].produits
        assert r["demande_reception"].produits == ["D1"] and r["demande_reception"].erreurs
        assert r["matching"].produits[0]["retenus"] == 1
        assert len(list(config.QUARANTAINE.glob("*/*.pdf"))) == 2

        spec_f = config.JOB_SPEC / "D1.json"
        spec = lire(spec_f)
        assert "valide" not in spec
        assert [(e["type"], e["categorie"], e["texte"]) for e in spec["exigences"]] == [
            ("competence", "must_have", "pipelines Python Airflow"), ("competence", "must_have", "requêtes SQL entrepôt"),
            ("outil", "nice_to_have", "dbt"), ("qualite", "must_have", "rigueur")]
        deposer(spec_f, spec)
        main.lancer("demandes")
        assert lire(spec_f) == spec, "un fichier existant n'est jamais réécrit"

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
        assert [v["type"] for v in a["matching"]["verdicts"]] == ["competence", "competence", "outil"], "qualité non notée"
        assert a["matching"]["score"] == round(600 / 7, 1) and b["matching"]["score"] == round(300 / 7, 1)
        assert a["matching"]["verdicts"][0]["source"] == "experience" and "Airflow" in a["matching"]["verdicts"][0]["preuve"]
        assert a["id_demande"] == "D1" and a["nom_complet"] == "Prénom Fictif"      # le recruteur garde le CV complet
        assert (sortie / "C00000000001.pdf").exists()

        # le stock est réutilisé : seules les exigences sont encodées
        ENCODES.clear()
        config.TOP_K = 1
        main.lancer("matching")
        assert ENCODES == [2], ENCODES   # les deux compétences ; ni années ni diplôme à évaluer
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
        deposer(config.INBOX / "e_Prenom_Fictif.pdf", "Vente.")
        assert main.main(["cv"]) == 0 and len(list(config.JOURNAL.glob("*.jsonl"))) == 1
        assert "Fictif" not in next(config.JOURNAL.glob("*.jsonl")).read_text(encoding="utf-8"), "journal : compteurs seuls"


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


def test_arret_brutal():
    class Plante(FauxNuExtract):
        def extraire(self, texte, *a, **k):
            if texte == "PIEGE":
                raise ArretBrutal()
            return super().extraire(texte, *a, **k)

    installer_nuextract(Plante)
    with stockage():
        deposer(config.INBOX / "a_piege.pdf", "PIEGE", 100)
        deposer(config.INBOX / "b_normal.pdf", "Un CV normal.", 50)
        for essai in (1, 2):
            try:
                main.lancer("cv")
                raise AssertionError("le plantage aurait dû arrêter le lancement")
            except ArretBrutal:
                pass
        assert len(list(config.CANDIDATS.glob("*/*.json"))) == 1, "au 2e essai, le CV sain passe d'abord"
        CHARGEMENTS.clear()
        r = main.lancer("cv")
        assert CHARGEMENTS == [] and "2 essais" in r["cv_extraction"].erreurs[0], r
        assert not list(config.QUEUE.glob("*/*"))
        assert any("2 essais" in f.read_text(encoding="utf-8") for f in config.QUARANTAINE.glob("*/*.erreur.txt"))


def test_compteur_perdu():
    installer_nuextract(FauxNuExtract)
    with stockage():
        deposer(config.INBOX / "a.pdf", "Premier candidat.")
        main.lancer("cv")
        for contenu in ("", None):
            if contenu is None:
                config.COMPTEUR_ID.unlink()
            else:
                config.COMPTEUR_ID.write_text(contenu)
            deposer(config.INBOX / "b.pdf", f"Autre candidat {contenu!r}.")
            main.lancer("cv")
        fiches = {p.stem: lire(p)["experience"][0]["synthèse"] for p in config.CANDIDATS.glob("*/*.json")}
        assert sorted(fiches) == ["C00000000001", "C00000000002", "C00000000003"], fiches
        assert fiches["C00000000001"] == "Premier candidat."


def test_formats():
    installer_nuextract(FauxNuExtract)
    with stockage():
        for nom in ("CV_Majuscules.PDF", "cv.docx", ".DS_Store", "cv.pdf.crdownload"):
            deposer(config.INBOX / nom, "Un CV.")
        (config.INBOX / "renomme.pdf").write_bytes(b"PK\x03\x04 un docx renomme")
        (config.INBOX / "vide.pdf").write_bytes(b"")
        (config.INBOX / "un_dossier").mkdir()
        deposer(config.DEMANDES / "OFFRE.JSON", demande("D1"))
        deposer(config.DEMANDES / "offre.docx", "pas une offre")
        deposer(config.DEMANDES / ".DS_Store", "système")
        r = main.lancer("tout")
        assert r["cv_extraction"].produits == ["C00000000001"], r
        assert sorted(p.name for p in config.INBOX.iterdir()) == [".DS_Store", "cv.pdf.crdownload", "un_dossier"]
        rejets = {f.name.split("_", 1)[1].removesuffix(".erreur.txt"): f.read_text(encoding="utf-8")
                  for f in config.QUARANTAINE.glob("*/*.erreur.txt")}
        assert sorted(rejets) == ["cv.docx", "renomme.pdf", "vide.pdf"], rejets
        assert "Format" in rejets["cv.docx"] and "pas un PDF" in rejets["renomme.pdf"] and rejets["vide.pdf"] == "Fichier vide."
        assert len(r["cv_reception"].erreurs) == 4 and any("dossier" in e for e in r["cv_reception"].erreurs)
        assert r["demande_reception"].produits == ["D1"], r
        assert [p.name.split("_", 1)[1] for p in config.DEMANDES_QUARANTAINE.glob("*/*.docx")] == ["offre.docx"]
        assert [p.name for p in config.DEMANDES.iterdir()] == [".DS_Store"]


def test_doublons():
    installer_nuextract(FauxNuExtract)
    with stockage():
        def lot(*textes):
            for age, texte in enumerate(textes):
                deposer(config.INBOX / f"cv{age}.pdf", texte, 100 - age)
            return main.lancer("cv")["cv_extraction"]

        lot("DOUBLON|Amal Benali|amal@example.com|0611223344|Ancienne version.")
        main.lancer("matching")
        assert (config.VECTEURS / "C00000000001.npz").exists()
        # nom écrit autrement, même téléphone avec indicatif : même personne
        r = lot("DOUBLON|BENALI Amal||+212 6 11 22 33 44|Nouvelle version.")
        assert r.message == "1 ancien(s) CV remplacé(s)", r
        actifs = sorted(p.stem for p in config.CANDIDATS.glob("*/*.json"))
        assert actifs == ["C00000000002"], actifs
        de_cote = sorted(p.name for p in config.DOUBLONS.glob("*/*"))
        assert de_cote == ["C00000000001.json", "C00000000001.pdf", "C00000000001.remplace.txt"], de_cote
        main.lancer("matching")
        assert not (config.VECTEURS / "C00000000001.npz").exists(), "l'ancien sort du stock de vecteurs"

        # ne sont PAS des doublons : homonyme, même e-mail avec un autre nom, aucun contact
        lot("DOUBLON|Amal Benali|autre@example.com|0699999999|Homonyme.",
            "DOUBLON|Karim Alami|autre@example.com||Adresse partagée.",
            "DOUBLON|Sans Contact|||Premier.", "DOUBLON|Sans Contact|||Second.")
        assert len(list(config.CANDIDATS.glob("*/*.json"))) == 5
        # deux fois le même dans un seul lot : un seul reste
        lot("DOUBLON|Sara Exemple|sara@example.com||v1.", "DOUBLON|Sara Exemple|sara@example.com||v2.")
        saras = [lire(p) for p in config.CANDIDATS.glob("*/*.json") if lire(p)["nom_complet"] == "Sara Exemple"]
        assert [f["experience"][0]["synthèse"] for f in saras] == ["v2."], saras

        # la purge couvre aussi les anciens CV mis de côté
        vu = main.purge.chercher("amal@example.com")
        assert "C00000000001" in vu["ids"] and any("doublons" in p.parts for p in vu["fichiers"]), vu
        main.main(["purge", "C00000000001", "--confirmer"])
        assert not list(config.DOUBLONS.glob("*/C00000000001.*"))


def test_demande_abimee():
    installer_nuextract(FauxNuExtract)
    with stockage():
        deposer(config.JOB_DESC / "casse.json", "{")
        deposer(config.JOB_DESC / "incomplete.json", {"statut": "ouvert"})
        deposer(config.DEMANDES / "f.json", demande("D1"))
        r = main.lancer("tout")
        assert r["demande_exigences"].statut == "ok" and len(r["demande_exigences"].erreurs) == 2, r
        assert (config.JOB_SPEC / "D1.json").exists() and r["matching"].statut != "ignoree"


def test_purge():
    installer_nuextract(FauxNuExtract)
    with stockage():
        def fiche(nom, email, tel):
            return {**cv("Pipelines Python Airflow. Requêtes SQL entrepôt."),
                    "nom_complet": nom, "email": email, "telephone": tel}

        jour = config.CANDIDATS / "2026-01-01"
        gens = {"C00000000001": fiche("Amal Test", "amal@example.com", "+212 6 11 22 33 44"),
                "C00000000002": fiche("Amal Test", "amal@example.com", None),             # second CV, même personne
                "C00000000003": fiche("Badr Autre", "badr@example.com", "0655555555"),
                "C00000000004": fiche("Amal Test", "homonyme@example.com", "0677777777")}  # homonyme
        for i, f in gens.items():
            deposer(jour / f"{i}.json", f)
            deposer(jour / f"{i}.pdf", f"{f['nom_complet']} {f['email']}")
        reference()
        deposer(config.REFERENCE / "copie_amal.json", gens["C00000000001"])
        for d in ("D1", "D2"):
            deposer(config.DEMANDES / f"{d}.json", demande(d))
        main.lancer("tout")
        deposer(config.DEMANDES / "g.json", demande("D2", "cloture"))
        main.main(["demandes"])
        deposer(config.QUEUE / "2026-01-02" / "093000_nouveau.pdf", "Contact : 06 11 22 33 44")
        (config.QUEUE / "2026-01-02" / "093000_nouveau.pdf.essais").write_text("1")
        deposer(config.QUARANTAINE / "2026-01-02" / "093100_CV_Amal_Test.pdf", "VIDE")
        deposer(config.QUARANTAINE / "2026-01-02" / "093100_CV_Amal_Test.pdf.erreur.txt", "scan")
        deposer(config.INBOX / "scan_anonyme.pdf", "VIDE")

        def traces():
            return sorted(p.relative_to(config.STORAGE).as_posix() for p in config.STORAGE.rglob("*")
                          if p.is_file() and p.suffix != ".npz" and any(
                              x in p.read_text(encoding="utf-8", errors="ignore")
                              for x in ("amal@example.com", "6 11 22 33 44", "611223344")))

        avant = sorted(p for p in config.STORAGE.rglob("*") if p.is_file())
        for cible in ("amal@example.com", "C00000000001", "0611223344"):
            vu = main.purge.chercher(cible)
            assert vu["ids"] == {"C00000000001", "C00000000002"}, (cible, vu["ids"])
        assert main.main(["purge", "amal@example.com"]) == 0                      # sans --confirmer : rien ne bouge
        assert sorted(p for p in config.STORAGE.rglob("*") if p.is_file() and p.name != ".verrou") == \
            [p for p in avant if p.name != ".verrou"]
        assert [p.name for p in main.purge.chercher("amal@example.com")["a_verifier"]] == ["scan_anonyme.pdf"]

        assert main.main(["purge", "amal@example.com", "--confirmer"]) == 0
        assert traces() == [], traces()
        restes = [p.as_posix() for p in config.STORAGE.rglob("*") if p.stem.split(".")[0] in ("C00000000001", "C00000000002")
                  and "reference" not in p.parts]
        assert restes == [], restes
        assert not list(config.QUEUE.glob("*/*")) and not list(config.QUARANTAINE.glob("*/*"))
        assert not (config.REFERENCE / "copie_amal.json").exists() and not list((config.REFERENCE / "vecteurs").glob("copie_amal*"))
        for d in ("D1", "D2"):                                                    # offre ouverte et clôturée
            ids = [c["cv"] for c in lire(config.MATCHING / d / "_resume.json")["classement"]]
            assert sorted(ids) == ["C00000000003", "C00000000004"], (d, ids)
        assert sorted(p.stem for p in jour.glob("*.json")) == ["C00000000003", "C00000000004"]
        preuve = lire_journal()[-1]
        assert preuve["purge"] == ["C00000000001", "C00000000002"] and "amal" not in json.dumps(preuve)
        try:
            main.main(["purge", "Amal"])
            raise AssertionError("un seul mot est trop vague")
        except SystemExit as e:
            assert e.code == 2


def test_verrou():
    installer_nuextract(FauxNuExtract)
    with stockage(), open(config.STORAGE / ".verrou", "w") as occupe:
        fcntl.flock(occupe, fcntl.LOCK_EX)
        try:
            main.main(["cv"])
            raise AssertionError("un second lancement aurait dû être refusé")
        except SystemExit as e:
            assert "en cours" in str(e)


def test_texte_cache_ignore():
    """Plus de 10 lettres invisibles : CV signalé dans son JSON, jamais vectorisé ; synthèse d'expérience écrite."""
    installer_nuextract(FauxNuExtract)
    with stockage():
        deposer(config.INBOX / "a.pdf", "Pipelines Python. TEXTECACHE")
        deposer(config.INBOX / "b.pdf", "Vente en magasin.")
        main.lancer("cv")
        main.lancer("matching")
        fiches = {p.stem: lire(p) for p in config.CANDIDATS.glob("*/C*.json")}
        assert fiches["C00000000001"]["alertes"] == {"texte_cache": 50} and fiches["C00000000002"]["alertes"] == {}
        assert fiches["C00000000002"]["synthese_experience"]["dates_manquantes"] == 1
        assert [p.stem for p in config.VECTEURS.glob("*.npz")] == ["C00000000002"]


def test_regles():
    from datetime import date
    from commun.regles import contient_mot, niveau_diplome, synthese_experience, union_mois
    assert contient_mot("Spark, Docker", "spark") and not contient_mot("pyspark", "Spark") and not contient_mot("react, docker", "R")
    assert contient_mot("R, Python", "R") and contient_mot("API REST", "api rest") and not contient_mot("C++, Java", "C")
    for mauvais in ({"exigences": []}, {"exigences": [{"categorie": "x", "texte": "a"}]},
                    {"exigences": [{"categorie": "must_have", "texte": "a", "outils": "Excel"}]},
                    {"exigences": [{"categorie": "must_have", "texte": "a", "type": "outil"}]},
                    {"exigences": [{"categorie": "must_have", "texte": "a", "type": "qualite"}]}):
        try:
            matching.lire_exigences(mauvais)
            raise AssertionError(mauvais)
        except ValueError:
            pass
    assert matching.lire_exigences({"exigences": [{"categorie": "must_have", "texte": "a"}]})[0]["type"] == "competence"

    # mois : année seule, chevauchement compté une fois, présent = date de dépôt, stage <= 6 mois
    assert union_mois([(0, 11), (6, 20), (30, 31)]) == 23
    experiences = [{"date_debut_YYYY-MM": "2020-01", "date_fin_YYYY-MM_ou_present": "2020-06"},      # 6 mois : stage
                   {"date_debut_YYYY-MM": "2021", "date_fin_YYYY-MM_ou_present": "2021"},          # année seule : 12 mois
                   {"date_debut_YYYY-MM": "2022-01", "date_fin_YYYY-MM_ou_present": "présent"},    # jusqu'à mars 2023 : 15 mois
                   {"date_debut_YYYY-MM": "bientôt", "date_fin_YYYY-MM_ou_present": None}]
    assert synthese_experience({"experience": experiences}, date(2023, 3, 10)) == {
        "nb_experiences": 4, "nb_reelles": 2, "nb_stages": 1, "dates_manquantes": 1, "mois_reels": 27, "mois_stages": 6}
    assert [niveau_diplome(x) for x in ("Master RH", "Licence en droit", "BTS compta", "Bac+4 gestion", "DEUG", "Cours")] == [5, 3, 2, 4, 2, None]
    assert niveau_diplome("Master", "abandonne") is None and niveau_diplome("Master", "en cours") == 5


def test_regles_de_notation():
    """Années pertinentes, surqualifié, diplôme (niveau puis domaine), outils : évaluer() de bout en bout."""
    vectorisation.encoder = faux_encodeur

    def fiche(poste, diplome, competences, debut, fin="2024-06"):
        return {"competences": competences, "formation": [{"diplome": diplome, "etablissement": "École"}],
                "experience": [{"poste": poste, "entreprise": "X", "synthèse": f"Travail de {poste}.",
                                "date_debut_YYYY-MM": debut, "date_fin_YYYY-MM_ou_present": fin}]}

    def vecteurs(i, f):
        passages = decouper(f)
        return {"id": i, "V": faux_encodeur([t for _, t in passages]), "passages": passages, "cv": f,
                "chemin": Path("/s/candidats/2024-07-01") / f"{i}.json"}
    reference = [vecteurs(f"R{i}", fiche(f"vendeur rayon {i}", "Bac", ["vente"], "2020-01")) for i in range(40)]
    lot = [vecteurs("A", fiche("comptable", "Master en comptabilité", ["Excel"], "2018-01")),         # 6,5 ans : surqualifié
           vecteurs("B", fiche("comptable", "Licence en comptabilité", ["Excel"], "2022-07")),        # 2 ans
           vecteurs("C", fiche("vendeur", "BTS vente", ["comptabilité"], "2018-01")),                 # hors métier
           vecteurs("D", fiche("comptable", "Master en comptabilité", [], "2024-01"))]                # 6 mois : stage
    exigences = [{"id": "E1", "type": "annees", "categorie": "must_have", "texte": "1 à 3 ans en comptabilité", "annees_min": 1, "annees_max": 3, "outils": [], "domaine": []},
                 {"id": "E2", "type": "diplome", "categorie": "must_have", "texte": "Bac+5 comptabilité", "niveau_min": 5, "domaine": ["comptabilité"], "outils": []},
                 {"id": "E3", "type": "outil", "categorie": "nice_to_have", "texte": "Excel", "outils": ["Excel"], "mode": "tous", "domaine": []},
                 {"id": "E4", "type": "qualite", "categorie": "must_have", "texte": "rigueur", "outils": [], "domaine": []}]
    exigences = matching.lire_exigences({"exigences": exigences})
    r = {x["cv"]["id"]: x for x in matching.evaluer(exigences, lot, reference, "comptable")}
    statuts_ = {i: [v["statut"] for v in x["verdicts"]] for i, x in r.items()}
    assert statuts_["A"] == ["satisfait", "satisfait", "partiel"] and r["A"]["surqualifie"], statuts_   # Excel listé seulement
    assert statuts_["B"] == ["satisfait", "absent", "partiel"] and not r["B"]["surqualifie"], statuts_     # Bac+3 < Bac+5
    assert statuts_["C"][0] == "absent" and statuts_["C"][1] == "absent", statuts_                        # hors métier : pas d'années
    assert statuts_["D"][0] == "absent", "un stage ne compte pas dans les années"
    assert len(r["A"]["verdicts"]) == 3, "la qualité n'est pas notée"
    assert r["A"]["score"] == round((3 + 3 + 0.5) * 100 / 7, 1)
    from datetime import date
    # Diplôme : niveau et domaine sur le même diplôme ; les mots de l'intitulé passent avant le modèle
    def diplome(*intitules, domaine=("comptabilité", "finance", "gestion")):
        cv = {"formation": [{"diplome": d, "etablissement": "École"} for d in intitules]}
        return matching.evaluer_diplome({"niveau_min": 5, "domaine": list(domaine)}, cv, {})[0]
    assert diplome("Master en marketing digital", "Licence en comptabilité") == "absent"
    assert diplome("Licence en lettres", "Master en finance") == "satisfait"
    assert diplome("Master in Computer Science") == "absent"
    assert diplome("Master en informatique de gestion") == "absent"
    assert diplome("Master in Computer Science", domaine=["informatique"]) == "satisfait"
    assert diplome("Master en océanographie") == "absent"      # inconnu : jugé par le modèle (ici aucun score)
    # Paliers des années, pour 4 ans demandés (48 mois)
    for mois, attendu in ((48, "satisfait"), (36, "partiel"), (35, "faible"), (12, "faible"), (11, "absent")):
        cv = fiche("comptable", "Bac", [], "2020-01", f"{2020 + (mois - 1) // 12}-{(mois - 1) % 12 + 1:02d}")
        obtenu = matching.evaluer_annees({"annees_min": 4}, cv, date(2024, 7, 1), {0})
        assert obtenu[0] == attendu, (mois, obtenu)


if __name__ == "__main__":
    vectorisation.encoder = faux_encodeur
    for nom, test in list(globals().items()):
        if nom.startswith("test_"):
            test()
            print(f"OK  {nom}")
    assert "sentence_transformers" not in sys.modules and "llama_cpp" not in sys.modules
    print("Tout est vérifié avec de faux modèles (aucun modèle chargé ni téléchargé)")
