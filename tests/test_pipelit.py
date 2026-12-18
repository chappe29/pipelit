"""Tests without network access: the Semantic Scholar API is simulated."""

import argparse
import csv

import pytest

from pipelit import cli, ris
from pipelit.project import Project, title_key
from pipelit.s2 import S2Client, S2Error


class Response:
    def __init__(self, code, content=None):
        self.status_code, self._content, self.text = code, content or {}, str(content)

    def json(self):
        return self._content


class FakeSession:
    """Replays a list of responses and remembers the calls received."""

    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, dict(params or {}), dict(headers or {})))
        return self.responses.pop(0)


def paper(i, abstract=True, doi=True):
    return {
        "paperId": f"{i:040d}",
        "title": f"Monetary policy surprises, part {i}",
        "abstract": f"We study surprises number {i}." if abstract else None,
        "authors": [{"authorId": "1", "name": "Emi Nakamura"}, {"authorId": "2", "name": "Jón Steinsson"}],
        "year": 2018,
        "venue": "Quarterly Journal of Economics",
        "externalIds": {"DOI": f"10.1000/test.{i}"} if doi else {},
        "publicationTypes": ["JournalArticle"],
        "url": f"https://www.semanticscholar.org/paper/{i:040d}",
    }


def client(responses, **kw):
    session = FakeSession(responses)
    return S2Client(session=session, pause=0, sleep=lambda s: None, **kw), session


# --- API client ---------------------------------------------------------------
def test_search_follows_pagination():
    c, session = client([
        Response(200, {"total": 3, "token": "next", "data": [paper(1), paper(2)]}),
        Response(200, {"total": 3, "token": None, "data": [paper(3)]}),
    ])
    results = c.search('"monetary policy"', years="2000-")
    assert [p["paperId"][-1] for p in results] == ["1", "2", "3"]
    assert session.calls[0][0].endswith("/paper/search/bulk")
    assert session.calls[0][1]["year"] == "2000-"
    assert session.calls[1][1]["token"] == "next"


def test_search_retries_after_a_429_and_sends_the_key():
    c, session = client([Response(429), Response(200, {"data": [paper(1)]})], api_key="secret")
    assert len(c.search("x")) == 1
    assert session.calls[0][2] == {"x-api-key": "secret"}


def test_search_gives_up_with_a_clear_message():
    c, _ = client([Response(429)] * 3, attempts=3)
    with pytest.raises(S2Error, match="Rate limit"):
        c.search("x")


def test_citations_skip_unresolved_references():
    c, session = client([
        Response(200, {"offset": 0, "data": [{"citingPaper": paper(1)}, {"citingPaper": {"paperId": None}}]}),
    ])
    assert len(c.linked("DOI:10.1/x", "citations")) == 1
    assert session.calls[0][0].endswith("/paper/DOI:10.1/x/citations")


# --- RIS ------------------------------------------------------------------------
def test_ris_name():
    assert ris.ris_name("Emi Nakamura") == "Nakamura, Emi"
    assert ris.ris_name("Refet S. Gürkaynak") == "Gürkaynak, Refet S."
    assert ris.ris_name("Nakamura, Emi") == "Nakamura, Emi"


def test_ris_record_round_trips(tmp_path):
    path = tmp_path / "batch.ris"
    ris.write([ris.paper_to_record(paper(1), "query test")], path)
    (record,) = ris.read(path)
    assert record["title"] == "Monetary policy surprises, part 1"
    assert record["authors"] == ["Nakamura, Emi", "Steinsson, Jón"]
    assert record["abstract"].startswith("We study")
    assert record["doi"] == "10.1000/test.1"
    assert record["type_of_reference"] == "JOUR"


# --- commands, end to end ---------------------------------------------------------
@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    p = Project(tmp_path)
    p.create()
    p.config.write_text(
        'years: "2000-"\nqueries: ["surprises"]\nseeds: ["DOI:10.1/x"]\n'
        "snowball: [citations]\nlimit: 50\n", encoding="utf-8")
    return p


def run_search(responses):
    c, _ = client(responses)
    return cli.cmd_search(argparse.Namespace(project=None, dry_run=False), client=c)


def test_search_deduplicates_and_never_offers_twice(project):
    duplicate = paper(2) | {"paperId": "f" * 40}  # same DOI, other identifier
    run_search([
        Response(200, {"data": [paper(1), paper(2), paper(3, abstract=False)]}),
        Response(200, {"data": [{"citingPaper": duplicate}, {"citingPaper": paper(4)}]}),
    ])
    (batch,) = [p for p in project.batches.glob("*.ris") if "no-abstract" not in p.name]
    assert len(ris.read(batch)) == 3  # 1, 2, 4
    assert len(ris.read(batch.with_name(batch.stem + "-no-abstract.ris"))) == 1
    assert len(list(csv.DictReader(open(project.seen, encoding="utf-8")))) == 4

    # Second run: only one genuinely new paper.
    run_search([
        Response(200, {"data": [paper(1), paper(5)]}),
        Response(200, {"data": []}),
    ])
    batches = [p for p in project.batches.glob("*.ris") if "no-abstract" not in p.name]
    assert len(batches) == 2
    assert project.latest_batch().name.endswith("-2.ris")  # the day's second batch is the latest
    assert len(ris.read(project.latest_batch())) == 1


