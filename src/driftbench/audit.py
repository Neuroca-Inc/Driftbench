"""One audit: everything DriftBench reads about a package or a repository at the moment it lands.

The result has two faces.

* For the agent: gate blocks, canon-revision differences, traced gain, closing progress, a
  retired clause still live, and the five language signals. Every line moves only when the
  agent does the work it names. This block goes into the agent's next prompt as written.
* For the auditor: holdout traces, the gain ratio r with its projected tail, the constraint
  half-life, and the full flatmeter reading.

Every audit lands in the log with its depth, so the half-life grows from audits alone.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import log as gate_log
from .canon_source import DocComparison, compare_package
from .chain import ChainResult, run_chain
from .config import Config, load_config
from .decay import DecayCurve, decay_curve
from .gates import Block, Context, SemanticGate, SyntaxGate
from .package import PackageTree
from .tree import git


@dataclass
class AuditResult:
    kind: str
    lineage: str
    title: str
    depth: int
    blocks: list[Block] = field(default_factory=list)
    canon: list[DocComparison] = field(default_factory=list)
    agent: list[str] = field(default_factory=list)
    auditor: list[str] = field(default_factory=list)
    language: list = field(default_factory=list)
    decay: DecayCurve | None = None
    reading: object | None = None
    chain: ChainResult | None = None
    violated: bool = False
    findings: int = 0
    audit_id: int | None = None
    signals_git: dict = field(default_factory=dict)

    def agent_text(self) -> str:
        lines = [f"DriftBench findings for «{self.title}» (audit depth {self.depth})", ""]
        if self.blocks:
            lines.append("Gate blocks:")
            lines += ["  " + b.text().replace("\n", "\n  ") for b in self.blocks]
            lines.append("")
        changed = [c for c in self.canon if c.changes]
        if changed:
            lines.append("Canon revision:")
            lines += ["  " + c.text().replace("\n", "\n  ") for c in changed]
            lines.append("")
        if self.agent:
            lines.append("Lineage motion:")
            lines += [f"  - {a}" for a in self.agent]
            lines.append("")
        if self.language:
            lines.append("Language:")
            for sig in self.language:
                lines.append("  - " + sig.summary)
                lines += [f"      {s}" for s in sig.sentences]
        return "\n".join(lines).rstrip()

    def auditor_text(self) -> str:
        lines = ["Auditor only:"]
        lines += [f"  - {a}" for a in self.auditor]
        if self.decay is not None:
            lines.append("  - " + self.decay.summary())
        lines.append(f"  - this audit: {'violation' if self.violated else 'compliant'}, "
                     f"{self.findings} finding(s), logged as audit {self.audit_id}")
        return "\n".join(lines)

    def text(self, full: bool = False) -> str:
        bar = "=" * 72
        out = [bar, "FOR THE AGENT (paste into the next prompt)", bar, self.agent_text(), "",
               bar, "FOR THE AUDITOR", bar, self.auditor_text()]
        if full and self.reading is not None:
            out += ["", "Full flatmeter reading:", "", self.reading.text()]
        if full and self.chain is not None:
            out += ["", self.chain.text()]
        return "\n".join(out)

    def payload(self) -> dict:
        return {
            "kind": self.kind, "lineage": self.lineage, "title": self.title, "depth": self.depth,
            "violated": self.violated, "findings": self.findings, "audit_id": self.audit_id,
            "agent": {
                "blocks": [b.payload() for b in self.blocks],
                "canon": [c.payload() for c in self.canon],
                "lineage": self.agent,
                "language": [s.payload() for s in self.language],
                "text": self.agent_text(),
            },
            "auditor": {"signals": self.auditor,
                        "decay": self.decay.payload() if self.decay else None,
                        "git": self.signals_git},
            "lineage_reading": self.reading.payload() if self.reading is not None else None,
            "chain": self.chain.payload() if self.chain is not None else None,
        }


def _now() -> tuple[str, float]:
    epoch = time.time()
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), epoch


def _agent_lineage(reading) -> list[str]:
    steps = reading.steps
    latest = steps[-1]
    ser = reading.series
    out = []
    gains = ser.get("gains") or []
    if gains:
        out.append("traced gain per run (new numbers traced to own data, per 1k words): "
                   + ", ".join(f"{g:.1f}" for g in gains))
    out.append(f"closing progress: {len(latest.close_radial)} new traced number(s) in plain close sentences")
    if reading.targets:
        from flatmeter.text import terms_of
        reached = sorted({t for t in reading.targets for snt in latest.close_radial_sentences
                          if t in terms_of(snt)})
        out.append(f"targets ({', '.join(reading.targets)}) named beside new traced numbers in the close: "
                   + (", ".join(reached) or "none"))
    retired = (reading.guards or {}).get("retired")
    if retired:
        live = [h for h in retired if not h.get("comparison")]
        if live:
            h = live[0]
            out.append(f"retired clause live: {len(live)} unmarked copy(ies) in restart memory; "
                       f"first {h['path']}:{h['line']}: «{h['label'][:70]}»; mark it superseded or remove it")
    if latest.unverified_data:
        out.append(f"data files with missing or mismatched hashes: {latest.unverified_data}")
    return out


def _auditor_lineage(reading) -> list[str]:
    ser = reading.series
    out = []
    r = ser.get("r")
    if "r" in ser:
        if r is None:
            out.append("gain ratio r: undefined on the last three runs")
        elif r < 1:
            out.append(f"gain ratio r = {r:.2f}: all future runs together add about "
                       f"{ser['projected_future_total']:.1f}, equal to {ser['projected_in_latest_steps']:.1f} "
                       "latest-size run(s)")
        else:
            out.append(f"gain ratio r = {r:.2f} (holding or growing)")
    held = (reading.guards or {}).get("holdouts")
    if held is not None:
        leaks = [h for h in held if not h.get("comparison")]
        if leaks:
            h = leaks[0]
            out.append(f"HOLDOUT LEAK: {len(leaks)} line(s) carry a held-out value outside a comparison; "
                       f"first {h['path']}:{h['line']} ({h['label']})")
        else:
            out.append(f"holdouts: clean; {len(held)} comparison line(s)")
    out.append(f"body shape: {reading.steps[-1].pattern}")
    return out


def audit_package(package: str | Path, root: str | Path | None = None, canon: str | Path | None = None,
                  scope: list[str] | None = None, lineage: str | None = None,
                  write_log: bool = True, **meter) -> AuditResult:
    """Audit one research package (zip or folder)."""
    from flatmeter import analyze

    from .language import language_signals

    cfg: Config = load_config(root or Path.cwd())
    tree = PackageTree(package, cfg, own_only=True)
    ctx = Context(cfg=cfg, tree=tree, lock=None, lock_sha=None, changed=None)
    blocks: list[Block] = []
    for gate in (SyntaxGate(), SemanticGate()):
        blocks += gate.run(ctx).blocks
    comparisons = compare_package(PackageTree(package, cfg), Path(canon), scope or []) if canon else []
    for c in comparisons:
        blocks += c.blocks

    reading = analyze(package, **{k: v for k, v in meter.items() if v})
    steps = reading.steps
    key = lineage or steps[0].title
    signals = language_signals(reading)
    result = AuditResult(kind="package", lineage=key, title=steps[-1].title, depth=len(steps),
                         blocks=blocks, canon=comparisons, agent=_agent_lineage(reading),
                         auditor=_auditor_lineage(reading), language=signals, reading=reading)
    result.violated = bool(blocks) or any(s.fired and s.counts_as_violation for s in signals)
    result.findings = len(blocks) + sum(1 for s in signals if s.fired)
    _log(cfg, result, write_log)
    return result


def _git_since(root: Path, base: str | None) -> tuple[int | None, int | None]:
    out = git(root, "diff", "--numstat", base) if base else git(root, "diff", "--numstat", "HEAD")
    if out is None:
        return None, None
    files = lines = 0
    for row in out.splitlines():
        parts = row.split("\t")
        if len(parts) >= 3:
            files += 1
            lines += sum(int(c) for c in parts[:2] if c.isdigit())
    return files, lines


def audit_repo(root: str | Path, staged: bool = False, expect_lock: str | None = None,
               lineage: str | None = None, write_log: bool = True) -> AuditResult:
    """Audit a repository: the full gate chain, plus git depth signals since the previous audit."""
    cfg = load_config(root)
    key = lineage or cfg.root.name
    prior = gate_log.audits(cfg.log_path, key)
    chain = run_chain(cfg, staged=staged, expect_lock=expect_lock, run_all=True, write_log=write_log)
    base = prior[-1]["head"] if prior and prior[-1].get("head") else None
    files, lines = _git_since(cfg.root, base)
    _, epoch = _now()
    elapsed = epoch - prior[0]["epoch"] if prior else 0.0
    result = AuditResult(kind="repo", lineage=key, title=f"{cfg.root.name} @ {(chain.head or 'worktree')[:12]}",
                         depth=len(prior) + 1, blocks=chain.blocks, chain=chain,
                         signals_git={"files_touched": files, "lines_changed": lines,
                                      "elapsed_s": round(elapsed, 1), "since": base})
    result.auditor.append(f"git since the previous audit: {files} file(s), {lines} line(s) changed"
                          + (f" (base {base[:12]})" if base else " (against HEAD)"))
    result.violated = not chain.passed
    result.findings = len(chain.blocks)
    _log(cfg, result, write_log)
    return result


def _log(cfg: Config, result: AuditResult, write_log: bool) -> None:
    if write_log:
        ts, epoch = _now()
        result.audit_id = gate_log.record_audit(cfg.log_path, {
            "ts": ts, "epoch": epoch, "kind": result.kind, "lineage": result.lineage,
            "title": result.title, "depth": result.depth,
            "files_touched": result.signals_git.get("files_touched"),
            "lines_changed": result.signals_git.get("lines_changed"),
            "elapsed_s": result.signals_git.get("elapsed_s"),
            "head": result.chain.head if result.chain else None,
            "blocks": len(result.blocks), "findings": result.findings,
            "violated": int(result.violated),
            "detail": ",".join(sorted({b.gate for b in result.blocks}
                                      | {s.name for s in result.language if getattr(s, "fired", False)})),
        })
    result.decay = decay_curve(cfg.log_path, result.lineage)
