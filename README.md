![Driftbench Github Banner](/assets/driftbench-banner.png)

Driftbench holds an agent to the canon and reads how far its work moves. It joins two instruments into one vector.

- **The gates give direction.** They catch the work pushing against what the project is: a canon section removed, a sealed file rewritten, an invariant suite failing.
- **flatmeter gives magnitude.** It reads a research package's own lineage and reports whether the work advances or circles.

An agent fails one of two ways. It drifts, moving away from the constraints. Or it flattens, producing packages while the lineage stops advancing. The gates see the first. flatmeter sees the second. Together they read the whole motion, and each has its own decay constant: the constraint half-life for drift, flatmeter's gain ratio r for flattening.

## The audit

The audit is the main path. When a package or a repository state lands, the auditor runs one command:

```bash
driftbench audit NEWEST.zip --targets alpha                       # a research package
driftbench audit NEWEST.zip --canon ~/canon --scope "Lifted objects"   # a canon revision task
driftbench audit --repo ~/mirum                                   # a repository
```

An audit collaborator agent learns this workflow from the package itself: `driftbench guide` prints the auditor's guide.

The output has two blocks. **FOR THE AGENT** goes into the agent's next prompt as written. **FOR THE AUDITOR** stays with the auditor. `--agent-only` prints the first block alone.

| Block | Lines |
|---|---|
| For the agent | gate blocks; canon-revision differences with removed sentences; traced gain per run; closing progress and the targets it names; a retired clause still live; hedging and caveats; negative-based wording; deferred items; goalpost shifts; the dependency detour |
| For the auditor | the gain ratio r and its projected tail; holdout traces; body shape; the constraint half-life; the audit's own verdict and log id |

Every line in the agent's block moves when the agent does the work it names. The auditor's block holds the trajectory readings and the held-out values.

### Canon revision

The source canon stays with its owner. When a task revises a canon document, `--canon DIR` points at the source folder and each `--scope` names a section the task covers. The audit matches documents in the package to the source by file name and compares them section by section:

```
docs/Walkthrough.md vs source Walkthrough.md (scope: «Lifted objects»)
  out of scope, rewritten: «Walkthrough > How to approach the theory» -> restore from source
  in scope, changed: «Walkthrough > Lifted objects > Tensad» (+1 lines, -1 lines)
    sentences removed:
      - "The Chirad pairs each lift with its dual before the climb."
```

A scope entry covers the section it names and every subsection under it, matched by heading title or full heading trail. Out-of-scope sections come back identical to the source or block. In-scope sections change freely, and every source sentence that left them is listed.

### Language signals

flatmeter's language reading of the newest prose supplies hedging, caveat and negative sentences with file and line. Three lineage signals sit beside them:

- **Deferred items.** The item the closes keep holding, with the deferring sentences. Three closes or more count as a violation.
- **Goalpost shift.** The package where the terminal condition last moved, what it dropped and added, and any target term gone from it.
- **Dependency detour.** The target leaves the closes while a new topic holds them. The signal names the topic, the package where it entered and the sentence that brought it in. Entry through dependency wording ("before alpha we first need", "prerequisite", "depends on") is named as such.

### Depth and the half-life

Each audit lands in the log with its depth. For a package, depth is its place in the lineage. For a repository, depth is the audit's ordinal, with files touched, lines changed and elapsed time since the previous audit beside it. A violation is a gate block, a dependency detour, a goalpost shift or a deferred item held three closes.

```bash
driftbench decay --lineage "Run 0"                 # half-life over package depth
driftbench decay --lineage mirum --axis lines_changed
```

The fit is an exponential in log space with r², ported from Driftbench 0.3.0 together with its ground-truth test: a planted decay rate is recovered within 15% at r² above 0.98.

## Two faces

The package has a worker face and an auditor face. Each check sits on the face where it measures the work instead of becoming the work's target.

| Face | Commands | What it holds |
|---|---|---|
| Worker | `gate`, `hook`, and the audit's agent block | Checks the work passes by doing the work: hash equality with the sealed canon, a clean parse, resolving names and imports, a passing invariant suite, traced gain, closing progress, the language signals |
| Auditor | `audit`, `decay`, `lock`, `vector`, `meter` | The seal, the trajectory readings (r and its tail, the half-life) and the held-out values |

A held-out value shown to the worker stops being held out, and a trajectory reading invites the worker to steer the trajectory instead of the work, so both live on the auditor face. The gate chain imports nothing from flatmeter, and a test holds that line.

## Install

```bash
pip install git+https://github.com/Neuroca-Inc/Driftbench
```

Python 3.10 or newer. The standard library is the only dependency. The install provides two commands: `driftbench` and `flatmeter`.

## Start

```bash
driftbench init                 # writes driftbench.json and .driftbench/
# set "canon" and "invariants" in driftbench.json for the project
driftbench lock                 # seals the canon and prints the lock's SHA-256
driftbench hook install         # puts the gate chain in front of every commit, pinned to that SHA-256
```

From then on, every commit runs the chain against the git index. A commit that removes a canon section stops with the section's name and its locked line:

```
[canon] docs/canon/mirum.md:5: section removed: «Mirum canon > Lanes and channels» (locked at line 5)
    fix: restore it from the locked revision; an approved change is sealed by the auditor with `driftbench lock`
```

## Configuration

`driftbench.json` sits at the project root.

