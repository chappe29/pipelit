"""Tests sans réseau : l'API Semantic Scholar est simulée."""

import argparse
import csv

import pytest

from pipelit import cli, ris
from pipelit.projet import Projet, cle_titre
from pipelit.s2 import S2Client, S2Error


class Reponse:
    def __init__(self, code, contenu=None):
        self.status_code, self._contenu, self.text = code, contenu or {}, str(contenu)

    def json(self):
        return self._contenu


class FausseSession:
    """Rejoue une liste de réponses et retient les appels reçus."""

    def __init__(self, reponses):
        self.reponses, self.appels = list(reponses), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.appels.append((url, dict(params or {}), dict(headers or {})))
        return self.reponses.pop(0)


def article(i, resume=True, doi=True):
    return {
        "paperId": f"{i:040d}",
        "title": f"Monetary policy surprises, part {i}",
        "abstract": f"We study surprises number {i}." if resume else None,
        "authors": [{"authorId": "1", "name": "Emi Nakamura"}, {"authorId": "2", "name": "Jón Steinsson"}],
        "year": 2018,
        "venue": "Quarterly Journal of Economics",
        "externalIds": {"DOI": f"10.1000/test.{i}"} if doi else {},
        "publicationTypes": ["JournalArticle"],
        "url": f"https://www.semanticscholar.org/paper/{i:040d}",
    }


def client(reponses, **kw):
    session = FausseSession(reponses)
    return S2Client(session=session, pause=0, dormir=lambda s: None, **kw), session


# --- client API ---------------------------------------------------------------
def test_recherche_suit_la_pagination():
    c, session = client([
        Reponse(200, {"total": 3, "token": "suite", "data": [article(1), article(2)]}),
        Reponse(200, {"total": 3, "token": None, "data": [article(3)]}),
    ])
    resultats = c.chercher('"monetary policy"', annees="2000-")
    assert [a["paperId"][-1] for a in resultats] == ["1", "2", "3"]
    assert session.appels[0][0].endswith("/paper/search/bulk")
    assert session.appels[0][1]["year"] == "2000-"
    assert session.appels[1][1]["token"] == "suite"


def test_recherche_reessaie_apres_un_429_et_envoie_la_cle():
    c, session = client([Reponse(429), Reponse(200, {"data": [article(1)]})], cle_api="secret")
    assert len(c.chercher("x")) == 1
    assert session.appels[0][2] == {"x-api-key": "secret"}


def test_recherche_abandonne_avec_un_message_clair():
    c, _ = client([Reponse(429)] * 3, essais=3)
    with pytest.raises(S2Error, match="Limite de débit"):
        c.chercher("x")


def test_citations_ignore_les_references_non_resolues():
    c, session = client([
        Reponse(200, {"offset": 0, "data": [{"citingPaper": article(1)}, {"citingPaper": {"paperId": None}}]}),
    ])
    assert len(c.lies("DOI:10.1/x", "citations")) == 1
    assert session.appels[0][0].endswith("/paper/DOI:10.1/x/citations")


# --- RIS ------------------------------------------------------------------------
def test_nom_ris():
    assert ris.nom_ris("Emi Nakamura") == "Nakamura, Emi"
    assert ris.nom_ris("Refet S. Gürkaynak") == "Gürkaynak, Refet S."
    assert ris.nom_ris("Nakamura, Emi") == "Nakamura, Emi"


def test_fiche_ris_relue_a_l_identique(tmp_path):
    chemin = tmp_path / "lot.ris"
    ris.ecrire([ris.article_vers_fiche(article(1), "requête test")], chemin)
    (fiche,) = ris.lire(chemin)
    assert fiche["title"] == "Monetary policy surprises, part 1"
    assert fiche["authors"] == ["Nakamura, Emi", "Steinsson, Jón"]
    assert fiche["abstract"].startswith("We study")
    assert fiche["doi"] == "10.1000/test.1"
    assert fiche["type_of_reference"] == "JOUR"


# --- commandes, de bout en bout -----------------------------------------------------
@pytest.fixture
def projet(tmp_path, monkeypatch):
    (tmp_path / "projets").mkdir()
    monkeypatch.chdir(tmp_path)
    p = Projet("essai")
    p.creer()
    p.config.write_text(
        'annees: "2000-"\nrequetes: ["surprises"]\ngraines: ["DOI:10.1/x"]\n'
        "boule_de_neige: [citations]\nmaximum: 50\n", encoding="utf-8")
    return p


def lancer_recherche(reponses):
    c, _ = client(reponses)
    return cli.cmd_chercher(argparse.Namespace(projet="essai", essai=False), client=c)


def test_chercher_dedoublonne_et_ne_repropose_jamais(projet):
    doublon = article(2) | {"paperId": "f" * 40}  # même DOI, autre identifiant
    lancer_recherche([
        Reponse(200, {"data": [article(1), article(2), article(3, resume=False)]}),
        Reponse(200, {"data": [{"citingPaper": doublon}, {"citingPaper": article(4)}]}),
    ])
    (lot,) = [p for p in projet.lots.glob("*.ris") if "sans-resume" not in p.name]
    assert len(ris.lire(lot)) == 3  # 1, 2, 4
    assert len(ris.lire(lot.with_name(lot.stem + "-sans-resume.ris"))) == 1
    assert len(list(csv.DictReader(open(projet.vus, encoding="utf-8")))) == 4

    # Deuxième passage : un seul article vraiment nouveau.
    lancer_recherche([
        Reponse(200, {"data": [article(1), article(5)]}),
        Reponse(200, {"data": []}),
    ])
    lots = [p for p in projet.lots.glob("*.ris") if "sans-resume" not in p.name]
    assert len(lots) == 2
    assert projet.dernier_lot().name.endswith("-2.ris")  # le second lot du jour est le dernier
    assert len(ris.lire(projet.dernier_lot())) == 1


