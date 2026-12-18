"""A project folder: configuration, memory of papers already seen, log."""

from __future__ import annotations

import csv
import os
import re
import unicodedata
from datetime import date
from pathlib import Path

import yaml

from . import scaffold

TEMPLATE = """\
# Broad search for this project. This file is versioned: it serves as the
# search log and makes the literature review reproducible.

# Period covered (optional). Examples: "2000-", "2010-2024".
years: "2000-"

# Keyword queries, matched against the title and the abstract.
# Syntax: "exact phrase", + (and), | (or), - (not), * (prefix), parentheses.
queries:
  - '"monetary policy" + (surprise* | shock*) + (newspaper* | text*)'

# Seed papers. For each one, pipelit fetches the papers citing it and the papers it cites.
# Accepted identifiers: "DOI:10.xxxx/xxxx", "ARXIV:2101.00001", or the Semantic
# Scholar identifier (40 characters) shown in the paper's URL.
seeds: []
#  - "DOI:10.xxxx/replace-me"

snowball: [citations, references]

# Cap per query and per seed, to keep each batch a reasonable size.
limit: 500
"""


MARKER = Path(scaffold.LITERATURE) / "search.yaml"


def find_project(start: Path | None = None) -> Path | None:
    """Walks up from the current folder to the folder that holds `02-literature/search.yaml`."""
    start = (start or Path.cwd()).resolve()
    for folder in [start, *start.parents]:
        if (folder / MARKER).exists():
            return folder
    return None


def load_env(file: Path) -> None:
    """Reads a simple KEY=value file without an extra dependency. Existing variables win."""
    if not file.is_file():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def title_key(title: str, year) -> str:
    """Deduplication key when the DOI is missing: title without accents or punctuation."""
    raw = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", raw.lower()) + f"|{year or ''}"


class Project:
    def __init__(self, folder: Path | str = "."):
        self.folder = Path(folder).resolve()
        self.name = self.folder.name
        self.map = self.folder / "PROJECT.md"
        self.literature = self.folder / scaffold.LITERATURE
        self.config = self.literature / "search.yaml"
        self.seen = self.literature / "seen.csv"
        self.log_file = self.literature / "log.csv"
        self.decisions = self.literature / "decisions.csv"
        self.batches = self.literature / "batches"
        self.screening = self.literature / "screening"
        self.kept = self.literature / "kept"

    def exists(self) -> bool:
        return self.config.exists()

    def create(self) -> list[Path]:
        """Creates the staged scaffold and the search file. Never overwrites anything."""
        created = scaffold.create(self.folder, self.name)
        for d in (self.batches, self.screening, self.kept):
            d.mkdir(parents=True, exist_ok=True)
        if not self.config.exists():
            self.config.write_text(TEMPLATE, encoding="utf-8")
            created.append(self.config)
        return created

    def read_config(self) -> dict:
        config = yaml.safe_load(self.config.read_text(encoding="utf-8")) or {}
        config.setdefault("queries", [])
        config.setdefault("seeds", [])
        config.setdefault("snowball", ["citations", "references"])
        config.setdefault("limit", 500)
        config.setdefault("years", None)
        return config

    # --- memory of papers already offered for screening --------------------
    def seen_keys(self) -> set[str]:
        keys: set[str] = set()
        if self.seen.exists():
            with open(self.seen, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    keys.update(k for k in (row["s2_id"], row["doi"], row["title_key"]) if k)
        return keys

    def record_seen(self, rows: list[dict]) -> None:
        _append(self.seen, ["s2_id", "doi", "title_key", "title", "year", "source", "batch"], rows)

    # --- log and decisions ---------------------------------------------------
    def log(self, action: str, detail: str, count: int) -> None:
        _append(
            self.log_file,
            ["date", "action", "detail", "count"],
            [{"date": date.today().isoformat(), "action": action, "detail": detail, "count": count}],
        )

    def record_decisions(self, rows: list[dict]) -> None:
        _append(self.decisions, ["date", "decision", "title", "year", "doi"], rows)

    def latest_batch(self) -> Path | None:
        """The most recent batch: by date, then by number (2026-12-17-2 after 2026-12-17)."""
        def order(path: Path):
            day, rest = path.stem[:10], path.stem[11:]
            return day, int(rest) if rest.isdigit() else 1

        batches = [p for p in self.batches.glob("*.ris") if "no-abstract" not in p.name]
        return max(batches, key=order) if batches else None


def _append(path: Path, columns: list[str], rows: list[dict]) -> None:
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        if new:
            writer.writeheader()
        writer.writerows(rows)
