# Changelog

## Driftbench 0.4.1 — 2026-12-11

The audit becomes the main path. The auditor runs Driftbench when a package or a repository lands, and the agent receives its block in the next prompt.

- **`driftbench audit`.** Reads a package (zip or folder) or, with `--repo`, a repository. Splits the findings into a block for the agent and a block for the auditor. `--agent-only` prints the agent's block.
- **Package gates.** Syntax and semantic gates read the package's own files; inherited folders (`parent/`, `ancestry/`, `sources/`, `standards/` and kin) stay aside.
- **Canon revision.** `--canon DIR` and `--scope SECTION` compare same-named documents against the owner's source copy, section by section. Out-of-scope sections removed or rewritten block. In-scope changes list every source sentence that left.
- **Semantic gate**, ported from 0.3.0: unbound names, and project imports that name a missing module or a missing name. Star imports and dynamic modules are read as open.
- **Language signals for the agent:** hedging and caveats, negative-based wording (both from flatmeter's language reading, with file and line), deferred items, goalpost shifts at the package where the terminal condition moved, and the dependency detour.
- **Dependency detour.** The target leaves the closes while a new topic holds them; the signal names the topic, its entry package and the sentence that brought it in, and marks entry through dependency wording.
- **Audit log with depth.** Package depth is the place in the lineage; repository depth is the audit ordinal, with files touched, lines changed and elapsed time since the previous audit.
- **`driftbench decay`.** Constraint half-life over the audits, ported from 0.3.0 with its planted-rate ground-truth test. `vector` reports the half-life beside r.
- **`driftbench guide`.** Prints the guide for an audit collaborator agent: install, one log for a lineage, the audit flags, how to read both blocks, the decay curve, the Python handle.
- **Agent and auditor faces.** r and its tail, holdout traces and the half-life stay in the auditor's block; a test holds them out of the agent's.

## Driftbench 0.4.0 — 2026-12-07

Driftbench and flatmeter merge into one package. flatmeter 0.10.7 ships inside it unchanged, with its 125 tests and the `flatmeter` command.

- **Canon lock.** `driftbench lock` seals the SHA-256 of every canon file and of every section in canon markdown, by heading trail and line. The lock seals `driftbench.json` and the invariant commands with it. Its own SHA-256 is the pin.
- **Gate chain.** Canon, syntax and invariant gates run cheapest first; a block skips the later gates. Blocks keep the Driftbench error shape (error, line, fix, confidence) with the gate and file added.
- **Canon gate.** Names a removed, rewritten or added markdown section by its heading trail, and a deleted, changed or added canon file. A lock that mismatches its pin blocks first.
- **Syntax gate.** Driftbench's syntax validator, widened to every changed Python, JSON and TOML file, with lines.
- **Invariant gate.** Runs each configured suite with a timeout and keeps its output tail; blocks a suite whose files sit outside the lock or whose command differs from its sealed form.
- **Hook.** `driftbench hook install` puts the chain in front of every commit against the git index, pinned to the lock; an existing pre-commit hook runs first.
- **Gate log and vector.** Each run lands in a SQLite log. `driftbench vector` reads direction from the log (blocks by gate, file and section, the sparkline, the passing streak, reseals) and magnitude from flatmeter (body shape, traced gain series, r and its tail, closing progress, the held deferred item).
- **Two faces.** The gate chain imports nothing from flatmeter; a test holds it there. Lineage signals stay with the auditor.
- **Carried from the 0.1.0 scaffold:** the priority-ordered validator chain, the error shape, the syntax validator, the correction log and the drift sparkline. Left behind: the Flask service, the Kubernetes manifests, the Roslyn daemon and the DistilBERT tangent check.
- **Parent release.** Driftbench 0.3.0 (71 tests: validator chain, session depth from git, observe and enforce modes, the half-life fit) is the release before this one. 0.4.1 carries its depth axis, half-life and semantic validator forward.

# flatmeter history

## 0.10.7 — 2026-12-03

- **Two writes 0.10.6 read as reads.** A write call whose path is joined onto a root (`write_json(ROOT / 'results/comparison.json', rows)`) and a call that names its output by keyword (`ladder.run(out='results/ladder.json')`, `output=`, `dest=`) mark the file as the run's own result. 0.10.6 traced every downstream reader of such a result as a held-out leak; the Research Package Template's sample package showed 35 such lines.
- **A directory walk names no file.** A glob with no name of its own (`root.rglob('*')`, `glob('*.json')`) reads the carriers under a directory named on the same line (`Path('originals/comparison').glob('*.json')`) and none elsewhere. 0.10.6 matched `rglob('*')` against every carrier in the package, so each tree-walking gate read as a reader of the held-out register.
- **Carried standards are reference.** A package's `custody/standards/` (the method it travels with) is set aside when reading open, obstacle and deferred items, as `sources/` and `vendor/` are.

## 0.10.6 — 2026-12-03

- **Three reads 0.10.5 missed or misjudged.** A data file read through an f-string directory (`f'{ROOT}/comparison/CODATA.json'`) and one read through a glob (`Path('originals/comparison').glob('*.json')`) are traced to the reading line. A comparison is judged on the line's code with every string literal set aside, so path parts such as `'comparison'` in `os.path.join('originals', 'comparison', 'CODATA.json')` no longer pass a read in a solver as a comparison.

## 0.10.5 — 2026-12-03

- Merges the 0.10.4 measured-value trace into the audited Flatmeter lineage, retaining whole-object checks and query suggestions.
- Match complete quoted data paths. A write to a similarly named output can no longer suppress a held-out input, and readers of copied originals remain visible even if code writes to the same path. The trace remains a static signal, with the actual Latched Lattice replay recorded in `MERGE_RECEIPT.md`.

## 0.10.4 — 2026-12-02

- **Outputs are results.** A data file that the run's own code writes is skipped when tracing held-out values; 0.10.3 flagged a computed 0.32288308 in a written CSV as the held-out 322.883.
- **Manifests are listings.** Code files are the readers; an input manifest that names a data file is a listing (also in 0.10.3).

## 0.10.3 — 2026-12-02

- **Held-out values in data files.** A held-out value kept in a data file (`.json`, `.csv`, `.txt` and kin) is traced to every code line that names the file. Each such line is a hit, labelled with the file it reads, and counts as a comparison only when the line, with the file's own path set aside, carries a comparison word, or the script's name says it compares. 0.10.2 scanned code and named input files only, so a measured constant read from a JSON record was invisible.
- The holdout summary names its first comparison line.

## 0.10.2 — 2026-12-02

- **Correction records.** A retired clause that a JSON correction record lists under a `superseded` or `retired` key counts as marked history, at any distance from the key. 0.10.1 read the second and later entries of such a list as live.
- **Prior-node labels.** Any single-letter `-PRIOR` or `-PREV` node label (`A-PRIOR`, `Q-PREV`) marks a clause as history; 0.10.1 knew three of them.
- **Marked lists.** A sentence carrying a superseded mark covers the whole numbered or bulleted list under it, however long.
- **Copied originals.** The language check skips `originals/` folders, the corpus sources a run copies in, so the counts cover the prose the run wrote.

## 0.10.1 — 2026-12-02

- **Domain ranges.** `D1–D17` and `D0 through D19` count as naming every domain in the range; the domain count also follows the highest domain the report names; the coverage line prints spans.
- **Comparisons read by paragraph.** A two-domain comparison is flagged only when the paragraph leaves out a layer both inherit.
- **One mark covers a memory log.** A retired clause kept as issued in a dated log counts as history when the same file marks another copy of it; the mark window is three lines; `A-PREV`, `S-PRIOR`, `E-PRIOR` and "preserved as issued" count as marks. A copy in a file with no mark for it still reads live.
- **Goalpost wording.** "calls for", "leaves one … free" and "still leaves" join the goalpost list.

## 0.10.0 — 2026-12-01

- **Whole-object reading.** Every reading opens its signals with a standing reminder: the lifted object is generative, every domain inherits all earlier latched layers, latched layers build on each other, and the retained history is never discharged. Measured beside it, from the newest report: how many domains exist through the deepest event the report reads and which of them it never names; the share of event mentions on its top three events; sentences that isolate one domain or drop the frozen, inherited or latched layers; comparisons between two domains that leave out the layers both inherit; and sentences that erase, reset or discharge retained state.

## 0.9.1 — 2026-12-01

- **Unlinked releases.** A manifest record that lost its predecessor link joins the chain when it was recorded after the chain's newest member, and the ancestry line reports it as a custody gap. Input archives, recorded earlier, stay off the chain.
- **History and copies.** Every file under an `ancestry/` folder counts as custody history in the retired-clause check. The language check skips copied standards, sources, ancestry and parent folders, so it counts only what the run wrote.

## 0.9.0 — 2026-12-01

- **Language of the newest prose.** Always on, in four categories, each counted with its report share and first example: goalpost (would, could, conditional, earned, unresolved, remains free, a subsequent measurement, identification would need), hedging (may, might, perhaps, appears, seems, likely, suggests), caveat (however, although, only if, assumes, limitation, subject to, unless) and negative-based wording, the two house-banned words included, with contractions, never, none, fails to and lacks. 0.6.0 counted deferral density and the two house-banned words in their plain forms only, with no hedging or caveat check.

## 0.8.1 — 2026-12-01

- **Bundled ancestors.** The vault also indexes the package inside each bundle by name and size and matches it by its own hash.
- **Ancestry copies.** A `parent_` byte copy under `ancestry/` is custody history and counts separately.

## 0.8.0 — 2026-12-01

- **Ancestors from a vault.** `--vault DIR` follows the `predecessor_sha256` chain in `parent/MANIFEST.jsonl` and finds each archive under DIR by hash-named file, recorded name (an upload prefix allowed) or recorded byte size, always hash-checked. Input archives the manifest also lists stay out of the lineage. An archive a store re-zipped still matches when every member hashes to the manifest's file records; the signal names it. Missing ancestors are listed with their retrieval links, minus any a found archive already carries nested. Newer nested archives load first, so older ones they contain are skipped.
- **Download bundles.** A zip holding one package zip beside its receipt, report PDF and restart note reads as the package inside; the bundle's own restart note joins the retired-clause check.
- **Holdouts.** `--holdout VALUES` lists values that stay out of the computation, such as a measured constant the run predicts. Code and input files of the newest level are scanned for them and their reciprocals; a line naming a comparison counts as a comparison, any other is a `HOLDOUT LEAK`.
- **Retired clauses.** `--retired TEXT` (repeat, or `@FILE`) names instructions a later prompt retired. Each copy in restart memory is reported live unless a nearby line marks it superseded or retired.
- **Restart items.** The signals count open and deferred sentences in the newest restart notes, where a run's next stop is usually written first.

## 0.7.0 — 2026-12-01

- **Lineage across compact handoffs.** `--ancestor PKG` (repeat, oldest first) joins separately sealed packages into one lineage. Cairn compact handoffs seal predecessors behind `parent/INDEX.md` and `parent/MANIFEST.jsonl` instead of nesting them, which cut 0.6.0's reading to one release. A release seen twice is kept once; depths renumber so the newest is 0. A compact package read alone opens its signals by saying the lineage stops there.

Versions 0.8.0 through 0.9.0 first shipped under the 0.7.0 label; their archives were overwritten. The entries above record what each shipped step added.

## 0.6.0 — 2026-11-29

- **Leads for beacon.** `flatmeter queries` finds the open, obstacle and deferred items a run states across all of its prose files, ranks them, and builds a ladder of beacon queries for each: named works and quoted phrases first, distinctive terms next, then translations into corpus vocabulary from a packaged `vocabulary.json`.
- **Sentence-level item rules.** A deferred item pairs a pending act with a noun for work still to do; state phrases (remains fixed, needs no, without refitting) and physical needs (the required force) stay out, and a sentence printing a number traced to the package's data counts as a result. Numbers inside math, short mantissas and scientific notation reach the tracer.
- **Beacon bridge.** `--beacon-root` runs the batch through beacon's API and prints top hits with snippets; `--export` writes beacon's own exports; `--skip-path` drops hits by path.
- **Suggested queries.** `flatmeter suggest` merges items about one object into leads and prints each lead's two most precise queries as copyable `beacon search` lines, with an optional batch file of just those queries. `flatmeter read --suggest N` appends the top leads to the signals.
- **Read signal.** `flatmeter read` adds a count of leads.

## 0.5.0 — 2026-11-29

First packaged release. The meter's design grew through five script versions in one day, each answering a question the previous version raised.

- **v1, verdicts.** Vocabulary shift and new exact numbers per report, against the lineage median, with a good-flat or bad-flat call. Checked against two outside judgments of the same lineage.
- **v2, signals.** The call gave way to signals for a reasoning agent to weigh.
- **v3, series.** Gain per run, first and second differences, the ratio r, the projected tail, and the deferred-item streak. Orbiting became visible: a strong body beside a close with zero progress.
- **v4, anchoring.** Numbers count when a hash-verified data file from the same package holds their significant digits. Anchoring checks that a number and its file agree; reproduction checks that code produced the file.
- **v5, red team.** Six attacks built with knowledge of v4. Hash verification, the near-copy filter, plain-sentence closing progress, parent-fixed targets and pinning answer them.

This release splits the script into modules, adds the `read` and `redteam` commands, a Python API, and a synthetic test suite that builds lineages on the fly.
