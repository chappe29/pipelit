# pipelit

A tidy folder for each research project, and literature preselection in four commands: broad search, abstract screening in ASReview, back to Zotero.

```
search.yaml ──search──▶ batches/2026-12-17.ris ──screen──▶ ASReview LAB ──keep──▶ kept/2026-12-17.ris ──▶ Zotero
```

The tool does not read anything for you. It gathers candidates, removes duplicates and what you have already seen, then hands control back: you read each abstract and you decide.

## One project, five stages

`pipelit new <project>` creates one folder per stage, numbered in the order of the work:

```
projects/<project>/
├── PROJECT.md           map of the project: question, status of each stage, dated decisions
├── 01-question/         NOTE.md
├── 02-literature/       NOTE.md, search.yaml, then the screening trail
├── 03-data/             NOTE.md
├── 04-estimation/       NOTE.md
└── 05-writing/          NOTE.md
```

- **`PROJECT.md` is short and read first**, by you and by a language model alike. It says where to find what and where the project stands, so you can pick it up after three weeks without re-explaining anything.
- **Each `NOTE.md`** describes what belongs in the folder and ends with a checklist. It is read only when working in that folder.
- **A stage is validated only by you.** The model sorts, compares and challenges; it stops at the end of each stage.

The notes are starting points: edit them freely. Running `pipelit new` again on an existing project only recreates what is missing and never overwrites a file.

## Installation

```bash
git clone <repository address> && cd pipelit
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[screen]"                            # also installs ASReview LAB
cp .env.example .env                                  # optional: Semantic Scholar API key
```

Python 3.10 or later. Without an API key the search works but shares a quota common to all anonymous users; the key is free.

## Usage

| Step | Command | What happens |
| --- | --- | --- |
| 0 | `pipelit new zoning-tax` | Creates `projects/zoning-tax/`: the five stages, and a `02-literature/search.yaml` to fill in |
| 1 | `pipelit search zoning-tax --dry-run` | Tests the queries: 20 results each, nothing is written |
| 1 | `pipelit search zoning-tax` | Writes a batch `batches/YYYY-MM-DD.ris` with only the papers never offered before |
| 2 | `pipelit screen zoning-tax` | Opens ASReview LAB and reminds you which file to import |
| 3 | `pipelit keep zoning-tax --open` | Reads the ASReview export, writes the kept papers and sends them to Zotero |

The files mentioned below are in `projects/<name>/02-literature/`.

### 1. Preselection: `search.yaml`

Two sources, to combine:

- `queries`: keywords matched against the title and the abstract. Syntax: `"exact phrase"`, `+` (and), `|` (or), `-` (not), `*` (prefix), parentheses.
- `seeds`: your founding papers. For each one, the tool fetches the papers citing it and the papers it cites. This is often more reliable than keywords.

Running `search` again every month never offers you a paper you have already seen: the memory is in `seen.csv`.

### 2. Screening in ASReview LAB

Create a project, import the batch, then answer "relevant" or "irrelevant". ASReview learns from your answers and shows the most likely papers first; you can stop when nothing useful comes up any more. At the end, export **in RIS format**. The downloaded file (`asreview_….ris`) is found automatically in your `Downloads` folder, or in `screening/` if you put it there.

### 3. Back to Zotero

`keep --open` opens the file of kept papers with Zotero, which offers to import it. Choose the project's collection. Running `keep` again after a new screening session only adds the new decisions.

The command prints the tally to report in a literature review: papers screened, kept, rejected.

## What is versioned

| File | Role | In git |
| --- | --- | --- |
| `PROJECT.md` and the `NOTE.md` files | Project map, end-of-stage checks | yes |
| `02-literature/search.yaml` | Queries and seed papers | yes |
| `02-literature/log.csv` | Every search run: date, query, number of results | yes |
| `02-literature/seen.csv` | All papers already offered for screening | yes |
| `02-literature/decisions.csv` | Kept or rejected, paper by paper | yes |
| `02-literature/batches/`, `screening/`, `kept/`, `papers/` | Working files with abstracts and PDFs | no |
| `03-data/raw/`, `03-data/clean/` | Data | no |

One `git commit` after each session is enough to make the selection reproducible and dated.

## Known limitations

- **Abstracts only.** ASReview shows the title and the abstract, not the introduction: read it afterwards, for the papers you keep.
- **Papers without an abstract.** Semantic Scholar does not provide the abstract of every paper. They are set aside in `batches/…-no-abstract.ris`, to skim by title.
- **Working papers.** Semantic Scholar's coverage of working papers in economics is uneven: keep NBER and RePEc alerts running in parallel.
- **Author names.** The last word of a name is taken as the family name ("Jose De Gregorio" becomes "Gregorio, Jose De"): fix it in Zotero when checking metadata.
- **CSV export.** It is accepted, but loses the journal and the notes: prefer RIS.

## Test status

```bash
pip install -e ".[dev,screen]" && pytest
```

The 13 tests run against a simulated Semantic Scholar API; one of them uses ASReview's own RIS reader and writer and is skipped when ASReview is not installed. The real API has not been called from the environment where the tool was written: your first `pipelit search <project> --dry-run` is the real test.
