"""Squelette d'un projet de recherche : un dossier par étape, une note par dossier.

Le principe : `PROJET.md` est une carte courte, lue en premier. Chaque dossier
d'étape a sa propre `NOTE.md`, lue seulement quand on y travaille. Chaque étape
se termine par un contrôle fait par le chercheur, pas par l'outil.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

LITTERATURE = "02-litterature"

# (dossier, titre, à quoi sert l'étape, ce qu'on y range, contrôle avant de passer à la suite)
ETAPES = [
    ("01-question", "Question de recherche",
     "Dire en une page ce que le projet cherche à montrer, et pourquoi ce n'est pas déjà fait.",
     ["`question.md` : la question, l'hypothèse, la contribution visée",
      "`idees.md` : pistes écartées et raisons, pour ne pas y revenir"],
     ["La question tient en deux phrases",
      "Je sais quel résultat me ferait changer d'avis"]),
    (LITTERATURE, "Littérature",
     "Rassembler large, trier moi-même au résumé, lire les articles gardés.",
     ["`recherche.yaml` : requêtes et articles fondateurs",
      "`journal.csv`, `vus.csv`, `decisions.csv` : la trace du tri, tenue par `pipelit`",
      "`lots/`, `tri/`, `gardes/` : fichiers de travail, hors de git",
      "`synthese.md` : ma synthèse, écrite après lecture"],
     ["Le tri est fait et le bilan (examinés, gardés, rejetés) est noté",
      "J'ai lu l'introduction et l'identification des articles piliers",
      "`synthese.md` est écrite par moi, puis critiquée par le modèle"]),
    ("03-donnees", "Données",
     "Décrire d'où viennent les données et comment elles sont nettoyées.",
     ["`sources.md` : origine, date d'extraction, conditions d'accès de chaque source",
      "`brut/` : données d'origine, jamais modifiées, hors de git",
      "`propre/` : données nettoyées, régénérées par le code, hors de git",
      "`code/` : scripts de nettoyage"],
     ["Chaque fichier de `propre/` se régénère depuis `brut/` par un script",
      "Les statistiques descriptives ressemblent à ce que j'attendais, ou je sais pourquoi non"]),
    ("04-estimation", "Estimation",
     "Estimer, vérifier la robustesse, garder la trace de ce qui a été essayé.",
     ["`specification.md` : stratégie d'identification, écrite avant de regarder les résultats",
      "`code/` : scripts d'estimation",
      "`resultats/` : tableaux et figures produits par le code",
      "`essais.md` : spécifications essayées et abandonnées"],
     ["Chaque tableau se régénère par un script",
      "Je peux expliquer chaque coefficient principal sans le modèle"]),
    ("05-redaction", "Rédaction",
     "Écrire l'article à partir de ce qui précède.",
     ["`plan.md` : plan et message de chaque section",
      "`article/` : le texte",
      "`retours.md` : commentaires reçus et réponses"],
     ["Chaque chiffre du texte renvoie à un fichier de `04-estimation/resultats/`",
      "Chaque citation correspond à un article gardé à l'étape 2"]),
]

REGLE = ("Règle pour le modèle : il trie, compare et contredit. Il ne lit pas et ne conclut pas "
         "à ma place. Il s'arrête à la fin de chaque étape et attend ma validation.")


def carte(nom: str) -> str:
    lignes = [
        f"# {nom}",
        "",
        "Carte du projet. À lire en premier ; le détail est dans la `NOTE.md` de chaque dossier.",
        "",
        "## Question",
        "",
        "_À écrire : deux phrases._",
        "",
        "## Étapes",
        "",
        "| Étape | Dossier | État | Validée le |",
        "| --- | --- | --- | --- |",
    ]
    for i, (dossier, titre, *_reste) in enumerate(ETAPES, 1):
        lignes.append(f"| {i}. {titre} | [`{dossier}/`]({dossier}/NOTE.md) | à faire | |")
    lignes += [
        "",
        "États possibles : à faire, en cours, validée. Une étape n'est validée que par moi, "
        "une fois le contrôle de sa note coché.",
        "",
        "## Où j'en suis",
        "",
        f"- {date.today().isoformat()} : projet créé.",
        "",
        "## Règles",
        "",
        f"- {REGLE}",
        "- Ne charger que la note du dossier où l'on travaille.",
        "- Toute décision importante est notée ici, datée, en une ligne.",
        "",
    ]
    return "\n".join(lignes)


def note(numero: int, titre: str, but: str, contenu: list[str], controle: list[str]) -> str:
    lignes = [f"# {numero}. {titre}", "", but, "", "## Ce qu'on range ici", ""]
    lignes += [f"- {c}" for c in contenu]
    lignes += ["", "## Contrôle avant de passer à la suite", ""]
    lignes += [f"- [ ] {c}" for c in controle]
    lignes += ["", "Une fois tout coché, mettre l'étape à « validée » dans `../PROJET.md`.",
               "", "## Notes", "", ""]
    return "\n".join(lignes)


def creer(dossier: Path, nom: str) -> list[Path]:
    """Crée ce qui manque, sans jamais écraser un fichier existant. Rend les fichiers créés."""
    crees = []

    def ecrire(chemin: Path, texte: str) -> None:
        if not chemin.exists():
            chemin.parent.mkdir(parents=True, exist_ok=True)
            chemin.write_text(texte, encoding="utf-8")
            crees.append(chemin)

    ecrire(dossier / "PROJET.md", carte(nom))
    for i, (sous, titre, but, contenu, controle) in enumerate(ETAPES, 1):
        ecrire(dossier / sous / "NOTE.md", note(i, titre, but, contenu, controle))
    return crees