def test_essai_n_ecrit_rien(projet):
    c, _ = client([Reponse(200, {"data": [article(1)]}), Reponse(200, {"data": []})])
    cli.cmd_chercher(argparse.Namespace(projet="essai", essai=True), client=c)
    assert not projet.vus.exists() and not list(projet.lots.glob("*.ris"))


def exporter_comme_asreview(lot, sortie, etiquettes):
    """Écrit l'export avec le lecteur et l'écrivain RIS d'ASReview lui-même."""
    asreview_ris = pytest.importorskip("asreview.data.ris")
    import pandas as pd

    df = asreview_ris.RISReader.read_data(lot)
    df["asreview_label"] = pd.Series(etiquettes, dtype="object")  # None reste None
    asreview_ris.RISWriter.write_data(df, sortie)


def test_garder_filtre_l_export_asreview(projet, capsys):
    lancer_recherche([
        Reponse(200, {"data": [article(1), article(2), article(3)]}),
        Reponse(200, {"data": []}),
    ])
    lot = projet.dernier_lot()
    export = projet.tri / "asreview_export.ris"
    exporter_comme_asreview(lot, export, [1, 0, None])

    cli.cmd_garder(argparse.Namespace(projet="essai", fichier=None, ouvrir=False))
    (gardes,) = projet.gardes.glob("*.ris")
    (fiche,) = ris.lire(gardes)
    assert fiche["title"].endswith("part 1")
    assert not any("ASReview_" in n or n.startswith("asreview_") for n in fiche["notes"])
    assert any(n.startswith("Tri ASReview") for n in fiche["notes"])
    decisions = list(csv.DictReader(open(projet.decisions, encoding="utf-8")))
    assert [d["decision"] for d in decisions] == ["garde", "rejete"]
    assert "examinés 2, gardés 1, rejetés 1" in capsys.readouterr().out

    # Relancer sur le même export ne crée ni doublon ni nouveau fichier.
    cli.cmd_garder(argparse.Namespace(projet="essai", fichier=None, ouvrir=False))
    assert len(list(projet.gardes.glob("*.ris"))) == 1
    assert len(list(csv.DictReader(open(projet.decisions, encoding="utf-8")))) == 2


def test_garder_lit_aussi_un_export_csv(projet):
    export = projet.tri / "asreview_export.csv"
    with open(export, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["title", "abstract", "authors", "year", "doi", "asreview_label"])
        w.writeheader()
        w.writerow({"title": "A", "abstract": "x", "authors": "['Nakamura, Emi']", "year": "2018",
                    "doi": "10.1/a", "asreview_label": "1"})
        w.writerow({"title": "B", "abstract": "y", "authors": "", "year": "2019", "doi": "",
                    "asreview_label": "0"})
        w.writerow({"title": "C", "abstract": "z", "authors": "", "year": "", "doi": "",
                    "asreview_label": ""})
    couples = ris.lire_export_asreview(export)
    assert [d for _, d in couples] == ["garde", "rejete", "non_vu"]
    assert couples[0][0]["authors"] == ["Nakamura, Emi"]


def test_cle_titre_ignore_accents_et_ponctuation():
    assert cle_titre("Politique monétaire : chocs !", 2020) == cle_titre("politique monetaire chocs", 2020)


# --- squelette de projet ---------------------------------------------------------
def test_nouveau_cree_le_squelette_sans_rien_ecraser(tmp_path, monkeypatch, capsys):
    (tmp_path / "projets").mkdir()
    monkeypatch.chdir(tmp_path)
    assert cli.cmd_nouveau(argparse.Namespace(projet="neuf")) == 0
    p = Projet("neuf")
    assert p.carte.exists() and p.config.parent.name == "02-litterature"
    for dossier in ("01-question", "02-litterature", "03-donnees", "04-estimation", "05-redaction"):
        assert (p.dossier / dossier / "NOTE.md").exists()
        assert f"{dossier}/NOTE.md" in p.carte.read_text(encoding="utf-8")

    p.carte.write_text("ma carte", encoding="utf-8")
    (p.dossier / "03-donnees" / "NOTE.md").unlink()
    cli.cmd_nouveau(argparse.Namespace(projet="neuf"))
    assert p.carte.read_text(encoding="utf-8") == "ma carte"
    assert (p.dossier / "03-donnees" / "NOTE.md").exists()
    cli.cmd_nouveau(argparse.Namespace(projet="neuf"))
    assert "complet" in capsys.readouterr().out.splitlines()[-1]


def test_ancien_projet_a_plat_reste_lisible(tmp_path, monkeypatch):
    ancien = tmp_path / "projets" / "vieux"
    ancien.mkdir(parents=True)
    (ancien / "recherche.yaml").write_text("requetes: []\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    p = Projet("vieux")
    assert p.existe() and p.lots == ancien / "lots"