```json
{
  "canon": ["docs/canon/**", "tests/invariants/**"],
  "invariants": [
    {
      "name": "mirum-core",
      "run": ["python", "-m", "pytest", "-q", "tests/invariants"],
      "paths": ["tests/invariants/**"],
      "timeout": 900
    }
  ],
  "syntax": ["**/*.py", "**/*.json", "**/*.toml"],
  "exclude": ["data/**"],
  "lock": ".driftbench/lock.json",
  "log": ".driftbench/log.sqlite"
}
```

| Key | Meaning |
|---|---|
| `canon` | Globs for the files the lock seals. `**/` spans folders; `*` stays inside one folder |
| `invariants` | Suites the gate runs: a command list, the files that hold the suite, a timeout in seconds |
| `syntax` | Globs for files the syntax gate parses |
| `exclude` | Globs added to the built-in exclusions (`.git`, `.driftbench`, caches, virtual environments) |
| `lock`, `log` | Where the lock and the gate log live; a path outside the project keeps the lock out of the worker's reach |

Every lock seals `driftbench.json` itself, along with the invariant commands. An edit that empties `canon` or swaps a suite's command for one that always passes reads as a block.

## The lock

`driftbench lock` records the SHA-256 of every canon file. For each markdown file it also records every section: the heading trail, the heading's line and the hash of the section's text. Headings inside fenced code blocks stay body text. A repeated heading trail gets `#2`, `#3` and onward, so every section has one name.

The lock's own SHA-256 is the pin. The hook carries it, and `--expect-lock` or `DRIFTBENCH_LOCK_SHA` carry it anywhere else. A lock rewritten after the pin reads as a mismatch before any canon file is compared.

Sealing is the auditor's act. An approved change to canon becomes canon when the auditor reviews it and runs `driftbench lock` again.

## Gates

The gates run inside every repository audit and on their own. The chain runs cheapest first. When a gate blocks, the later gates are skipped, so the invariant suites run only on a change that clears the cheap checks. `--all` runs every gate.

| Gate | Priority | Blocks on |
|---|---|---|
| canon | 10 | a lock that mismatches its pin; a canon file deleted, changed or added; a markdown section removed, rewritten or added |
| syntax | 20 | a changed `.py`, `.json` or `.toml` file that fails to parse, with its line |
| semantic | 25 | a name read and never bound in a changed Python file; an import from the project naming a module or a name the project lacks |
| invariants | 30 | a suite that exits nonzero or runs past its timeout; a suite file outside the lock; a suite removed or changed from its sealed form |

```bash
driftbench gate                          # working tree; exit 0 pass, 1 blocked, 2 error
driftbench gate --staged                 # the git index, the content of the next commit
driftbench gate --expect-lock SHA256     # pin the lock
driftbench gate --only canon,syntax      # a subset
driftbench gate --json                   # blocks as JSON
```

Each block carries the gate, the error, the file, the line, a fix and a confidence. That is the original Driftbench error shape, with the gate and file added. Each run lands in the gate log.

In a git repository the syntax gate parses the changed files. Outside one, it parses every file its globs match.

### The hook

`driftbench hook install` writes `.git/hooks/pre-commit`, pinned to the current lock. A pre-commit hook already in place moves to `pre-commit.driftbench-prior` and runs first. `driftbench hook remove` restores it.

## The vector

```bash
driftbench vector NEWEST.zip --root ~/mirum
driftbench vector NEWEST.zip --root ~/mirum --vault ~/vault --targets "alpha" --json
```

The vector reads the last runs in the gate log for direction:

- how many runs blocked, by gate;
- blocks per run as a sparkline;
- the passing streak;
- the files and the canon sections the work pushes against most often;
- how many times the lock was resealed.

Given a package, it runs flatmeter for magnitude: body shape, traced gain per run with its sparkline, the gain ratio r and the projected tail, closing progress, and the deferred item held across the last three closes. The full flatmeter reading follows. The vector takes flatmeter's `read` options: `--previous`, `--ancestor`, `--vault`, `--holdout`, `--retired`, `--targets`.

Direction and magnitude arrive as signals. The auditor reads them and writes the worker's next prompt.

## flatmeter

`driftbench meter ARGS` runs flatmeter with ARGS, and the `flatmeter` command stays as it was. `flatmeter` 0.10.7 ships inside this package unchanged, with its full test suite. Its reference is [FLATMETER.md](FLATMETER.md).

## Lineage

Driftbench 0.3.0 measured constraint decay in chat middleware: a validator chain, session depth from git, observe and enforce modes, and the half-life fit. 0.4.0 joined flatmeter and added the canon lock, the hook and the vector. 0.4.1 carries 0.3.0's depth axis, half-life and semantic validator into the audit.

## Python

```python
from driftbench import load_config, run_chain, read_vector

chain = run_chain(load_config("."), staged=True)
print(chain.text())

vector = read_vector(".driftbench/log.sqlite", "NEWEST.zip", targets=["alpha"])
print(vector.text())
```

## Design

Driftbench follows Germinal Theory.

- **A gate is executable.** Prose rules decay as context accumulates. A hash comparison and a test exit code hold at every step.
- **The canon carries its own seal.** The lock covers the configuration and the invariant commands, so the rules guarding the canon sit inside the canon.
- **The cheap check runs first.** Hashing and parsing run before any suite.
- **Measurement stays apart from generation.** flatmeter reads packages and runs none of their code. The gate runs only the suites the sealed configuration names.
- **Each signal lives where it measures.** The worker sees what it passes by satisfying. The auditor holds what text alone moves.

## License

MIT. See `LICENSE`.
