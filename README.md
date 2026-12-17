# pipeline-litterature

Présélection large d'articles, tri au résumé dans ASReview, retour vers Zotero : quatre commandes, un seul terminal.

```
recherche.yaml ──chercher──▶ lots/2026-12-17.ris ──trier──▶ ASReview LAB ──garder──▶ gardes/2026-12-17.ris ──▶ Zotero
```

L'outil ne lit rien à ta place. Il rassemble les candidats, retire les doublons et ce que tu as déjà vu, puis te rend la main : c'est toi qui lis chaque résumé et qui décides.

## Installation

```bash
git clone <adresse du dépôt> && cd pipeline-litterature
python -m venv .venv && source .venv/bin/activate    # Windows : .venv\Scripts\activate
pip install -e ".[tri]"                               # installe aussi ASReview LAB
cp .env.example .env                                  # facultatif : clé d'API Semantic Scholar
```

Python 3.10 ou plus récent. Sans clé d'API, la recherche fonctionne mais partage un quota commun à tous les utilisateurs anonymes ; la clé est gratuite.

## Utilisation

| Étape | Commande | Ce qui se passe |
| --- | --- | --- |
| 0 | `litpipe nouveau zoning-tax` | Crée `projets/zoning-tax/` avec un `recherche.yaml` à remplir |
| 1 | `litpipe chercher zoning-tax --essai` | Teste les requêtes : 20 résultats chacune, rien n'est écrit |
| 1 | `litpipe chercher zoning-tax` | Écrit un lot `lots/AAAA-MM-JJ.ris` avec les seuls articles jamais proposés |
| 2 | `litpipe trier zoning-tax` | Ouvre ASReview LAB et rappelle quel fichier importer |
| 3 | `litpipe garder zoning-tax --ouvrir` | Lit l'export d'ASReview, écrit les articles gardés et les envoie à Zotero |

### 1. Présélection : `recherche.yaml`

Deux sources, à combiner :

- `requetes` : mots-clés cherchés dans le titre et le résumé. Syntaxe : `"expression exacte"`, `+` (et), `|` (ou), `-` (sauf), `*` (préfixe), parenthèses.
- `graines` : tes articles fondateurs. Pour chacun, l'outil récupère ce qui le cite et ce qu'il cite. C'est souvent plus fiable que les mots-clés.

Relancer `chercher` chaque mois ne te repropose jamais un article déjà vu : la mémoire est dans `vus.csv`.

### 2. Tri dans ASReview LAB

Créer un projet, importer le lot, puis répondre « pertinent » ou « non pertinent ». ASReview apprend de tes réponses et présente d'abord les articles les plus probables ; tu peux t'arrêter quand il ne remonte plus rien d'utile. À la fin, exporter **au format RIS**. Le fichier téléchargé (`asreview_….ris`) est retrouvé automatiquement dans tes téléchargements, ou dans `projets/<nom>/tri/` si tu l'y ranges.

### 3. Retour vers Zotero

`garder --ouvrir` ouvre le fichier des articles gardés avec Zotero, qui propose de l'importer. Choisir la collection du projet. Relancer `garder` après une nouvelle séance de tri n'ajoute que les nouvelles décisions.

La commande affiche le bilan à citer dans une revue de littérature : articles examinés, gardés, rejetés.

## Ce qui est versionné

| Fichier | Rôle | Dans git |
| --- | --- | --- |
| `projets/<nom>/recherche.yaml` | Requêtes et articles fondateurs | oui |
| `projets/<nom>/journal.csv` | Chaque recherche lancée : date, requête, nombre de résultats | oui |
| `projets/<nom>/vus.csv` | Tous les articles déjà proposés au tri | oui |
| `projets/<nom>/decisions.csv` | Gardé ou rejeté, article par article | oui |
| `lots/`, `tri/`, `gardes/`, `papers/` | Fichiers de travail avec les résumés et les PDF | non |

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

Les 11 tests passent avec une API Semantic Scholar simulée et avec le lecteur et l'écrivain RIS d'ASReview 3.2. L'API réelle n'a pas pu être appelée depuis l'environnement où l'outil a été écrit : le premier `litpipe chercher <projet> --essai` est le vrai test.
