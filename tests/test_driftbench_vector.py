"""The drift vector: gate-log direction beside flatmeter's lineage magnitude."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import shrinking_levels, tree, with_sums, write_zip
from test_driftbench_gates import gate, make_project, seal

from driftbench.cli import main
from driftbench.config import load_config
from driftbench.vector import direction, read_vector, sparkline


def test_sparkline_scales_to_the_largest_value():
    assert sparkline([0, 1, 2, 4]) == "▁▃▅█"
    assert sparkline([0, 0]) == "▁▁"
    assert sparkline([]) == ""


def test_direction_counts_blocks_by_gate_path_and_section(tmp_path: Path):
    root = make_project(tmp_path / "p")
    seal(root)
    gate(root)
    doc = root / "docs/canon/mirum.md"
    original = doc.read_text()
    doc.write_text(original.replace("Radius sets how strongly", "Radius decides whether"))
    gate(root)
    gate(root)
    doc.write_text(original)
    gate(root)
    d = direction(load_config(root).log_path)
    assert len(d.runs) == 4 and len(d.blocked) == 2
    assert d.by_gate() == {"canon": 2}
    assert d.by_path() == {"docs/canon/mirum.md": 2}
    assert d.by_section() == {"docs/canon/mirum.md «Mirum canon > Sphere actuator»": 2}
    assert d.passing_streak() == 1
    text = "\n".join(d.signals())
    assert "2 of the last 4 gate run(s) blocked; canon 2" in text
    assert "sections the work pushes against" in text


def test_empty_log_reads_as_no_runs(tmp_path: Path):
    d = direction(tmp_path / "absent.sqlite")
    assert d.signals() == ["direction: the gate log holds no runs yet"]


def test_vector_joins_direction_with_flatmeter_magnitude(tmp_path: Path):
    root = make_project(tmp_path / "p")
    seal(root)
    gate(root)
    package = write_zip(with_sums(tree(shrinking_levels())), tmp_path / "lineage.zip")
    vec = read_vector(load_config(root).log_path, package)
    signals = vec.signals()
    assert signals[0].startswith("direction: all 1 gate run(s) passed")
    assert any(s.startswith("magnitude: 5 package(s)") for s in signals)
    assert any(s.startswith("traced gain per run:") for s in signals)
    assert any(s.startswith("gain ratio r = ") and "future tail" in s for s in signals)
    assert "Full lineage reading:" in vec.text()


def test_vector_cli_json(tmp_path: Path, capsys):
    root = make_project(tmp_path / "p")
    seal(root)
    gate(root)
    package = write_zip(with_sums(tree(shrinking_levels())), tmp_path / "lineage.zip")
    capsys.readouterr()
    assert main(["vector", str(package), "--root", str(root), "--json",
                 "--targets", "coupling,load"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["direction"]["runs"] == 1
    assert payload["lineage"]["targets"] == ["coupling", "load"]
    assert payload["magnitude_signals"][0].startswith("magnitude:")


def test_meter_passes_arguments_to_flatmeter(tmp_path: Path, capsys):
    package = write_zip(with_sums(tree(shrinking_levels())), tmp_path / "lineage.zip")
    assert main(["meter", "read", str(package)]) == 0
    assert "Signals for reasoning:" in capsys.readouterr().out
    assert main(["meter", str(package), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["signals"]
