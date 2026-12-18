"""Command line: new, search, screen, keep."""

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
from .project import Project, find_project, load_env, title_key
from .s2 import S2Client, S2Error


def _project(args) -> Project:
    """The project given with --project, otherwise the one the current folder belongs to."""
    if args.project:
        project = Project(args.project)
        if not project.exists():
            sys.exit(f"No pipelit project in {project.folder}. Create it with: pipelit new {args.project}")
        return project
    folder = find_project()
    if folder is None:
        sys.exit("No pipelit project found in this folder or the folders above it.\n"
                 "Move into your project folder, or create one here with: pipelit new")
    return Project(folder)


def _free_path(folder: Path) -> Path:
    """batches/2026-12-17.ris, then 2026-12-17-2.ris if the first one already exists."""
    base = date.today().isoformat()
    number = 1
    while True:
        name = base if number == 1 else f"{base}-{number}"
        if not any(folder.glob(f"{name}.ris")) and not any(folder.glob(f"{name}-no-abstract.ris")):
            return folder / f"{name}.ris"
        number += 1


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# --- new -----------------------------------------------------------------------
def cmd_new(args) -> int:
    project = Project(args.folder)
    existed = project.exists()
    created = project.create()
    if existed and not created:
        print(f"This project already exists and is complete: {project.folder}")
        return 0
    print(f"Project {'completed' if existed else 'created'}: {project.folder}")
    for path in created:
        print(f"  + {path.relative_to(project.folder)}")
    print(f"Read first: {project.map}")
    print(f"For the literature: write your queries and seed papers in {project.config}")
    return 0


# --- search --------------------------------------------------------------------
def cmd_search(args, client: S2Client | None = None) -> int:
    project = _project(args)
    config = project.read_config()
    limit = 20 if args.dry_run else int(config["limit"])
    client = client or S2Client(os.environ.get("S2_API_KEY"))

    found: dict[str, tuple[dict, str]] = {}
    counts: list[tuple[str, str, int]] = []
    try:
        for query in config["queries"]:
            papers = client.search(query, config["years"], limit)
            counts.append(("query", query, len(papers)))
            for p in papers:
                found.setdefault(p["paperId"], (p, f"query {query}"))
        for seed in config["seeds"]:
            for direction in config["snowball"]:
                papers = client.linked(seed, direction, limit)
                counts.append((direction, seed, len(papers)))
                for p in papers:
                    found.setdefault(p["paperId"], (p, f"{direction} of {seed}"))
    except S2Error as error:
        sys.exit(f"Search interrupted: {error}")

    seen = project.seen_keys()
    already_seen = 0
    with_abstract: list[tuple[dict, str, str]] = []
    without_abstract: list[tuple[dict, str, str]] = []
    for paper, source in found.values():
        if not paper.get("title"):
            continue
        doi = ((paper.get("externalIds") or {}).get("DOI") or "").lower()
        keys = {paper["paperId"], doi, title_key(paper["title"], paper.get("year"))} - {""}
        if keys & seen:
            already_seen += 1
            continue
        seen |= keys
        (with_abstract if paper.get("abstract") else without_abstract).append((paper, source, doi))

    for action, detail, count in counts:
        print(f"  {count:>5}  {action}: {detail}")
    print(f"{len(found)} distinct papers found, {already_seen} of them already offered for screening.")

    if args.dry_run:
        print(f"Dry run succeeded. New papers with an abstract: {len(with_abstract)}. Nothing was written.")
        return 0
    if not with_abstract and not without_abstract:
        print("No new paper: no batch created.")
        return 0

    batch = _free_path(project.batches)
    seen_rows = []
    for group, path in ((with_abstract, batch),
                        (without_abstract, batch.with_name(batch.stem + "-no-abstract.ris"))):
        if not group:
            continue
        ris.write([ris.paper_to_record(p, source) for p, source, _ in group], path)
        seen_rows += [
            {
                "s2_id": p["paperId"], "doi": doi, "title_key": title_key(p["title"], p.get("year")),
                "title": " ".join(p["title"].split()), "year": p.get("year") or "",
                "source": source, "batch": path.name,
            }
            for p, source, doi in group
        ]
    project.record_seen(seen_rows)
    for action, detail, count in counts:
        project.log(action, detail, count)
    project.log("batch", batch.name, len(with_abstract))

    print(f"Batch to screen: {batch} (papers with an abstract: {len(with_abstract)})")
    if without_abstract:
        print(f"Without an abstract, to skim by title: {len(without_abstract)} "
              f"(file {batch.stem}-no-abstract.ris)")
    print("Next step: pipelit screen")
    return 0