def test_dry_run_writes_nothing(project):
    c, _ = client([Response(200, {"data": [paper(1)]}), Response(200, {"data": []})])
    cli.cmd_search(argparse.Namespace(project=None, dry_run=True), client=c)
    assert not project.seen.exists() and not list(project.batches.glob("*.ris"))


def export_like_asreview(batch, output, labels):
    """Writes the export with ASReview's own RIS reader and writer."""
    asreview_ris = pytest.importorskip("asreview.data.ris")
    import pandas as pd

    df = asreview_ris.RISReader.read_data(batch)
    df["asreview_label"] = pd.Series(labels, dtype="object")  # None stays None
    asreview_ris.RISWriter.write_data(df, output)


def test_keep_filters_the_asreview_export(project, capsys):
    run_search([
        Response(200, {"data": [paper(1), paper(2), paper(3)]}),
        Response(200, {"data": []}),
    ])
    batch = project.latest_batch()
    export = project.screening / "asreview_export.ris"
    export_like_asreview(batch, export, [1, 0, None])

    cli.cmd_keep(argparse.Namespace(project=None, file=None, open=False))
    (kept,) = project.kept.glob("*.ris")
    (record,) = ris.read(kept)
    assert record["title"].endswith("part 1")
    assert not any("ASReview_" in n or n.startswith("asreview_") for n in record["notes"])
    assert any(n.startswith("ASReview screening") for n in record["notes"])
    decisions = list(csv.DictReader(open(project.decisions, encoding="utf-8")))
    assert [d["decision"] for d in decisions] == ["kept", "rejected"]
    assert "screened 2, kept 1, rejected 1" in capsys.readouterr().out

    # Running again on the same export creates no duplicate and no new file.
    cli.cmd_keep(argparse.Namespace(project=None, file=None, open=False))
    assert len(list(project.kept.glob("*.ris"))) == 1
    assert len(list(csv.DictReader(open(project.decisions, encoding="utf-8")))) == 2


def test_keep_without_asreview_installed(project, capsys):
    """Same path as above, with a hand-written RIS export carrying ASReview's notes."""
    export = project.screening / "asreview_export.ris"
    records = []
    for i, mark in ((1, ris.NOTE_KEPT), (2, ris.NOTE_REJECTED), (3, ris.NOTE_UNSEEN)):
        record = ris.paper_to_record(paper(i), "query test")
        record["notes"].append(mark)
        records.append(record)
    ris.write(records, export)

    cli.cmd_keep(argparse.Namespace(project=None, file=None, open=False))
    (kept,) = project.kept.glob("*.ris")
    (record,) = ris.read(kept)
    assert record["title"].endswith("part 1")
    assert "screened 2, kept 1, rejected 1" in capsys.readouterr().out


def test_keep_also_reads_a_csv_export(project):
    export = project.screening / "asreview_export.csv"
    with open(export, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["title", "abstract", "authors", "year", "doi", "asreview_label"])
        w.writeheader()
        w.writerow({"title": "A", "abstract": "x", "authors": "['Nakamura, Emi']", "year": "2018",
                    "doi": "10.1/a", "asreview_label": "1"})
        w.writerow({"title": "B", "abstract": "y", "authors": "", "year": "2019", "doi": "",
                    "asreview_label": "0"})
        w.writerow({"title": "C", "abstract": "z", "authors": "", "year": "", "doi": "",
                    "asreview_label": ""})
    pairs = ris.read_asreview_export(export)
    assert [d for _, d in pairs] == ["kept", "rejected", "unseen"]
    assert pairs[0][0]["authors"] == ["Nakamura, Emi"]


def test_title_key_ignores_accents_and_punctuation():
    assert title_key("Politique monétaire : chocs !", 2020) == title_key("politique monetaire chocs", 2020)


# --- project scaffold --------------------------------------------------------------
def test_new_sets_up_the_current_folder_without_overwriting(tmp_path, monkeypatch, capsys):
    (tmp_path / "README.md").write_text("my own project", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["new"]) == 0
    p = Project(tmp_path)
    assert p.exists() and p.config == tmp_path / "02-literature" / "search.yaml"
    for folder in ("01-question", "02-literature", "03-data", "04-estimation", "05-writing"):
        assert (tmp_path / folder / "NOTE.md").exists()
        assert f"{folder}/NOTE.md" in p.map.read_text(encoding="utf-8")
    assert "batches/" in (tmp_path / "02-literature" / ".gitignore").read_text(encoding="utf-8")
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "my own project"

    p.map.write_text("my map", encoding="utf-8")
    (tmp_path / "03-data" / "NOTE.md").unlink()
    cli.main(["new"])
    assert p.map.read_text(encoding="utf-8") == "my map"
    assert (tmp_path / "03-data" / "NOTE.md").exists()
    cli.main(["new"])
    assert "complete" in capsys.readouterr().out.splitlines()[-1]


def test_new_can_create_a_named_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["new", "rentals"]) == 0
    assert (tmp_path / "rentals" / "PROJECT.md").exists()
    assert "# rentals" in (tmp_path / "rentals" / "PROJECT.md").read_text(encoding="utf-8")


def test_commands_find_the_project_from_a_subfolder(project, monkeypatch, capsys):
    monkeypatch.chdir(project.folder / "04-estimation")
    with pytest.raises(SystemExit, match="No batch to screen"):
        cli.main(["screen"])


def test_commands_fail_clearly_outside_a_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="No pipelit project found"):
        cli.main(["search", "--dry-run"])
