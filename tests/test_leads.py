"""Open, obstacle and deferred items, their beacon queries, and the queries command."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from conftest import tree, with_sums, write_dir, write_zip
from flatmeter.cli import main
from flatmeter.items import carries_traced_number, classify, find_items, plain_text, traced_prefixes
from flatmeter.leads import collect
from flatmeter.lineage import load_lineage
from flatmeter.queries import ladder, load_vocabulary
from flatmeter.text import data_keys

NO_DATA: set[str] = set()


@pytest.mark.parametrize("sentence", [
    "Equating their coefficients requires an additional material action identity.",
    "The remaining physical measurement is the signed work conjugate to the radius controls.",
    "A physical source law would distinguish the two completions.",
    "Without an absolute actuator readout, the comparison lets both coefficients move together.",
    "The independent signed load on the actuator remains the normalization question.",
])
def test_deferred_items(sentence):
    assert classify(sentence, NO_DATA) == "deferred"


@pytest.mark.parametrize("sentence", [
    "Both tests reject the proposed calibration.",
    "The moving-mark tests yield no consistent positive magnetic coefficient.",
    "The material-cap system remains inconsistent before the radius hypotheses.",
    "Zero independent actuator work does not hold across cuts.",
])
def test_obstacle_items(sentence):
    assert classify(sentence, NO_DATA) == "obstacle"


@pytest.mark.parametrize("sentence", [
    "The sign of the winding sector is unknown.",
    "The cover leaves a free coefficient in the relative field.",
])
def test_open_items(sentence):
    assert classify(sentence, NO_DATA) == "open"


@pytest.mark.parametrize("sentence", [
    "The clock reaction gives the required force at the seal.",
    "The force needed for this preservation acts along the ray.",
    "In the load convention these would separately demand two signs.",
    "The construction needs no fitted disk radius or readout measurement.",
    "In the two-radius test the end tip remains fixed and both conventions agree.",
    "Carry the work without refitting through the admissions and seals.",
    "All 2,099 independent differences and all five pointed discrepancies vanish.",
    "Field discrepancies are 6.45 × 10⁻¹⁵ and 1.94 × 10⁻¹⁵ in the Gram norm.",
    "If either test fails, the next carrier and more guard places are used.",
    "The overlap discrepancy in each Cartesian component is",
    "Open the exact packet records in restart.json.",
    "The ledger applies the open-geodesic Berry derivative to each pair.",
])
def test_statements_that_carry_no_item(sentence):
    assert classify(sentence, NO_DATA) is None


def test_a_traced_number_turns_a_pending_sentence_into_a_result():
    sentence = "The bound requires the value 0.7278475 from the balance table."
    assert classify(sentence, NO_DATA) == "deferred"
    assert classify(sentence, traced_prefixes(data_keys("v\n0.7278475\n"))) is None


@pytest.mark.parametrize("printed, key, found", [
    ("reads 0.3144 here", "314366", True),      # rounded to four digits
    ("reads 0.3143 here", "314366", True),      # cut to four digits
    ("reads 0.31 here", "310000", False),       # too short to trace
    ("charge 2.68199571e−5 at Q46", "268200", True),
    ("charge 2.68199571 × 10⁻⁵ at Q46", "268200", True),
    ("reads 0.4444 here", "314366", False),
])
def test_number_tracing(printed, key, found):
    assert carries_traced_number(printed, traced_prefixes({key})) is found


def test_math_keeps_its_numbers_for_tracing():
    text = plain_text("x.md", "The bound requires $w = 0.7278475$ from the table.\n")
    assert "0.7278475" in text
    assert classify(text.strip(), traced_prefixes(data_keys("0.7278475"))) is None


def _package(tmp_path: Path, extra: dict[str, str]) -> Path:
    levels = [
        {"title": "Run 0", "terminal": "", "data": {"results/v.csv": "v\n0.5\n"},
         "report": "# Run 0\n\nThe contact vertex requires a material action identity.\n"},
        {"title": "Run 1", "terminal": "", "data": {"results/v.csv": "v\n0.7278475\n"},
         "report": ("---\ntitle: The seal obstruction\n---\n\n# Run 1\n\n"
                    "The contact vertex still requires a material action identity. "
                    "Both holdouts reject the proposed calibration. "
                    "The bound requires the value 0.7278475 from the table.\n\n"
                    "# Closing\n\nThe sign of the winding sector is unknown.\n")},
    ]
    files = tree(levels)
    files.update({rel: body.encode() for rel, body in extra.items()})
    return write_dir(with_sums(files), tmp_path / "pkg")


def test_find_items_reads_owned_prose_and_skips_inputs(tmp_path):
    pkg = _package(tmp_path, {
        "cover/DERIVATION.md": "The radius actuator would determine the boundary covector.\n",
        "memories.md": "The memory note requires a calibration identity.\n",
        "cover/sources/paper.md": "This source requires a derivation of the law.\n",
    })
    items, files_read = find_items(pkg, load_lineage(pkg))
    found = {(it.kind, it.source) for it in items}
    assert ("deferred", "cover/DERIVATION.md") in found
    assert ("obstacle", "report/report.md") in found
    assert not any(it.source.endswith(("memories.md", "paper.md")) for it in items)
    assert not any(it.source.startswith("parent/") for it in items)
    assert not any("title" in it.sentence.lower() for it in items)
    assert not any("0.7278475" in it.sentence for it in items)
    assert files_read == 2


def test_find_items_sets_aside_carried_standards(tmp_path):
    pkg = _package(tmp_path, {
        "custody/standards/01_RUN_PROTOCOL.md": "A failed test is information about the object. The open rung keeps its miss.\n",
        "cover/DERIVATION.md": "The radius actuator would determine the boundary covector.\n",
    })
    items, _ = find_items(pkg, load_lineage(pkg))
    assert not any("standards/" in it.source for it in items)
    assert any(it.source == "cover/DERIVATION.md" for it in items)


def test_items_carry_recurrence_and_closing_marks(tmp_path):
    pkg = _package(tmp_path, {})
    items, _ = find_items(pkg, load_lineage(pkg))
    vertex = next(it for it in items if "vertex" in it.sentence)
    winding = next(it for it in items if "winding" in it.sentence)
    assert vertex.seen_before == 1
    assert winding.in_close and winding.kind == "open"


def test_ladder_is_balanced_deduplicated_and_translated(tmp_path):
    pkg = _package(tmp_path, {})
    leads = collect(pkg)
    for item in leads.items:
        assert item.queries
        assert len(item.queries) == len(set(item.queries))
        for query in item.queries:
            assert query.count('"') % 2 == 0
            assert query == query.lower()
    winding = next(it for it in leads.items if "winding" in it.sentence)
    assert any("monodromy" in q for q in winding.queries)
    assert len(leads.batch) == len(set(leads.batch))


def test_vocabulary_file_merges_over_the_default(tmp_path):
    extra = tmp_path / "vocab.json"
    extra.write_text(json.dumps({"vertex": ["wall vertex"], "_about": "local terms"}))
    vocab = load_vocabulary(extra)
    assert vocab["vertex"] == ["wall vertex"] and "_about" not in vocab
    assert "winding" in vocab
    assert load_vocabulary(extra, use_default=False).keys() == {"vertex"}


def test_ladder_holds_named_works(tmp_path):
    from flatmeter.items import Item
    item = Item(kind="deferred", sentence="", source="x.md",
                terms=["record", "fiber", "criterion"],
                phrases=["Domesticating Chaos", "record fiber criterion"])
    queries = ladder(item, {})
    assert queries[0].startswith('"domesticating chaos"')


def test_queries_command_writes_the_batch_file(tmp_path, capsys):
    pkg = write_zip(with_sums(tree([
        {"title": "Run 0", "terminal": "", "data": {},
         "report": "# Run 0\n\nThe contact vertex requires a material action identity.\n"},
    ])), tmp_path / "pkg.zip")
    out = tmp_path / "leads" / "queries.txt"
    assert main(["queries", str(pkg), "--beacon-out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "beacon queries:" in text and f"batch --file {out}" in text
    lines = out.read_text().splitlines()
    assert lines and all(lines)
    assert main(["queries", str(pkg), "--json", "--kinds", "deferred"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["batch"] == lines
    assert {it["kind"] for it in payload["items"]} == {"deferred"}


def test_queries_command_reports_argument_errors(tmp_path, capsys):
    pkg = write_zip(with_sums(tree([
        {"title": "Run 0", "terminal": "", "data": {}, "report": "# Run 0\n\nText.\n"}])),
        tmp_path / "pkg.zip")
    assert main(["queries", str(pkg), "--kinds", "stalled"]) == 2
    assert main(["queries", str(pkg), "--export"]) == 2
    assert capsys.readouterr().err.count("flatmeter:") == 2


def test_read_carries_a_leads_signal(lineage_zip, capsys):
    assert main(["read", str(lineage_zip)]) == 0
    assert "leads:" in capsys.readouterr().out


def _beacon_available() -> bool:
    source = os.environ.get("BEACON_SRC")
    if source and source not in sys.path:
        sys.path.insert(0, source)
    return importlib.util.find_spec("beacon") is not None


@pytest.mark.skipif(not _beacon_available(), reason="beacon is absent; set BEACON_SRC to a checkout")
def test_beacon_runs_every_query(tmp_path, capsys):
    from beacon.index import BeaconIndex

    corpus = tmp_path / "corpus"
    (corpus / "papers").mkdir(parents=True)
    (corpus / "papers" / "wall.md").write_text(
        "The wall mode supplies a contact vertex through the material action identity.\n")
    (corpus / "papers" / "sheet.md").write_text(
        "The monodromy register counts each winding sector sheet by sheet.\n")
    BeaconIndex(corpus).rebuild()
    pkg = _package(tmp_path, {})
    assert main(["queries", str(pkg), "--beacon-root", str(corpus), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["hits"]) == len(payload["batch"])
    assert not [h for h in payload["hits"] if h.get("error")]
    paths = {hit["path"] for result in payload["hits"] for hit in result["hits"]}
    assert any(p.endswith("wall.md") for p in paths)
    assert any(p.endswith("sheet.md") for p in paths)
    assert main(["queries", str(pkg), "--beacon-root", str(corpus), "--export",
                 "--skip-path", "sheet"]) == 0
    out = capsys.readouterr().out
    assert "beacon exports:" in out and "sheet.md" not in out


def test_missing_beacon_index_is_reported(tmp_path, capsys):
    if not _beacon_available():
        pytest.skip("beacon is absent; set BEACON_SRC to a checkout")
    pkg = _package(tmp_path, {})
    (tmp_path / "empty").mkdir()
    assert main(["queries", str(pkg), "--beacon-root", str(tmp_path / "empty")]) == 2
    assert "beacon --root" in capsys.readouterr().err


def _lead_package(tmp_path: Path) -> Path:
    report = ("# Run\n\n"
              "The radius actuator work requires an absolute endpoint measurement. "
              "Without an absolute radius actuator readout, the endpoint work stays unpriced. "
              "The radius actuator endpoint work remains the normalization question. "
              "Equating the contact coefficients requires a material vertex identity. "
              "The sign of the winding sector is unknown.\n")
    files = tree([{"title": "Run", "terminal": "", "data": {}, "report": report}])
    return write_dir(with_sums(files), tmp_path / "pkg")


def test_suggest_merges_items_about_one_object(tmp_path):
    from flatmeter.suggest import suggest
    picks = suggest(collect(_lead_package(tmp_path)), top=8, per_lead=2)
    actuator = next(s for s in picks if "actuator" in s.sentence)
    assert actuator.members == 3
    assert len(picks) == 3
    assert all(1 <= len(s.queries) <= 2 for s in picks)
    every = [q for s in picks for q in s.queries]
    assert len(every) == len(set(every))
    assert all('"' in q for q in every)


def test_suggest_command_prints_copyable_beacon_lines(tmp_path, capsys):
    import shlex
    pkg = _lead_package(tmp_path)
    out = tmp_path / "suggest.txt"
    assert main(["suggest", str(pkg), "--root", "~/corpus", "--beacon-out", str(out),
                 "--top", "2"]) == 0
    text = capsys.readouterr().out
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("beacon --root")]
    assert lines and all(ln.startswith("beacon --root ~/corpus search '") for ln in lines)
    queries = [shlex.split(ln)[-1] for ln in lines]
    assert out.read_text().splitlines() == queries
    assert "run all: beacon --root ~/corpus batch --file" in text
    assert main(["suggest", str(pkg), "--json", "--per-lead", "1"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert all(len(s["queries"]) == 1 for s in payload["suggestions"])
    assert main(["suggest", str(pkg), "--top", "0"]) == 2


def test_read_appends_suggestions_on_request(tmp_path, capsys):
    pkg = _lead_package(tmp_path)
    assert main(["read", str(pkg), "--suggest", "2"]) == 0
    text = capsys.readouterr().out
    assert "Signals for reasoning:" in text and "Suggested beacon queries" in text
    assert main(["read", str(pkg), "--suggest", "2", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["suggestions"]) == 2
