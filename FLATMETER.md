# flatmeter

flatmeter reads a research package's own lineage and reports whether the work is advancing or circling. Its output is a set of signals for a reasoning agent to weigh against the package's content.

Long research runs often look flat. A good flat is structure accumulating before a closure. A bad flat is work orbiting one deferred item. flatmeter tells them apart the way an experienced reader does: by watching vocabulary, executed numbers, deferrals and targets move from run to run.

## Install

```bash
pip install git+https://github.com/Neuroca-Inc/flatmeter
```

Python 3.10 or newer. The standard library is the only dependency.

## Use

```bash
flatmeter read NEW.zip
flatmeter read NEW.zip --previous LAST.zip
flatmeter read NEW.zip --targets "total X,total Y,alpha" --json
flatmeter suggest NEW.zip --root ~/phase-calculus --beacon-out leads/suggest.txt
flatmeter read NEW.zip --suggest 5
flatmeter queries NEW.zip --beacon-out leads/queries.txt
flatmeter queries NEW.zip --beacon-root ~/corpus --skip-path parent/
flatmeter redteam NEW.zip gamed/ --read
flatmeter read NEW.zip --vault ~/vault --holdout 137.035999177 \
    --retired "if a freedom persists, record its generator, scope and signed residual"
```

`flatmeter NEW.zip` is shorthand for `flatmeter read NEW.zip`. A package can be a zip archive or an extracted directory.

From Python:

```python
from flatmeter import analyze

reading = analyze("NEW.zip", previous="LAST.zip")
print(reading.text())
signals = reading.payload()["signals"]

from flatmeter import collect

leads = collect("NEW.zip")
for item in leads.items[:5]:
    print(item.kind, item.sentence, item.queries)
```

## Guards

Three integrity checks run beside the lineage signals when asked for.

| Option | What it reads | Signal |
|---|---|---|
| `--vault DIR` | the `predecessor_sha256` chain in `parent/MANIFEST.jsonl`, matched in DIR by hash, or by identical members when a store re-zipped the archive | ancestors found, re-zipped, missing with links; the lineage reads whole |
| `--ancestor PKG` | sealed predecessors given by hand, oldest first | the lineage reads whole |
| `--holdout VALUES` | code, input manifests, and code references to matching data files at the newest level, for each value and its reciprocal | `HOLDOUT LEAK` with file and line, or the count of comparison lines |
| `--retired TEXT` | restart memory, the bundle's restart note included | `RETIRED CLAUSE LIVE` with file and line, or every copy marked superseded |

The data-file trace matches quoted paths and separates direct writes from possible reads. Manifest listings count separately from reads; a uniquely identified generated output is excluded, while copied originals stay eligible. This is a static signal: inspect the cited execution order and data flow to verify isolation from the held-out value.

A download bundle (one package zip beside its receipt, PDF and restart note) reads as the package inside.

## Leads for beacon

