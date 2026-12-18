"""Lecture et écriture des fichiers RIS échangés avec ASReview et Zotero."""

from __future__ import annotations

import ast
import csv
from pathlib import Path

import rispy

# Notes qu'ASReview ajoute à l'export RIS pour consigner la décision.
NOTE_GARDE = "ASReview_relevant"
NOTE_REJETE = "ASReview_irrelevant"
NOTE_NON_VU = "ASReview_not_seen"

TYPES_RIS = {
    "JournalArticle": "JOUR",
    "Review": "JOUR",
    "Conference": "CONF",
    "Book": "BOOK",
    "BookSection": "CHAP",
}


def nom_ris(nom: str) -> str:
    """« Emi Nakamura » -> « Nakamura, Emi » (le dernier mot est pris pour le nom)."""
    nom = " ".join(nom.split())
    if "," in nom or " " not in nom:
        return nom
    prenoms, famille = nom.rsplit(" ", 1)
    return f"{famille}, {prenoms}"


def article_vers_fiche(article: dict, source: str) -> dict:
    """Convertit un article renvoyé par Semantic Scholar en fiche RIS."""
    ids = article.get("externalIds") or {}
    types = article.get("publicationTypes") or []
    fiche = {
        "type_of_reference": next((TYPES_RIS[t] for t in types if t in TYPES_RIS), "GEN"),
        "title": " ".join((article.get("title") or "").split()),
        "authors": [nom_ris(a["name"]) for a in article.get("authors") or [] if a.get("name")],
        "notes": [f"Présélection : {source}", f"S2:{article['paperId']}"],
    }
    if article.get("abstract"):
        fiche["abstract"] = " ".join(article["abstract"].split())
    if article.get("year"):
        fiche["year"] = str(article["year"])
    if article.get("venue"):
        fiche["journal_name"] = article["venue"]
    if ids.get("DOI"):
        fiche["doi"] = ids["DOI"]
    if article.get("url"):
        fiche["urls"] = [article["url"]]
    return fiche


class _SansNumero(rispy.RisWriter):
    """Écrit les fiches sans la ligne « 1. », « 2. »… que rispy place devant chacune."""

    def set_header(self, count):
        return None


def ecrire(fiches: list[dict], chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        rispy.dump(fiches, f, implementation=_SansNumero)


def lire(chemin: Path) -> list[dict]:
    with open(chemin, encoding="utf-8-sig") as f:
        return list(rispy.load(f, skip_unknown_tags=True))


def _decision_ris(notes: list[str]) -> str:
    texte = " ".join(notes)
    if NOTE_GARDE in texte:
        return "garde"
    if NOTE_REJETE in texte:
        return "rejete"
    return "non_vu"


def _notes_propres(notes: list[str]) -> list[str]:
    marques = (NOTE_GARDE, NOTE_REJETE, NOTE_NON_VU)
    return [n for n in notes if n not in marques and not n.startswith("asreview_")]


def _liste(valeur: str) -> list[str]:
    valeur = (valeur or "").strip()
    if not valeur:
        return []
    if valeur.startswith("["):
        try:
            return [str(v) for v in ast.literal_eval(valeur)]
        except (ValueError, SyntaxError):
            pass
    return [v.strip() for v in valeur.split(";") if v.strip()]


def lire_export_asreview(chemin: Path) -> list[tuple[dict, str]]:
    """Lit un export ASReview (RIS ou CSV) -> liste de (fiche RIS, décision).

    décision vaut 'garde', 'rejete' ou 'non_vu'.
    """
    if chemin.suffix.lower() == ".ris":
        resultat = []
        for fiche in lire(chemin):
            notes = fiche.get("notes") or []
            decision = _decision_ris(notes)
            fiche["notes"] = _notes_propres(notes)
            resultat.append((fiche, decision))
        return resultat

    if chemin.suffix.lower() == ".csv":
        resultat = []
        with open(chemin, encoding="utf-8-sig", newline="") as f:
            for ligne in csv.DictReader(f):
                brut = (ligne.get("asreview_label") or ligne.get("included") or "").strip()
                decision = {"1": "garde", "1.0": "garde", "0": "rejete", "0.0": "rejete"}.get(
                    brut, "non_vu"
                )
                fiche = {"type_of_reference": "GEN", "title": ligne.get("title") or ""}
                if ligne.get("abstract"):
                    fiche["abstract"] = ligne["abstract"]
                if _liste(ligne.get("authors", "")):
                    fiche["authors"] = _liste(ligne["authors"])
                annee = (ligne.get("year") or "").split(".")[0]
                if annee:
                    fiche["year"] = annee
                if ligne.get("doi"):
                    fiche["doi"] = ligne["doi"]
                if ligne.get("url"):
                    fiche["urls"] = [ligne["url"]]
                resultat.append((fiche, decision))
        return resultat

    raise ValueError(f"Format non reconnu : {chemin.name} (attendu : .ris ou .csv)")
