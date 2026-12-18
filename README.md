# pipelit

Un dossier bien rangé pour chaque projet de recherche, et la présélection de la littérature en quatre commandes : recherche large, tri au résumé dans ASReview, retour vers Zotero.

```
recherche.yaml ──chercher──▶ lots/2026-12-17.ris ──trier──▶ ASReview LAB ──garder──▶ gardes/2026-12-17.ris ──▶ Zotero
```

L'outil ne lit rien à ta place. Il rassemble les candidats, retire les doublons et ce que tu as déjà vu, puis te rend la main : c'est toi qui lis chaque résumé et qui décides.

## Un projet, cinq étapes

`pipelit nouveau <projet>` crée un dossier par étape, numéroté dans l'ordre du travail :

```
projets/<projet>/
├── PROJET.md            carte du projet : question, état de chaque étape, décisions datées
├── 01-question/         NOTE.md
├── 02-litterature/      NOTE.md, recherche.yaml, puis la trace du tri
├── 03-donnees/          NOTE.md
├── 04-estimation/       NOTE.md
└── 05-redaction/        NOTE.md
```

- **`PROJET.md` est court et se lit en premier**, par toi comme par un modèle. Il dit où trouver quoi et où en est le projet, ce qui permet de reprendre après trois semaines sans rien réexpliquer.
- **Chaque `NOTE.md`** décrit ce qu'on range dans le dossier et se termine par un contrôle à cocher. Elle ne se lit que quand on travaille dans ce dossier.
- **Une étape n'est validée que par toi.** Le modèle trie, compare et contredit ; il s'arrête à la fin de chaque étape.

Les notes sont des points de départ : modifie-les librement. Relancer `pipelit nouveau` sur un projet existant recrée seulement ce qui manque et n'écrase jamais un fichier.

## Installation

```bash
git clone <adresse du dépôt> && cd pipelit
python -m venv .venv && source .venv/bin/activate    # Windows : .venv\Scripts\activate
pip install -e ".[tri]"                               # installe aussi ASReview LAB
cp .env.example .env                                  # facultatif : clé d'API Semantic Scholar
```

Python 3.10 ou plus récent. Sans clé d'API, la recherche fonctionne mais partage un quota commun à tous les utilisateurs anonymes ; la clé est gratuite.

## Utilisation

| Étape | Commande | Ce qui se passe |
| --- | --- | --- |
| 0 | `pipelit nouveau zoning-tax` | Crée `projets/zoning-tax/` : les cinq étapes, et un `02-litterature/recherche.yaml` à remplir |
| 1 | `pipelit chercher zoning-tax --essai` | Teste les requêtes : 20 résultats chacune, rien n'est écrit |
| 1 | `pipelit chercher zoning-tax` | Écrit un lot `lots/AAAA-MM-JJ.ris` avec les seuls articles jamais proposés |
| 2 | `pipelit trier zoning-tax` | Ouvre ASReview LAB et rappelle quel fichier importer |
| 3 | `pipelit garder zoning-tax --ouvrir` | Lit l'export d'ASReview, écrit les articles gardés et les envoie à Zotero |

Les fichiers cités ci-dessous sont dans `projets/<nom>/02-litterature/`.

### 1. Présélection : `recherche.yaml`

Deux sources, à combiner :

- `requetes` : mots-clés cherchés dans le titre et le résumé. Syntaxe : `"expression exacte"`, `+` (et), `|` (ou), `-` (sauf), `*` (préfixe), parenthèses.
- `graines` : tes articles fondateurs. Pour chacun, l'outil récupère ce qui le cite et ce qu'il cite. C'est souvent plus fiable que les mots-clés.

Relancer `chercher` chaque mois ne te repropose jamais un article déjà vu : la mémoire est dans `vus.csv`.

### 2. Tri dans ASReview LAB

Créer un projet, importer le lot, puis répondre « pertinent » ou « non pertinent ». ASReview apprend de tes réponses et présente d'abord les articles les plus probables ; tu peux t'arrêter quand il ne remonte plus rien d'utile. À la fin, exporter **au format RIS**. Le fichier téléchargé (`asreview_….ris`) est retrouvé automatiquement dans tes téléchargements, ou dans `projets/<nom>/02-litterature/tri/` si tu l'y ranges.

### 3. Retour vers Zotero

`garder --ouvrir` ouvre le fichier des articles gardés avec Zotero, qui propose de l'importer. Choisir la collection du projet. Relancer `garder` après une nouvelle séance de tri n'ajoute que les nouvelles décisions.

La commande affiche le bilan à citer dans une revue de littérature : articles examinés, gardés, rejetés.

## Ce qui est versionné

| Fichier | Rôle | Dans git |
| --- | --- | --- |
| `PROJET.md` et les `NOTE.md` | Carte du projet, contrôles de fin d'étape | oui |
| `02-litterature/recherche.yaml` | Requêtes et articles fondateurs | oui |
| `02-litterature/journal.csv` | Chaque recherche lancée : date, requête, nombre de résultats | oui |
| `02-litterature/vus.csv` | Tous les articles déjà proposés au tri | oui |
| `02-litterature/decisions.csv` | Gardé ou rejeté, article par article | oui |
| `02-litterature/lots/`, `tri/`, `gardes/`, `papers/` | Fichiers de travail avec les résumés et les PDF | non |
| `03-donnees/brut/`, `03-donnees/propre/` | Données | non |

Un `git commit` après chaque séance suffit à rendre la sélection rejouable et datée.

## Limites connues

- **Résumés seulement.** ASReview affiche le titre et le résumé, pas l'introduction : elle se lit ensuite, sur les articles gardés.
- **Articles sans résumé.** Semantic Scholar ne fournit pas le résumé de tous les articles. Ils sont mis à part dans `lots/…-sans-resume.ris`, à parcourir par le titre.
- **Documents de travail.** La couverture de Semantic Scholar est inégale pour les working papers en économie : garder en parallèle les alertes NBER et RePEc.
- **Noms d'auteurs.** Le dernier mot du nom est pris pour le nom de famille (« Jose De Gregorio » devient « Gregorio, Jose De ») : à corriger dans Zotero au contrôle des métadonnées.
- **Export CSV.** Il est accepté, mais perd la revue et les notes : préférer le RIS.

## État des tests

```bash
pip install -e ".[dev,tri]" && pytest
```

Les 13 tests passent avec une API Semantic Scholar simulée et avec le lecteur et l'écrivain RIS d'ASReview 3.2. L'API réelle n'a pas pu être appelée depuis l'environnement où l'outil a été écrit : le premier `pipelit chercher <projet> --essai` est le vrai test.
