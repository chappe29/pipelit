"""Dossier d'un projet : configuration, mémoire des articles déjà vus, journal."""

from __future__ import annotations

import csv
import os
import re
import unicodedata
from datetime import date
from pathlib import Path

import yaml

from . import squelette

MODELE = """\
# Présélection large pour ce projet. Ce fichier est versionné : il tient lieu
# de journal des recherches et rend la revue de littérature rejouable.

# Période couverte (optionnel). Exemples : "2000-", "2010-2024".
annees: "2000-"

# Requêtes par mots-clés, cherchées dans le titre et le résumé.
# Syntaxe : "expression exacte", + (et), | (ou), - (sauf), * (préfixe), parenthèses.
requetes:
  - '"monetary policy" + (surprise* | shock*) + (newspaper* | text*)'

# Articles fondateurs. Pour chacun, on récupère ce qui le cite et ce qu'il cite.
# Identifiants acceptés : "DOI:10.xxxx/xxxx", "ARXIV:2101.00001", ou l'identifiant
# Semantic Scholar (40 caractères) visible dans l'URL de l'article.
graines: []
#  - "DOI:10.xxxx/a-remplacer"

boule_de_neige: [citations, references]

# Plafond par requête et par graine, pour garder un lot de taille raisonnable.
maximum: 500
"""


def racine_depot() -> Path:
    """Remonte depuis le dossier courant jusqu'au dossier qui contient `projets/`."""
    for dossier in [Path.cwd(), *Path.cwd().parents]:
        if (dossier / "projets").is_dir():
            return dossier
    return Path.cwd()


def charger_env(racine: Path) -> None:
    """Lit un fichier .env simple (CLE=valeur) sans dépendance supplémentaire."""
    fichier = racine / ".env"
    if not fichier.exists():
        return
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            cle, valeur = ligne.split("=", 1)
            os.environ.setdefault(cle.strip(), valeur.strip().strip("\"'"))


def cle_titre(titre: str, annee) -> str:
    """Clé de dédoublonnage quand le DOI manque : titre sans accents ni ponctuation."""
    brut = unicodedata.normalize("NFKD", titre or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", brut.lower()) + f"|{annee or ''}"


class Projet:
    def __init__(self, nom: str, racine: Path | None = None):
        self.nom = nom
        self.racine = racine or racine_depot()
        self.dossier = self.racine / "projets" / nom
        self.carte = self.dossier / "PROJET.md"
        # Les projets créés avant le squelette par étapes ont tout à la racine du dossier.
        ancien = (self.dossier / "recherche.yaml").exists()
        self.litterature = self.dossier if ancien else self.dossier / squelette.LITTERATURE
        self.config = self.litterature / "recherche.yaml"
        self.vus = self.litterature / "vus.csv"
        self.journal = self.litterature / "journal.csv"
        self.decisions = self.litterature / "decisions.csv"
        self.lots = self.litterature / "lots"
        self.tri = self.litterature / "tri"
        self.gardes = self.litterature / "gardes"

    def existe(self) -> bool:
        return self.config.exists()

    def creer(self) -> list[Path]:
        """Crée le squelette par étapes et le fichier de recherche. N'écrase rien."""
        crees = squelette.creer(self.dossier, self.nom)
        for d in (self.lots, self.tri, self.gardes):
            d.mkdir(parents=True, exist_ok=True)
        if not self.config.exists():
            self.config.write_text(MODELE, encoding="utf-8")
            crees.append(self.config)
        return crees

    def lire_config(self) -> dict:
        config = yaml.safe_load(self.config.read_text(encoding="utf-8")) or {}
        config.setdefault("requetes", [])
        config.setdefault("graines", [])
        config.setdefault("boule_de_neige", ["citations", "references"])
        config.setdefault("maximum", 500)
        config.setdefault("annees", None)
        return config

    # --- mémoire des articles déjà proposés au tri -------------------------
    def cles_vues(self) -> set[str]:
        cles: set[str] = set()
        if self.vus.exists():
            with open(self.vus, encoding="utf-8", newline="") as f:
                for ligne in csv.DictReader(f):
                    cles.update(c for c in (ligne["id_s2"], ligne["doi"], ligne["cle_titre"]) if c)
        return cles

    def noter_vus(self, lignes: list[dict]) -> None:
        _ajouter(self.vus, ["id_s2", "doi", "cle_titre", "titre", "annee", "source", "lot"], lignes)

    # --- journal et décisions ------------------------------------------------
    def journaliser(self, action: str, detail: str, nombre: int) -> None:
        _ajouter(
            self.journal,
            ["date", "action", "detail", "nombre"],
            [{"date": date.today().isoformat(), "action": action, "detail": detail, "nombre": nombre}],
        )

    def noter_decisions(self, lignes: list[dict]) -> None:
        _ajouter(self.decisions, ["date", "decision", "titre", "annee", "doi"], lignes)

    def dernier_lot(self) -> Path | None:
        """Le lot le plus récent : par date, puis par numéro (2026-12-17-2 après 2026-12-17)."""
        def ordre(chemin: Path):
            jour, reste = chemin.stem[:10], chemin.stem[11:]
            return jour, int(reste) if reste.isdigit() else 1

        lots = [p for p in self.lots.glob("*.ris") if "sans-resume" not in p.name]
        return max(lots, key=ordre) if lots else None


def _ajouter(chemin: Path, colonnes: list[str], lignes: list[dict]) -> None:
    nouveau = not chemin.exists()
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "a", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=colonnes)
        if nouveau:
            ecrivain.writeheader()
        ecrivain.writerows(lignes)