# --- screen --------------------------------------------------------------------
def cmd_screen(args) -> int:
    project = _project(args)
    batch = project.latest_batch()
    if batch is None:
        sys.exit("No batch to screen. Run first: pipelit search")
    print("In ASReview LAB:")
    print(f"  1. create a project and import the file {batch}")
    print('  2. screen: "relevant" to keep, "irrelevant" to reject')
    print(f"  3. export the result in RIS format and save it in {project.screening}")
    print("Then: pipelit keep")
    if shutil.which("asreview") is None:
        print('\nASReview is not installed. Install it with: pip install asreview')
        return 1
    return subprocess.call(["asreview", "lab"])


# --- keep ----------------------------------------------------------------------
def _latest_export(project: Project) -> Path:
    candidates = [p for p in project.screening.glob("*") if p.suffix.lower() in (".ris", ".csv")]
    if not candidates:
        downloads = Path.home() / "Downloads"
        if downloads.is_dir():
            candidates += [p for p in downloads.glob("asreview_*")
                           if p.suffix.lower() in (".ris", ".csv")]
        if candidates:  # keep a copy in the project, for the record
            source = max(candidates, key=lambda p: p.stat().st_mtime)
            project.screening.mkdir(parents=True, exist_ok=True)
            return Path(shutil.copy2(source, project.screening / source.name))
    if not candidates:
        sys.exit(f"No ASReview export found in {project.screening} or in your downloads.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _open(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.call(["open", str(path)])
    elif sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.call(["xdg-open", str(path)])


def cmd_keep(args) -> int:
    project = _project(args)
    file = Path(args.file) if args.file else _latest_export(project)
    print(f"Export read: {file}")
    pairs = ris.read_asreview_export(file)

    done = {r["doi"] or title_key(r["title"], r["year"]) for r in _read_csv(project.decisions)}

    today = date.today().isoformat()
    kept, rows, unseen = [], [], 0
    for record, decision in pairs:
        if decision == "unseen":
            unseen += 1
            continue
        title, year = record.get("title") or "", record.get("year") or ""
        doi = (record.get("doi") or "").lower()
        key = doi or title_key(title, year)
        if key in done:
            continue
        done.add(key)
        rows.append({"date": today, "decision": decision, "title": title, "year": year, "doi": doi})
        if decision == "kept":
            record["notes"] = [*(record.get("notes") or []), f"ASReview screening: kept on {today}"]
            kept.append(record)

    if rows:
        project.record_decisions(rows)
    rejected = sum(1 for r in rows if r["decision"] == "rejected")
    print(f"New decisions: kept {len(kept)}, rejected {rejected}. "
          f"Not screened in ASReview: {unseen}.")

    if kept:
        output = _free_path(project.kept)
        ris.write(kept, output)
        project.log("kept", output.name, len(kept))
        print(f"To import into Zotero: {output}")
        if args.open:
            _open(output)
        else:
            print("(add --open to send it straight to Zotero)")

    all_rows = _read_csv(project.decisions)
    total_kept = sum(1 for r in all_rows if r["decision"] == "kept")
    print(f"Project tally: screened {len(all_rows)}, kept {total_kept}, "
          f"rejected {len(all_rows) - total_kept}.")
    return 0


# --- entry point -----------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pipelit",
        description="Staged research project folders; broad literature search, "
                    "screening in ASReview, back to Zotero.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name, function, help):
        p = sub.add_parser(name, help=help)
        p.add_argument("-p", "--project", metavar="FOLDER",
                       help="project folder; by default the project the current folder belongs to")
        p.set_defaults(function=function)
        return p

    p = sub.add_parser("new", help="set up a project: one folder per stage, one note per stage")
    p.add_argument("folder", nargs="?", default=".",
                   help="folder to set up, created if missing; the current folder by default")
    p.set_defaults(function=cmd_new)

    p = command("search", cmd_search, "broad search -> a RIS batch to screen")
    p.add_argument("--dry-run", action="store_true",
                   help="20 results per query, nothing is written: to test your queries")

    command("screen", cmd_screen, "open ASReview LAB on the latest batch")

    p = command("keep", cmd_keep, "ASReview export -> kept papers, ready for Zotero")
    p.add_argument("file", nargs="?", help="ASReview export (.ris or .csv); the most recent by default")
    p.add_argument("--open", action="store_true", help="open the file in Zotero")

    args = parser.parse_args(argv)
    if args.command != "new":
        load_env(_project(args).folder / ".env")
    load_env(Path.home() / ".pipelit.env")
    return args.function(args)


if __name__ == "__main__":
    sys.exit(main())
