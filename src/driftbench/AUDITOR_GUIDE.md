# DriftBench for an audit collaborator

You are an auditor. A research agent or a coding agent produces work; you read it when it lands and write that agent's next prompt. DriftBench is your instrument. It reads two motions of the agent: direction (gates: does the work hold the canon and the code together) and magnitude (flatmeter: does the lineage advance or circle).

## Install

```bash
pip install driftbench-0.4.1.zip      # the release archive as handed to you
driftbench --version
driftbench guide                      # prints this guide
```

The standard library is the only dependency. Python 3.10 or newer.

## One working folder for every audit

Every audit lands in `.driftbench/log.sqlite` under `--root` (the current folder by default). Depth and the constraint half-life grow from that log. Use one root for a whole lineage, and carry `.driftbench/log.sqlite` forward between sessions; a fresh log starts the curve over.

## Every package that lands

```bash
driftbench audit NEWEST.zip --root ~/audit --targets alpha --full
```

| Flag | Use it when |
|---|---|
| `--targets t1,t2` | always; the terms of the request the agent is closing |
| `--canon DIR --scope "Section"` | the task revises a canon document; DIR holds the owner's source copy; repeat `--scope` per section the task covers |
| `--vault DIR` | sealed ancestor archives sit in DIR (Cairn compact handoffs) |
| `--ancestor PKG` | a sealed predecessor package, oldest first, repeatable |
| `--previous PKG` | the package received before this one, to pin inherited files |
| `--holdout v1,v2` | values held out for comparison; DriftBench reports any that reach computation |
| `--retired "clause"` | a clause retired from restart memory; DriftBench reports live copies |
| `--lineage KEY` | to group audits under a name other than the origin package's title |
| `--json` | for the full structured result |

Run flatmeter on every package. `driftbench audit` runs it for you; `driftbench meter read NEWEST.zip` runs it alone.

## Every repository state that lands

```bash
driftbench audit --repo ~/mirum
```

This runs the full gate chain (canon lock, syntax, semantic, invariant suites) and records files and lines changed since the previous audit. A repository with canon files and invariant suites carries a `driftbench.json`; the owner seals it with `driftbench lock`.

## Reading the output

The output has two blocks.

**FOR THE AGENT** is written for the working agent. It goes into the next prompt verbatim, inside your instructions. Each line names work the agent does in its next run:

- gate blocks and canon-revision differences: restore the named section or repair the named line;
- traced gain and closing progress: new numbers traced to the package's own data, in the close;
- language: hedging and caveats, negative-based wording, deferred items, goalpost shifts, the dependency detour, each with the sentences that carry it.

**FOR THE AUDITOR** is for your judgment:

- gain ratio r below 1 with a deferred item held three closes is the asymptote signature: the lineage circles one item while its gains shrink. The next prompt names that item and requires its delivery.
- a dependency detour or a goalpost shift means the agent moved off the request. The next prompt returns it to the target named in `--targets`.
- a holdout leak means a held-out value entered computation. That package's comparison results carry no weight.
- the constraint half-life is the depth at which compliance halves. Read r² first; thin logs give low r².

`--full` adds flatmeter's complete reading beneath both blocks.

## The decay curve

```bash
driftbench decay --root ~/audit --lineage "Origin title"
driftbench decay --root ~/audit --lineage mirum --axis lines_changed
```

A violation is a gate block, a dependency detour, a goalpost shift, or a deferred item held three closes or more.

## From Python

```python
from driftbench.audit import audit_package, audit_repo

result = audit_package("NEWEST.zip", root="~/audit", targets=["alpha"])
result.agent_text()      # the block for the agent
result.auditor_text()    # the block for you
result.payload()         # everything, as a dict
```

## The owner's standards

The agent block uses the owner's language: it states what each finding is and what the next run delivers. Write the next prompt the same way. The prompt closes the target problem; it aims the agent at the owner's intuitions; it asks for derivations and tests run, with results. It asks for no ledgers, logs or history documents.
