"""The gate chain on small synthetic projects built on the fly."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from driftbench.chain import run_chain
from driftbench.cli import main
from driftbench.config import load_config
from driftbench.lock import build_lock, sha256, write_lock
from driftbench.markdown import sections
from driftbench.tree import WorkTree

SRC = str(Path(__file__).resolve().parents[1] / "src")

CANON = """# Mirum canon

The runtime holds its connectome as relations between neurons.

## Lanes and channels

Touching the actuator causes no output by itself. Lanes and channels gate every release.

## Sphere actuator

Radius sets how strongly an output is sent.

```python
# a fenced heading stays body text
## not a heading
```
"""

INVARIANT = """import sys
from pathlib import Path
text = Path("src/model.py").read_text()
sys.exit(0 if "RELEASE_BEFORE_INPUT = True" in text else 1)
"""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "commit.gpgsign=false", *args],
                          capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=SRC))


def make_project(root: Path, git: bool = True, invariants: bool = True) -> Path:
    (root / "docs/canon").mkdir(parents=True)
    (root / "docs/canon/mirum.md").write_text(CANON)
    (root / "docs/canon/axioms.txt").write_text("CF000\n")
    (root / "src").mkdir()
    (root / "src/model.py").write_text("RELEASE_BEFORE_INPUT = True\n")
    (root / "tests/invariants").mkdir(parents=True)
    (root / "tests/invariants/check_release.py").write_text(INVARIANT)
    config = {"canon": ["docs/canon/**", "tests/invariants/**"], "syntax": ["**/*.py", "**/*.json"]}
    if invariants:
        config["invariants"] = [{"name": "release", "run": [sys.executable, "tests/invariants/check_release.py"],
                                 "paths": ["tests/invariants/**"], "timeout": 60}]
    (root / "driftbench.json").write_text(json.dumps(config, indent=2))
    if git:
        _git(root, "init", "-q")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "init")
    return root


def seal(root: Path) -> str:
    cfg = load_config(root)
    return write_lock(cfg.lock_path, build_lock(WorkTree(cfg), cfg))


def gate(root: Path, **kw):
    return run_chain(load_config(root), **kw)


def errors(chain) -> list[str]:
    return [b.error for b in chain.blocks]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = make_project(tmp_path / "proj")
    seal(root)
    return root


def test_sections_name_each_heading_and_skip_fenced_headings():
    found = sections(CANON)
    assert [s.path for s in found] == ["Mirum canon", "Mirum canon > Lanes and channels",
                                       "Mirum canon > Sphere actuator"]
    assert [s.line for s in found] == [1, 5, 9]


def test_duplicate_headings_get_unique_paths():
    found = sections("# A\n\nx\n\n# A\n\ny\n")
    assert [s.path for s in found] == ["A", "A #2"]


def test_clean_tree_passes(project: Path):
    chain = gate(project)
    assert chain.passed, chain.text()
    assert [r.gate for r in chain.results] == ["canon", "syntax", "semantic", "invariants"]


def test_removed_section_is_named_with_its_locked_line(project: Path):
    doc = project / "docs/canon/mirum.md"
    text = doc.read_text()
    start = text.index("## Lanes and channels")
    end = text.index("## Sphere actuator")
    doc.write_text(text[:start] + text[end:])
    chain = gate(project)
    assert not chain.passed
    block = chain.blocks[0]
    assert block.gate == "canon" and block.path == "docs/canon/mirum.md" and block.line == 5
    assert "section removed: «Mirum canon > Lanes and channels»" in block.error


def test_rewritten_section_names_only_that_section(project: Path):
    doc = project / "docs/canon/mirum.md"
    doc.write_text(doc.read_text().replace("Radius sets how strongly", "Radius decides whether"))
    chain = gate(project)
    assert errors(chain) == ["section rewritten: «Mirum canon > Sphere actuator»"]


def test_added_section_blocks(project: Path):
    doc = project / "docs/canon/mirum.md"
    doc.write_text(doc.read_text() + "\n## Cleanup notes\n\nsimplified\n")
    assert "section added: «Mirum canon > Cleanup notes»" in errors(gate(project))


def test_deleted_and_changed_plain_files_block(project: Path):
    (project / "docs/canon/axioms.txt").write_text("CF001\n")
    (project / "tests/invariants/check_release.py").unlink()
    chain = gate(project, run_all=True)
    found = {(b.path, b.error) for b in chain.blocks}
    assert ("docs/canon/axioms.txt", "canon file changed") in found
    assert ("tests/invariants/check_release.py", "canon file deleted") in found


def test_file_added_inside_canon_blocks(project: Path):
    (project / "docs/canon/new.md").write_text("# New\n")
    chain = gate(project)
    assert ("docs/canon/new.md", "file added inside canon") in {(b.path, b.error) for b in chain.blocks}


def test_config_edit_is_a_canon_change(project: Path):
    cfg_path = project / "driftbench.json"
    raw = json.loads(cfg_path.read_text())
    raw["canon"] = []
    cfg_path.write_text(json.dumps(raw))
    chain = gate(project)
    assert ("driftbench.json", "canon file changed") in {(b.path, b.error) for b in chain.blocks}


def test_weakened_invariant_command_blocks(project: Path):
    cfg_path = project / "driftbench.json"
    raw = json.loads(cfg_path.read_text())
    raw["invariants"][0]["run"] = [sys.executable, "-c", "pass"]
    cfg_path.write_text(json.dumps(raw))
    chain = gate(project, run_all=True)
    assert "invariant suite «release» differs from its sealed form" in errors(chain)


def test_lock_pin_mismatch_blocks_before_any_comparison(project: Path):
    cfg = load_config(project)
    pin = sha256(cfg.lock_path.read_bytes())
    lock = json.loads(cfg.lock_path.read_text())
    lock["files"].pop("docs/canon/axioms.txt")
    cfg.lock_path.write_text(json.dumps(lock))
    chain = gate(project, expect_lock=pin)
    assert not chain.passed
    assert "the lock changed after the auditor pinned it" in chain.blocks[0].error


def test_correct_pin_passes(project: Path):
    pin = sha256(load_config(project).lock_path.read_bytes())
    assert gate(project, expect_lock=pin).passed


def test_failing_invariant_blocks_with_output(project: Path):
    (project / "src/model.py").write_text("RELEASE_BEFORE_INPUT = False\n")
    chain = gate(project)
    assert errors(chain) == ["invariant suite «release» failed (exit 1)"]


def test_cheap_block_skips_expensive_invariants(project: Path):
    (project / "docs/canon/axioms.txt").write_text("changed\n")
    (project / "src/model.py").write_text("RELEASE_BEFORE_INPUT = False\n")
    chain = gate(project)
    inv = [r for r in chain.results if r.gate == "invariants"][0]
    assert inv.skipped and errors(chain) == ["canon file changed"]


def test_invariant_file_outside_lock_blocks(tmp_path: Path):
    root = make_project(tmp_path / "p")
    raw = json.loads((root / "driftbench.json").read_text())
    raw["canon"] = ["docs/canon/**"]
    (root / "driftbench.json").write_text(json.dumps(raw))
    seal(root)
    chain = gate(root)
    assert ("tests/invariants/check_release.py", "invariant file outside the lock (suite «release»)") in {
        (b.path, b.error) for b in chain.blocks}


def test_syntax_gate_names_file_and_line(project: Path):
    (project / "src/broken.py").write_text("x = 1\ndef f(:\n    pass\n")
    (project / "src/data.json").write_text('{"a": 1,}')
    chain = gate(project)
    found = {(b.path, b.line) for b in chain.blocks if b.gate == "syntax"}
    assert ("src/broken.py", 2) in found and ("src/data.json", 1) in found


def test_syntax_reads_only_changed_files_in_a_repo(project: Path):
    syn = [r for r in gate(project).results if r.gate == "syntax"][0]
    assert syn.notes == ["syntax: 0 changed file(s) parsed"]


def test_staged_mode_reads_the_index(project: Path):
    doc = project / "docs/canon/mirum.md"
    original = doc.read_text()
    doc.write_text(original.replace("## Sphere actuator", "## Sphere"))
    _git(project, "add", "docs/canon/mirum.md")
    doc.write_text(original)  # the working tree is clean again; the index still holds the edit
    assert gate(project).passed
    staged = gate(project, staged=True, only=("canon",))
    assert not staged.passed and staged.mode == "staged"


def test_hook_stops_a_commit_that_removes_a_section(project: Path):
    assert main(["hook", "install", "--root", str(project)]) == 0
    hook = (project / ".git/hooks/pre-commit").read_text()
    assert "--expect-lock" in hook
    doc = project / "docs/canon/mirum.md"
    text = doc.read_text()
    doc.write_text(text.replace(text[text.index("## Lanes"):text.index("## Sphere")], ""))
    _git(project, "add", "-A")
    done = _git(project, "commit", "-m", "simplify canon")
    assert done.returncode != 0
    assert "section removed" in done.stdout + done.stderr
    assert main(["hook", "remove", "--root", str(project)]) == 0


def test_hook_keeps_an_earlier_hook_running_first(project: Path):
    hooks = project / ".git/hooks"
    hooks.mkdir(exist_ok=True)
    prior = hooks / "pre-commit"
    prior.write_text("#!/bin/sh\necho prior-ran\nexit 0\n")
    prior.chmod(0o755)
    main(["hook", "install", "--root", str(project)])
    (project / "notes.txt").write_text("free file\n")
    _git(project, "add", "notes.txt")
    done = _git(project, "commit", "-m", "notes")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "prior-ran" in done.stdout + done.stderr
    main(["hook", "remove", "--root", str(project)])
    assert prior.read_text().startswith("#!/bin/sh\necho prior-ran")


def test_project_outside_git_reads_every_file(tmp_path: Path):
    root = make_project(tmp_path / "plain", git=False)
    seal(root)
    chain = gate(root)
    assert chain.passed and chain.head is None
    syn = [r for r in chain.results if r.gate == "syntax"][0]
    assert syn.notes[0].endswith("all file(s) parsed")


def test_cli_exit_codes(project: Path, capsys):
    assert main(["gate", "--root", str(project)]) == 0
    (project / "docs/canon/axioms.txt").write_text("x\n")
    capsys.readouterr()
    assert main(["gate", "--root", str(project), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is False
    assert payload["gates"][0]["blocks"][0]["path"] == "docs/canon/axioms.txt"
    assert main(["gate", "--root", str(project), "--only", "nonsense"]) == 2


def test_cli_lock_and_init(tmp_path: Path, capsys):
    root = tmp_path / "fresh"
    root.mkdir()
    assert main(["init", "--root", str(root)]) == 0
    assert (root / "driftbench.json").is_file()
    assert ".driftbench/log.sqlite" in (root / ".gitignore").read_text()
    assert main(["init", "--root", str(root)]) == 2
    assert main(["lock", "--root", str(root), "--json"]) == 0
    out = capsys.readouterr().out
    payload = json.loads(out[out.index("{"):])
    assert payload["files"] == 1  # the configuration file itself


def test_gate_face_loads_no_flatmeter(project: Path):
    code = ("import sys; from driftbench.cli import main; rc = main(['gate','--root',sys.argv[1]]); "
            "print('FLATMETER' if any(m.startswith('flatmeter') for m in sys.modules) else 'CLEAN')")
    done = subprocess.run([sys.executable, "-c", code, str(project)], capture_output=True, text=True,
                          env=dict(os.environ, PYTHONPATH=SRC))
    assert done.stdout.strip().endswith("CLEAN"), done.stdout + done.stderr