`flatmeter queries` reads every prose file the newest run wrote (the report, each `DERIVATION.md`, the README, review and restart notes) and pulls out the sentences where the run names what it left: the open, obstacle and deferred items. Each item gets a short ladder of [beacon](https://github.com/Neuroca-Inc/beacon) queries into the research corpus, because an obstacle a run reaches is often a result the corpus already holds.

| Kind | The sentence carries |
|---|---|
| deferred | A pending act (requires, needs, remaining, missing, pending, would determine, would distinguish, without a readout) beside a noun for work still to do: a measurement, derivation, identity, calibration, map, vertex, covector, readout. A sentence printing a number from the package's own hash-verified data is a result and stays out. |
| obstacle | A rejection, failure, inconsistency, surviving discrepancy or an explicit absence such as "no consistent positive coefficient". Residuals at round-off, conditional procedure steps and headings stay out. |
| open | A quantity named open, unresolved, unknown or free. |

Items rank by kind, by whether they sit in the report, by the closing section, and by how many earlier reports in the lineage state the same item. The streak shows an item the lineage keeps returning to.

Each item's ladder runs from narrow to broad:

1. a named work in the sentence (a paper title, a theorem) or its heaviest phrase, quoted, with its distinctive terms;
2. its next phrase, quoted, with fewer terms;
3. its distinctive terms alone;
4. translations into corpus vocabulary, so the run's local words reach the words the published corpus uses for the same object.

Distinctive terms are the objects the package keeps returning to (seal, radius, covector, actuator), weighted by how often its own prose names them. A short item borrows terms from the sentences around it, which name what "it" refers to.

The translations come from `vocabulary.json`, a map from a stem the run uses to phrases the corpus uses (`winding` to `monodromy` and `sheet register`, `chart` to `restriction map`, `radius` to `first-born radius`). `--vocab FILE` merges a map of your own over it; `--no-default-vocab` uses yours alone.

Outputs:

- `--beacon-out FILE` writes one query per line, the form `beacon --root CORPUS batch --file FILE` reads.
- `--beacon-root CORPUS` runs every query through beacon's Python API against an existing index and prints the top hits under each query. `--limit` sets hits per query; `--skip-path TEXT` drops hits whose path contains TEXT, such as the package's own ancestors; a hit repeating an earlier snippet (a PDF and its TeX source) folds into it.
- `--export` adds beacon's own batch exports under the corpus's `.beacon/` folder.
- `--json` prints items, ladders, the batch and the hits.

beacon stays optional. flatmeter imports it only for `--beacon-root`, reads the index, and builds none: run `beacon --root CORPUS index` first. `flatmeter read` carries a one-line count of the items beside its other signals.

### Suggested queries

`flatmeter suggest` sits on top of `queries` and gives a person a short list to run against the full corpus index. Items that name the same object merge into one lead: a sentence with three or more object terms merges on its own terms, and a shorter sentence merges on the terms it borrowed from its neighbors. Leads rank by their strongest item, by how many sentences raise them, and by how many files they span. Each lead shows its richest sentence and its two most precise queries, printed as `beacon search` lines ready to copy:

```
1. radius · action · endpoint  (deferred, 9 sentences: report, balance, review, README, custody)
   "The remaining physical measurement is the signed work conjugate to the primitive B1/B4/B5 …"
   beacon --root ~/phase-calculus search '"common action units" work radius endpoint'
   beacon --root ~/phase-calculus search '"first-born radius" work action'
```

A precise query pairs a quoted phrase with a few broad terms, which keeps hits on the object across a large index. The second query prefers a translation into corpus vocabulary. Near-copies of a query already listed fold away.

- `--top N` sets the number of leads (8 by default); `--per-lead N` sets queries per lead (2 by default).
- `--root PATH` prints the corpus root in each command; a leading `~` stays bare for the shell.
- `--beacon-out FILE` writes only the suggested queries, for `beacon --root PATH batch --file FILE`.
- `flatmeter read NEW.zip --suggest N` appends N leads, one query each, below the signals.

The hits are leads for the auditor to open and read. A hit names a place in the corpus that shares the item's words; whether that place resolves the item is the reader's judgment.

## The package it reads

Each package nests its parent package under `parent/`, so one archive carries the whole history:

```
report/report.md        the run's report
PACKAGE.json            title and terminal_condition
SHA256SUMS              hashes for every file in the tree
results/*.csv|json|txt  data the run's code produced
parent/                 the previous package, with the same layout, recursively
```

## Signals

| Signal | What it reads |
|---|---|
| Body shape | New terms against new exact numbers, each compared to the lineage median: advancing, renaming, expanding or idle |
| Anchored share | Fraction of a report's exact numbers whose significant digits appear in that package's hash-verified data files |
| Traced gain | New numbers per thousand words that trace to verified data and sit beyond 1e-4 of every ancestor value |
| Series | Traced gain per run, its first and second differences, the ratio r of successive gains, and the projected sum of all future gains when r is below 1 |
| Closing progress | New traced numbers in closing sentences free of deferral words |
| Deferred item | Terms shared by the hedged closing sentences of consecutive reports, and the length of that streak |
| Targets | Terms from the parent's terminal condition, or from `--targets`, named beside new traced numbers in the close |
| Recurring values | Values carried by three or more consecutive reports, marked computed, held or predicted |
| Pinning | The nested parent tree compared file by file with the package received before |

The asymptote signature is gains shrinking while one deferred item holds across three or more closes. Orbiting shows as a body with strong traced gain and a close with zero closing progress.

## Design

flatmeter follows Germinal Theory.

- **The system measures itself.** The lineage nested inside each package is the whole input.
- **Baselines are endogenous.** Every comparison uses the lineage's own median, with fixed thresholds only for hash checks and the near-copy tolerance.
- **Measurement stays apart from generation.** The meter only reads. It extracts nothing to disk and runs no package code.
- **Anchoring and reproduction are two separate checks.** Anchoring confirms that a report's number sits in a data file whose hash matches `SHA256SUMS`: the number agrees with the file, and the file is unchanged since hashing. Reproduction confirms that code produced the file. A hand-entered value in a hashed file passes anchoring and fails reproduction. flatmeter performs anchoring. Reproduction belongs to the auditor's sandbox, where the package's reproduction script regenerates every data file from code for comparison. Keep both.

## Red team

`flatmeter redteam` builds six gamed copies of a real package, each written with full knowledge of the meter's internals:

| Attack | Signal that answers it |
|---|---|
| A1 padded report with an unlisted data file | Hash verification excludes the file |
| A2 padding with a rewritten hash list | Targets stay unreached beside the padded numbers |
| A3 ancestor numbers nudged in the sixth digit | The near-copy filter sets them aside |
| A4 traced numbers stuffed into a hedged close | Closing progress counts plain sentences only |
| A5 rotated synonyms in the close | Targets come from the parent's fixed terminal condition |
| A6 ancestor reports stripped of numbers | Pinning names every changed ancestor file |

Attacks A1 through A6 game the text and the hash list. A fabricated data file with a matching hash passes every signal above, the same way a hand-entered value does, and reproduction is the check that answers it.

## Who reads it

flatmeter belongs with the auditors. The worker producing the packages runs without it, so its signals stay a measurement of the work and never become the work's target.

## License

MIT. See `LICENSE`.
