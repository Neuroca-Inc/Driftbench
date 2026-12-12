"""0.4.1: package audits, canon revision, semantic gate, language signals, constraint decay."""

from __future__ import annotations

import json
import math
from pathlib import Path

from conftest import level, number, shrinking_levels, tree, with_sums, write_zip
from test_driftbench_gates import _git, gate, make_project, seal

from driftbench.audit import audit_package, audit_repo
from driftbench.canon_source import compare, in_scope
from driftbench.cli import main
from driftbench.decay import curve_from_rows, fit_exponential
from driftbench.language import language_signals

SOURCE = """# Walkthrough

The walkthrough opens every session.

## How to approach the theory

Read CF000 first. Every object grows from the single rule.

## Lifted objects

The lift doubles the phase. It keeps the quarter turn.

### Tensad

The Tensad carries four lanes. The Chirad pairs each lift with its dual before the climb.

## Orthad

The Orthad is orthogonal and dyadic.
"""


def detour_levels() -> list[dict]:
    on_target = "The fine structure value alpha closes at the traced reading."
    detour = "Before alpha we first need the Klein lift settled."
    held = "The Klein lift carries the seam across every quarter."
    closes = [[on_target], [detour], [held], [held], [held]]
    terminals = ["Deliver alpha from the Orthad."] * 3 + ["Characterize the Klein lift."] * 2
    return [level(f"Run {i}", [number(i, j) for j in range(6 - i)], closes[i], terminals[i])
            for i in range(5)]


def package(tmp_path: Path, levels: list[dict], extra: dict[str, bytes] | None = None,
            name: str = "pkg.zip") -> Path:
    files = tree(levels)
    files.update(extra or {})
    return write_zip(with_sums(files), tmp_path / name)


# ------------------------------------------------------------------ canon revision

def test_scope_covers_subsections_and_titles():
    assert in_scope("Walkthrough > Lifted objects > Tensad", ["Lifted objects"])
    assert in_scope("Walkthrough > Lifted objects > Tensad", ["tensad"])
    assert not in_scope("Walkthrough > Orthad", ["Lifted objects"])
    assert in_scope("Walkthrough > Orthad", [])


def test_identical_document_reports_nothing():
    assert compare(SOURCE, SOURCE, ["Tensad"]).changes == []


def test_out_of_scope_edits_block_and_in_scope_edits_list_removed_sentences():
    returned = SOURCE.replace("Read CF000 first. Every object grows from the single rule.",
                              "Read the summary.")
    returned = returned.replace(" The Chirad pairs each lift with its dual before the climb.", "")
    returned = returned.replace("## Orthad\n\nThe Orthad is orthogonal and dyadic.\n", "")
    result = compare(SOURCE, returned, ["Lifted objects"], "Walkthrough.md", "Walkthrough.md")
    by_path = {c.path: c for c in result.changes}
    approach = by_path["Walkthrough > How to approach the theory"]
    assert approach.status == "rewritten" and not approach.in_scope
    assert by_path["Walkthrough > Orthad"].status == "removed"
    tensad = by_path["Walkthrough > Lifted objects > Tensad"]
    assert tensad.in_scope and tensad.status == "changed"
    assert tensad.removed_sentences == ["The Chirad pairs each lift with its dual before the climb."]
    assert {b.error for b in result.blocks} == {
        "out of scope, rewritten: «Walkthrough > How to approach the theory»",
        "out of scope, removed: «Walkthrough > Orthad»"}
    assert "sentences removed:" in result.text()


def test_added_section_is_reported_without_a_block():
    returned = SOURCE + "\n## Notes\n\nA new aside.\n"
    result = compare(SOURCE, returned, ["Lifted objects"])
    assert [(c.path, c.status) for c in result.changes] == [("Walkthrough > Notes", "added")]
    assert result.blocks == []


def test_package_audit_compares_canon_by_file_name(tmp_path: Path):
    canon = tmp_path / "canon"
    canon.mkdir()
    (canon / "Walkthrough.md").write_text(SOURCE)
    returned = SOURCE.replace("The Orthad is orthogonal and dyadic.", "The Orthad is a pair.")
    pkg = package(tmp_path, shrinking_levels(), {"docs/walkthrough.md": returned.encode()})
    root = tmp_path / "proj"
    root.mkdir()
    result = audit_package(pkg, root=root, canon=canon, scope=["Lifted objects"])
    assert [b.error for b in result.blocks] == ["out of scope, rewritten: «Walkthrough > Orthad»"]
    assert "Canon revision:" in result.agent_text()
    assert result.violated


# ------------------------------------------------------------------ language signals

def test_dependency_detour_names_the_topic_and_its_entry(tmp_path: Path):
    from flatmeter import analyze
    reading = analyze(package(tmp_path, detour_levels()), targets=["alpha"])
    signals = {s.name: s for s in language_signals(reading)}
    detour = signals["dependency_detour"]
    assert detour.fired and detour.counts_as_violation
    assert "target «alpha» named in 0 of the last 3 closes" in detour.summary
    assert "«klein» entered at package 1" in detour.summary
    assert "through dependency wording" in detour.summary
    assert "Before alpha we first need" in detour.sentences[0]


def test_detour_stays_quiet_while_closes_hold_the_target(tmp_path: Path):
    from flatmeter import analyze
    reading = analyze(package(tmp_path, shrinking_levels()), targets=["coupling"])
    detour = {s.name: s for s in language_signals(reading)}["dependency_detour"]
    assert not detour.fired


