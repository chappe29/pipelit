"""Reading and writing the RIS files exchanged with ASReview and Zotero."""

from __future__ import annotations

import ast
import csv
from pathlib import Path

import rispy

# Notes that ASReview adds to its RIS export to record the decision.
NOTE_KEPT = "ASReview_relevant"
NOTE_REJECTED = "ASReview_irrelevant"
NOTE_UNSEEN = "ASReview_not_seen"

RIS_TYPES = {
    "JournalArticle": "JOUR",
    "Review": "JOUR",
    "Conference": "CONF",
    "Book": "BOOK",
    "BookSection": "CHAP",
}


def ris_name(name: str) -> str:
    """"Emi Nakamura" -> "Nakamura, Emi" (the last word is taken as the family name)."""
    name = " ".join(name.split())
    if "," in name or " " not in name:
        return name
    given, family = name.rsplit(" ", 1)
    return f"{family}, {given}"


def paper_to_record(paper: dict, source: str) -> dict:
    """Converts a paper returned by Semantic Scholar into a RIS record."""
    ids = paper.get("externalIds") or {}
    types = paper.get("publicationTypes") or []
    record = {
        "type_of_reference": next((RIS_TYPES[t] for t in types if t in RIS_TYPES), "GEN"),
        "title": " ".join((paper.get("title") or "").split()),
        "authors": [ris_name(a["name"]) for a in paper.get("authors") or [] if a.get("name")],
        "notes": [f"Found by: {source}", f"S2:{paper['paperId']}"],
    }
    if paper.get("abstract"):
        record["abstract"] = " ".join(paper["abstract"].split())
    if paper.get("year"):
        record["year"] = str(paper["year"])
    if paper.get("venue"):
        record["journal_name"] = paper["venue"]
    if ids.get("DOI"):
        record["doi"] = ids["DOI"]
    if paper.get("url"):
        record["urls"] = [paper["url"]]
    return record


class _NoNumber(rispy.RisWriter):
    """Writes records without the "1.", "2."... line that rispy puts before each one."""

    def set_header(self, count):
        return None


def write(records: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        rispy.dump(records, f, implementation=_NoNumber)


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig") as f:
        return list(rispy.load(f, skip_unknown_tags=True))


def _ris_decision(notes: list[str]) -> str:
    text = " ".join(notes)
    if NOTE_KEPT in text:
        return "kept"
    if NOTE_REJECTED in text:
        return "rejected"
    return "unseen"


def _clean_notes(notes: list[str]) -> list[str]:
    marks = (NOTE_KEPT, NOTE_REJECTED, NOTE_UNSEEN)
    return [n for n in notes if n not in marks and not n.startswith("asreview_")]


def _as_list(value: str) -> list[str]:
    value = (value or "").strip()
    if not value:
        return []
    if value.startswith("["):
        try:
            return [str(v) for v in ast.literal_eval(value)]
        except (ValueError, SyntaxError):
            pass
    return [v.strip() for v in value.split(";") if v.strip()]


def read_asreview_export(path: Path) -> list[tuple[dict, str]]:
    """Reads an ASReview export (RIS or CSV) -> list of (RIS record, decision).

    decision is 'kept', 'rejected' or 'unseen'.
    """
    if path.suffix.lower() == ".ris":
        result = []
        for record in read(path):
            notes = record.get("notes") or []
            decision = _ris_decision(notes)
            record["notes"] = _clean_notes(notes)
            result.append((record, decision))
        return result

    if path.suffix.lower() == ".csv":
        result = []
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                raw = (row.get("asreview_label") or row.get("included") or "").strip()
                decision = {"1": "kept", "1.0": "kept", "0": "rejected", "0.0": "rejected"}.get(
                    raw, "unseen"
                )
                record = {"type_of_reference": "GEN", "title": row.get("title") or ""}
                if row.get("abstract"):
                    record["abstract"] = row["abstract"]
                if _as_list(row.get("authors", "")):
                    record["authors"] = _as_list(row["authors"])
                year = (row.get("year") or "").split(".")[0]
                if year:
                    record["year"] = year
                if row.get("doi"):
                    record["doi"] = row["doi"]
                if row.get("url"):
                    record["urls"] = [row["url"]]
                result.append((record, decision))
        return result

    raise ValueError(f"Unrecognised format: {path.name} (expected .ris or .csv)")
