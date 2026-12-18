"""Ligne de commande : nouveau, chercher, trier, garder."""

from __future__ import annotations

import argparse
import csv
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from . import ris
from .projet import Projet, charger_env, cle_titre, racine_depot
from .s2 import S2Client, S2Error


def _projet(nom: str) -> Projet:
    projet = Projet(nom)
    if not projet.existe():
        sys.exit(f"Projet « {nom} » introuvable. Le créer avec : pipelit nouveau {nom}")
    return projet


def _chemin_libre(dossier: Path) -> Path:
    """lots/2026-12-17.ris, puis 2026-12-17-2.ris si le premier existe déjà."""
    base = date.today().isoformat()
    numero = 1
    while True:
        nom = base if numero == 1 else f"{base}-{numero}"
        if not any(dossier.glob(f"{nom}.ris")) and not any(dossier.glob(f"{nom}-sans-resume.ris")):
            return dossier / f"{nom}.ris"
        numero += 1


def _lire_csv(chemin: Path) -> list[dict]:
    if not chemin.exists():
        return []
    with open(chemin, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# --- nouveau -------------------------------------------------------------------
def cmd_nouveau(args) -> int:
    projet = Projet(args.projet)
    existait = projet.existe()
    crees = projet.creer()
    if existait and not crees:
        print(f"Le projet « {args.projet} » existe déjà et il est complet : {projet.dossier}")
        return 0
    print(f"Projet {'complété' if existait else 'créé'} : {projet.dossier}")
    for chemin in crees:
        print(f"  + {chemin.relative_to(projet.dossier)}")
    print(f"À lire en premier : {projet.carte}")
    print(f"Pour la littérature : écrire les requêtes et les articles fondateurs dans {projet.config}")
    return 0


# --- chercher ------------------------------------------------------------------
def cmd_chercher(args, client: S2Client | None = None) -> int:
    projet = _projet(args.projet)
    config = projet.lire_config()
    maximum = 20 if args.essai else int(config["maximum"])
    client = client or S2Client(os.environ.get("S2_API_KEY"))

    trouves: dict[str, tuple[dict, str]] = {}
    releves: list[tuple[str, str, int]] = []
    try:
        for requete in config["requetes"]:
            articles = client.chercher(requete, config["annees"], maximum)
            releves.append(("requete", requete, len(articles)))
            for a in articles:
                trouves.setdefault(a["paperId"], (a, f"requête {requete}"))
        for graine in config["graines"]:
            for sens in config["boule_de_neige"]:
                articles = client.lies(graine, sens, maximum)
                releves.append((sens, graine, len(articles)))
                for a in articles:
                    trouves.setdefault(a["paperId"], (a, f"{sens} de {graine}"))
    except S2Error as erreur:
        sys.exit(f"Recherche interrompue : {erreur}")

    vues = projet.cles_vues()
    deja_vus = 0
    avec_resume: list[tuple[dict, str, str]] = []
    sans_resume: list[tuple[dict, str, str]] = []
    for article, source in trouves.values():
        if not article.get("title"):
            continue
        doi = ((article.get("externalIds") or {}).get("DOI") or "").lower()
        cles = {article["paperId"], doi, cle_titre(article["title"], article.get("year"))} - {""}
        if cles & vues:
            deja_vus += 1
            continue
        vues |= cles
        (avec_resume if article.get("abstract") else sans_resume).append((article, source, doi))

    for action, detail, nombre in releves:
        print(f"  {nombre:>5}  {action} : {detail}")
    print(f"{len(trouves)} articles distincts trouvés, dont {deja_vus} déjà proposés au tri.")

    if args.essai:
        print(f"Essai réussi. Nouveaux articles avec résumé : {len(avec_resume)}. Rien n'a été écrit.")
        return 0
    if not avec_resume and not sans_resume:
        print("Aucun nouvel article : pas de lot créé.")
        return 0

    lot = _chemin_libre(projet.lots)
    lignes_vus = []
    for groupe, chemin in ((avec_resume, lot), (sans_resume, lot.with_name(lot.stem + "-sans-resume.ris"))):
        if not groupe:
            continue
        ris.ecrire([ris.article_vers_fiche(a, source) for a, source, _ in groupe], chemin)
        lignes_vus += [
            {
                "id_s2": a["paperId"], "doi": doi, "cle_titre": cle_titre(a["title"], a.get("year")),
                "titre": " ".join(a["title"].split()), "annee": a.get("year") or "",
                "source": source, "lot": chemin.name,
            }
            for a, source, doi in groupe
        ]
    projet.noter_vus(lignes_vus)
    for action, detail, nombre in releves:
        projet.journaliser(action, detail, nombre)
    projet.journaliser("lot", lot.name, len(avec_resume))

    print(f"Lot à trier : {lot} (articles avec résumé : {len(avec_resume)})")
    if sans_resume:
        print(f"Sans résumé, à parcourir par le titre : {len(sans_resume)} "
              f"(fichier {lot.stem}-sans-resume.ris)")
    print(f"Étape suivante : pipelit trier {projet.nom}")
    return 0


# --- trier ---------------------------------------------------------------------
def cmd_trier(args) -> int:
    projet = _projet(args.projet)
    lot = projet.dernier_lot()
    if lot is None:
        sys.exit(f"Aucun lot à trier. Lancer d'abord : pipelit chercher {projet.nom}")
    print("Dans ASReview LAB :")
    print(f"  1. créer un projet et importer le fichier {lot}")
    print("  2. trier : « pertinent » pour garder, « non pertinent » pour écarter")
    print(f"  3. exporter le résultat au format RIS et l'enregistrer dans {projet.tri}")
    print(f"Puis : pipelit garder {projet.nom}")
    if shutil.which("asreview") is None:
        print('\nASReview n\'est pas installé. L\'installer avec : pip install -e ".[tri]"')
        return 1
    return subprocess.call(["asreview", "lab"])


# --- garder --------------------------------------------------------------------
def _dernier_export(projet: Projet) -> Path:
    candidats = [p for p in projet.tri.glob("*") if p.suffix.lower() in (".ris", ".csv")]
    if not candidats:
        for nom in ("Downloads", "Téléchargements"):
            dossier = Path.home() / nom
            if dossier.is_dir():
                candidats += [p for p in dossier.glob("asreview_*")
                              if p.suffix.lower() in (".ris", ".csv")]
        if candidats:  # on en garde une copie dans le projet, pour la trace
            source = max(candidats, key=lambda p: p.stat().st_mtime)
            projet.tri.mkdir(parents=True, exist_ok=True)
            return Path(shutil.copy2(source, projet.tri / source.name))
    if not candidats:
        sys.exit(f"Aucun export ASReview trouvé dans {projet.tri} ni dans les téléchargements.")
    return max(candidats, key=lambda p: p.stat().st_mtime)


def _ouvrir(chemin: Path) -> None:
    if sys.platform == "darwin":
        subprocess.call(["open", str(chemin)])
    elif sys.platform.startswith("win"):
        os.startfile(str(chemin))  # type: ignore[attr-defined]
    else:
        subprocess.call(["xdg-open", str(chemin)])


def cmd_garder(args) -> int:
    projet = _projet(args.projet)
    fichier = Path(args.fichier) if args.fichier else _dernier_export(projet)
    print(f"Export lu : {fichier}")
    couples = ris.lire_export_asreview(fichier)

    deja = {l["doi"] or cle_titre(l["titre"], l["annee"]) for l in _lire_csv(projet.decisions)}

    aujourdhui = date.today().isoformat()
    gardes, lignes, non_vus = [], [], 0
    for fiche, decision in couples:
        if decision == "non_vu":
            non_vus += 1
            continue
        titre, annee = fiche.get("title") or "", fiche.get("year") or ""
        doi = (fiche.get("doi") or "").lower()
        cle = doi or cle_titre(titre, annee)
        if cle in deja:
            continue
        deja.add(cle)
        lignes.append({"date": aujourdhui, "decision": decision, "titre": titre,
                       "annee": annee, "doi": doi})
        if decision == "garde":
            fiche["notes"] = [*(fiche.get("notes") or []), f"Tri ASReview : gardé le {aujourdhui}"]
            gardes.append(fiche)

    if lignes:
        projet.noter_decisions(lignes)
    rejetes = sum(1 for l in lignes if l["decision"] == "rejete")
    print(f"Nouvelles décisions : gardés {len(gardes)}, rejetés {rejetes}. "
          f"Non examinés dans ASReview : {non_vus}.")

    if gardes:
        sortie = _chemin_libre(projet.gardes)
        ris.ecrire(gardes, sortie)
        projet.journaliser("gardes", sortie.name, len(gardes))
        print(f"À importer dans Zotero : {sortie}")
        if args.ouvrir:
            _ouvrir(sortie)
        else:
            print("(ajouter --ouvrir pour l'envoyer directement à Zotero)")

    toutes = _lire_csv(projet.decisions)
    total_gardes = sum(1 for l in toutes if l["decision"] == "garde")
    print(f"Bilan du projet : examinés {len(toutes)}, gardés {total_gardes}, "
          f"rejetés {len(toutes) - total_gardes}.")
    return 0


# --- point d'entrée --------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(
        prog="pipelit", description="Squelette de projet de recherche ; présélection large, tri dans ASReview, retour vers Zotero."
    )
    sous = parseur.add_subparsers(dest="commande", required=True)

    p = sous.add_parser("nouveau", help="créer le dossier d'un projet : une étape par dossier, une note par étape")
    p.add_argument("projet")
    p.set_defaults(fonction=cmd_nouveau)

    p = sous.add_parser("chercher", help="présélection large -> un lot RIS à trier")
    p.add_argument("projet")
    p.add_argument("--essai", action="store_true",
                   help="20 résultats par requête, rien n'est écrit : pour tester les requêtes")
    p.set_defaults(fonction=cmd_chercher)

    p = sous.add_parser("trier", help="ouvrir ASReview LAB sur le dernier lot")
    p.add_argument("projet")
    p.set_defaults(fonction=cmd_trier)

    p = sous.add_parser("garder", help="export ASReview -> articles gardés, prêts pour Zotero")
    p.add_argument("projet")
    p.add_argument("fichier", nargs="?", help="export ASReview (.ris ou .csv) ; par défaut le plus récent")
    p.add_argument("--ouvrir", action="store_true", help="ouvrir le fichier dans Zotero")
    p.set_defaults(fonction=cmd_garder)

    args = parseur.parse_args(argv)
    charger_env(racine_depot())
    return args.fonction(args)


if __name__ == "__main__":
    sys.exit(main())