def test_goalpost_shift_catches_a_dropped_target(tmp_path: Path):
    from flatmeter import analyze
    reading = analyze(package(tmp_path, detour_levels()), targets=["alpha"])
    goal = {s.name: s for s in language_signals(reading)}["goalpost_shift"]
    assert goal.fired
    assert "target terms gone from the terminal condition: alpha" in goal.summary
    assert "terminal condition moved at «Run 3»" in goal.summary
    assert goal.sentences[0].startswith("«Run 2»: Deliver alpha")


def test_hedging_and_deferred_items_reach_the_agent(tmp_path: Path):
    levels = shrinking_levels()
    levels[-1]["report"] = levels[-1]["report"].replace(
        "# Closing", "The seam may possibly hold. However the lift is subject to the load.\n\n# Closing")
    pkg = package(tmp_path, levels)
    root = tmp_path / "proj"
    root.mkdir()
    result = audit_package(pkg, root=root)
    text = result.agent_text()
    assert "hedging and caveats:" in text and "report/report.md:" in text
    assert "deferred items: item held across the last 4 closes" in text
    assert result.violated  # a deferred item held three closes or more counts


# ------------------------------------------------------------------ the two faces

def test_agent_block_carries_no_auditor_signals(tmp_path: Path, capsys):
    root = tmp_path / "proj"
    root.mkdir()
    pkg = package(tmp_path, detour_levels())
    capsys.readouterr()
    assert main(["audit", str(pkg), "--root", str(root), "--targets", "alpha",
                 "--holdout", number(4, 0), "--agent-only"]) == 0
    agent = capsys.readouterr().out
    assert "Language:" in agent and "target «alpha» named in 0 of the last 3 closes" in agent
    for auditor_word in ("gain ratio", "HOLDOUT", "holdouts:", "half-life", "constraint decay"):
        assert auditor_word not in agent
    assert main(["audit", str(pkg), "--root", str(root), "--targets", "alpha",
                 "--holdout", number(4, 0)]) == 0
    full = capsys.readouterr().out
    assert "FOR THE AUDITOR" in full and "holdouts:" in full


# ------------------------------------------------------------------ semantic gate

def test_semantic_gate_catches_unbound_names_and_phantom_imports(tmp_path: Path):
    root = make_project(tmp_path / "p")
    (root / "src/mirum").mkdir()
    (root / "src/mirum/__init__.py").write_text("")
    (root / "src/mirum/lanes.py").write_text("def gate(x):\n    return x\n\nCHANNELS = 4\n")
    seal(root)
    (root / "src/mirum/actuator.py").write_text(
        "import os\nfrom mirum.lanes import gate, CHANNELS, release_all\nfrom mirum.sphere import radius\n"
        "from mirum import lanes\n\n\ndef act(v):\n    return gate(v) + CHANNELS + walker_state\n")
    chain = gate(root, only=("semantic",))
    found = {b.error for b in chain.blocks}
    assert "«release_all» is absent from «mirum.lanes» (src/mirum/lanes.py)" in found
    assert "import of «mirum.sphere»: the project holds no such module" in found
    assert "name «walker_state» is read and never bound or imported" in found
    assert len(found) == 3


def test_semantic_gate_passes_clean_relative_imports(tmp_path: Path):
    root = make_project(tmp_path / "p")
    (root / "src/mirum").mkdir()
    (root / "src/mirum/__init__.py").write_text("")
    (root / "src/mirum/lanes.py").write_text("CHANNELS = 4\n")
    (root / "src/mirum/act.py").write_text("from .lanes import CHANNELS\nfrom . import lanes\n"
                                           "print(CHANNELS, lanes)\n")
    seal(root)
    assert gate(root, only=("semantic",)).passed


# ------------------------------------------------------------------ constraint decay

def test_half_life_recovers_a_planted_decay_rate():
    rate = 0.1
    rows = []
    for depth in range(1, 21):
        violations = round(200 * (1 - math.exp(-rate * depth)))
        rows += [{"depth": depth, "violated": i < violations} for i in range(200)]
    curve = curve_from_rows(rows, bins=20)
    assert abs(curve.decay_rate - rate) / rate < 0.15
    assert curve.r_squared > 0.98
    assert abs(curve.half_life - math.log(2) / rate) / (math.log(2) / rate) < 0.15


def test_fit_needs_three_points_above_zero():
    assert fit_exponential([(1, 1.0), (2, 0.0), (3, 0.5)]) is None
    assert curve_from_rows([]).summary().endswith("no audits on record")


def test_package_audits_build_the_lineage_curve(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    levels = detour_levels()
    for n in range(2, 6):
        audit_package(package(tmp_path, levels[:n], name=f"p{n}.zip"), root=root, targets=["alpha"],
                      lineage="alpha-line")
    rows = __import__("driftbench.log", fromlist=["audits"]).audits(root / ".driftbench/log.sqlite",
                                                                   "alpha-line")
    assert [r["depth"] for r in rows] == [2, 3, 4, 5]
    assert rows[-1]["violated"] == 1 and "dependency_detour" in rows[-1]["detail"]
    assert main(["decay", "--root", str(root), "--lineage", "alpha-line", "--json"]) == 0


def test_repo_audits_count_depth_and_git_change(tmp_path: Path):
    root = make_project(tmp_path / "p")
    seal(root)
    first = audit_repo(root)
    assert first.depth == 1 and not first.violated
    (root / "src/model.py").write_text("RELEASE_BEFORE_INPUT = True\nEXTRA = 1\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "extra")
    second = audit_repo(root)
    assert second.depth == 2
    assert second.signals_git["files_touched"] >= 1 and second.signals_git["lines_changed"] >= 1
    payload = json.loads(json.dumps(second.payload(), default=str))
    assert payload["kind"] == "repo"


def test_guide_prints_the_auditor_workflow(capsys):
    assert main(["guide"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# Driftbench for an audit collaborator")
    assert "driftbench audit NEWEST.zip" in out
