"""Open, obstacle and deferred items: the sentences where a run says what it left undone.

A package states its gaps in prose, in the report and in the derivation notes beside the data.
This module reads every prose file a lineage level owns, splits it into sentences, and keeps
the sentences that name an obstacle, a deferred act or an open quantity. The rules work on
sentence structure, so synonyms and moving a sentence into another file leave them in view.

Three kinds of item:

* **deferred** - a pending act (a modal, "requires", "remaining", "missing", "pending" and
  similar) attached to a noun for work still to do (measurement, derivation, identity,
  calibration, map, vertex ...), in a sentence that carries no number from the package's own
  data. A sentence that reports a traced number is a result, even when it says "would".
* **obstacle** - an inconsistency, rejection, failure, surviving discrepancy or an explicit
  absence ("no consistent positive coefficient"). Numbers are allowed: obstacles usually
  arrive with their residuals.
* **open** - a quantity named as open, unresolved, unknown or free, with no traced number.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from .lineage import PARENT, REPORT_SUFFIX, Step, iter_files
from .text import STOPWORDS, closing_section, number_key, prose

PROSE_SUFFIXES = (".md", ".tex")
SKIP_FILES = {"memories.md", "ENVIRONMENT.md", "LICENSE.md", "CHANGELOG.md"}
SKIP_PATHS = ("custody/REQUEST.md",)
# Copies of other work: sources, literature, vendored code, earlier packages, and the standards a
# package carries for its readers (custody/standards/), which describe the method and hold no findings.
SKIP_PARTS = ("sources/", "literature/", "vendor/", "prior/", ".git/", "standards/")

KIND_WEIGHT = {"deferred": 3.0, "obstacle": 2.0, "open": 1.0}

PENDING = re.compile(
    r"\b(requires?|required|needs?|needed|remain(?:s|ing)?|missing|pending|awaits?|"
    r"outstanding|left\s+for|next\s+run|future|without)\b",
    re.IGNORECASE,
)
STATE_CUE = re.compile(
    r"\b(?:remain(?:s|ed|ing)?\s+(?:fixed|zero|constant|unchanged|equal|valid|true|exact|"
    r"determined|distinct|separate|bounded|finite|positive|negative|invariant|intact|closed|"
    r"consistent|identical|the\s+same|in|on|at|within|below|above|well)|"
    r"needs?\s+(?:not|no)|need\s+not|required\s+by|the\s+required|"
    r"without\s+\w+ing\b)",
    re.IGNORECASE,
)
ACTION_NOUN = re.compile(
    r"\b(measurements?|measure|derivations?|derive|identit(?:y|ies)|calibrations?|"
    r"normali[sz]ations?|tests?|observables?|readouts?|maps?|bindings?|vertex|vertices|"
    r"coefficients?|work|covectors?|proofs?|theorems?|laws?|values?|datum|data|operations?|"
    r"constants?|scales?|units?|questions?|equations?|relations?|transfers?|actuators?|"
    r"sources?\s+laws?|readbacks?)\b",
    re.IGNORECASE,
)
WOULD_VERB = re.compile(
    r"\b(would|could)\s+(?:\w+\s+){0,2}?(determine|fix|settle|resolve|test|measure|calibrate|"
    r"identify|derive|probe|discriminate|distinguish|select|close|require|need|bind|decide|"
    r"separate|isolate|pin|determine)(?:s|es|d|ed|ing)?\b",
    re.IGNORECASE,
)
PHYSICAL_NEED = re.compile(
    r"\b(?:(?:force|load|pressure|torque|reaction|impulse)\s+(?:\w+\s+)?(?:needed|required)|"
    r"(?:needed|required)\s+(?:\w+\s+)?(?:force|load|pressure|torque|reaction|impulse))\b",
    re.IGNORECASE,
)
OBSTACLE = re.compile(
    r"\b(inconsisten(?:t|cy)|fails?|failed|failure|rejects?|rejected|mismatch(?:es)?|"
    r"contradict\w*|obstruct\w*|discrepanc(?:y|ies)|undetermined|does\s+not\s+hold|cannot|"
    r"no\s+(?:consistent|positive|numerical|independent|common|absolute|native)|"
    r"survives?|surviving)\b",
    re.IGNORECASE,
)
OPEN = re.compile(
    r"(?<!^)(?<![-\w])(?:open(?![-\w])(?!\s+(?:circles?|disks?|intervals?|sets?|balls?|markers?|"
    r"symbols?|squares?|paths?|chains?|strings?|curves?|loops?|boundar(?:y|ies)|geodesics?|"
    r"covers?|subsets?|neighbou?rhoods?|the\b|a\b))|unresolved|unknown|"
    r"(?:a|the|one)\s+free\s+(?:coefficient|parameter|constant|scale)|"
    r"remains?\s+free|still\s+free)(?![-\w])",
    re.IGNORECASE,
)
RESOLVED = re.compile(
    r"\b(vanish\w*|disappear\w*|remov\w*|zero|passes|pass|closes|agree\w*|matches)\b|"
    r"10(?:[⁻-]\s*(?:1[0-9]|[2-9][0-9])|⁻(?:¹[⁰¹²³⁴⁵⁶⁷⁸⁹]|[²³⁴⁵⁶⁷⁸⁹][⁰¹²³⁴⁵⁶⁷⁸⁹]))|[eE][−-]1[0-9]",
    re.IGNORECASE,
)
RESIDUAL_CUE = re.compile(r"\b(mismatch\w*|discrepanc\w*|inconsisten\w*)\b", re.IGNORECASE)
CONDITIONAL = re.compile(r"^(?:if|when|whenever|unless|should)\b", re.IGNORECASE)
TERMINAL = re.compile(r"[.!?][\"')\]]*$")

SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'*])")
DECIMAL = re.compile(r"[−+-]?\d+\.(\d+)(?:\s*[×x]\s*10[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|[eE][−+-]?\d+)?")
MD_CODE = re.compile(r"```.*?```", re.DOTALL)
MD_MARKUP = re.compile(r"[*_`>#]+")
MD_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
TEX_COMMENT = re.compile(r"(?<!\\)%.*")
TEX_ENV_MATH = re.compile(
    r"\\begin\{(equation|align|gather|multline|displaymath)\*?\}.*?\\end\{\1\*?\}", re.DOTALL)
TEX_DISPLAY = re.compile(r"\\\[.*?\\\]|\$\$.*?\$\$", re.DOTALL)
TEX_INLINE = re.compile(r"\$[^$]*\$|\\\(.*?\\\)", re.DOTALL)
TEX_CMD_ARG = re.compile(r"\\(?:textbf|textit|emph|text|mathrm|section|subsection|paragraph)\*?\{([^{}]*)\}")
TEX_CMD = re.compile(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?")
WORD = re.compile(r"[A-Za-zα-ωΑ-Ω][A-Za-zα-ωΑ-Ω']*")


@dataclass
class Item:
    kind: str
    sentence: str
    source: str
    in_close: bool = False
    in_report: bool = False
    seen_before: int = 0
    terms: list[str] = field(default_factory=list)
    borrowed: list[str] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    score: float = 0.0


def _owned(rel: str) -> bool:
    """A prose file the newest lineage level wrote itself."""
    if rel.startswith(PARENT) or not rel.endswith(PROSE_SUFFIXES):
        return False
    if rel.rsplit("/", 1)[-1] in SKIP_FILES or rel in SKIP_PATHS:
        return False
    return not any(part in rel for part in SKIP_PARTS)


FRONT_MATTER = re.compile(r"\A\s*---\n.*?\n---\s*\n", re.DOTALL)
MD_MATH = re.compile(r"\$\$.*?\$\$|\$[^$\n]*\$", re.DOTALL)


def _eq(match: re.Match) -> str:
    """A math placeholder that keeps the decimals the math printed, so tracing still sees them."""
    values = [m.group(0) for m in DECIMAL.finditer(match.group(0))]
    return " [eq " + " ".join(values) + "] " if values else " [eq] "


def plain_text(rel: str, text: str) -> str:
    """Prose with code, math and markup removed, table rows dropped, one paragraph per line."""
    text = FRONT_MATTER.sub("", text)
    if rel.endswith(".tex"):
        text = TEX_COMMENT.sub("", text)
        text = TEX_ENV_MATH.sub(_eq, text)
        text = TEX_DISPLAY.sub(_eq, text)
        text = TEX_INLINE.sub(_eq, text)
        for _ in range(3):
            text = TEX_CMD_ARG.sub(r"\1", text)
        text = TEX_CMD.sub(" ", text).replace("{", " ").replace("}", " ").replace("~", " ")
    else:
        text = MD_CODE.sub(" ", text)
        text = MD_MATH.sub(_eq, text)
        text = prose(text)
        text = MD_LINK.sub(r"\1", text)
        text = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("|"))
        text = MD_MARKUP.sub(" ", text)
    paragraphs = re.split(r"\n\s*\n", text)
    return "\n".join(re.sub(r"\s+", " ", p).strip() for p in paragraphs if p.strip())


def sentences_of(text: str) -> list[str]:
    out: list[str] = []
    for paragraph in text.splitlines():
        out.extend(s.strip() for s in SENTENCE_END.split(paragraph) if len(s.strip()) > 12)
    return out


MIN_TRACE_DIGITS = 4


def traced_prefixes(data: set[str]) -> set[str]:
    """Each data key cut and rounded to 4, 5 and 6 digits, so a shorter printed value can match.

    Keys hold six significant digits (``text.number_key``). A printed 0.3144 matches a stored
    0.314366 through rounding; a printed 0.3143 matches it through truncation.
    """
    prefixes: set[str] = set()
    for key in data:
        for n in range(MIN_TRACE_DIGITS, 7):
            prefixes.add(key[:n])
            if n < len(key):
                rounded = str(int(key[:n]) + (1 if key[n] >= "5" else 0))
                if len(rounded) == n:
                    prefixes.add(rounded)
    return prefixes


def _digits(raw: str) -> str:
    mantissa = re.match(r"[−+-]?(\d+\.\d+)", raw).group(1)
    return mantissa.replace(".", "").lstrip("0")


def carries_traced_number(sentence: str, prefixes: set[str]) -> bool:
    """True when a printed value of four or more significant digits sits in the package data."""
    for match in DECIMAL.finditer(sentence):
        digits = _digits(match.group(0))
        if len(digits) < MIN_TRACE_DIGITS:
            continue
        if digits[:6] in prefixes:
            return True
        mantissa = re.match(r"[−+-]?(\d+\.\d+)", match.group(0)).group(1)
        if len(digits) > 6 and number_key(mantissa) in prefixes:
            return True
    return False


def classify(sentence: str, prefixes: set[str]) -> str | None:
    """The kind of item a sentence states, or None for a sentence that states none."""
    if not TERMINAL.search(sentence):
        return None  # headings, captions and lead-ins to a display carry no claim of their own
    traced = carries_traced_number(sentence, prefixes)
    obstacle = OBSTACLE.search(sentence)
    if obstacle and not CONDITIONAL.match(sentence):
        cues = {m.group(0).lower() for m in OBSTACLE.finditer(sentence)}
        residual_only = all(RESIDUAL_CUE.fullmatch(c) for c in cues)
        if not (residual_only and RESOLVED.search(sentence)):
            return "obstacle"
    if not traced:
        if WOULD_VERB.search(sentence):
            return "deferred"
        cleared = STATE_CUE.sub(" ", sentence)
        if (PENDING.search(cleared) and ACTION_NOUN.search(cleared)
                and not PHYSICAL_NEED.search(sentence)):
            return "deferred"
        if OPEN.search(sentence):
            return "open"
    return None


FILE_PATH = re.compile(r"\(?[\w./-]*\w/[\w./-]+\)?|\b[\w-]+\.(?:csv|json|tex|md|py|txt|pdf|zip)\b")


def content_tokens(sentence: str) -> list[str]:
    """Lowercase content words in sentence order, cue words, file paths and event labels removed."""
    words = []
    for raw in WORD.findall(FILE_PATH.sub(" , ", sentence)):
        word = raw.lower().strip("'")
        if (len(word) < 4 or word in STOPWORDS or word in CUE_WORDS or word in GENERIC
                or word.endswith("ly") or re.fullmatch(r"[bqlc]\d+", word)):
            words.append("")
            continue
        words.append(word)
    return words


CUE_WORDS = frozenset("""
would could require requires required need needs needed remain remains remaining missing pending
await awaits outstanding left future without open unresolved unknown free still
inconsistent inconsistency fail fails failed failure reject rejects rejected mismatch mismatches
contradict contradicts contradiction obstruct obstructs obstruction discrepancy discrepancies
undetermined hold cannot consistent positive numerical survive survives surviving
""".split())

GENERIC = frozenset("""
this that these those each only same such first second third signed measured specified
current actual independent separate different additional explicit exact existing proposed tested
direct whole entire every given particular respective already
also both either neither other another among across along within beyond before after
here there then thus hence where while when whose which what over under below above
gives give given gave makes make made take takes taking taken uses used using keeps kept
lets shows shown show holds held puts carries carried brings stays applies apply applied
concerns permits permit allows allow enters enter supplies supply supplied contributes
contribute contributed reaches reach follows follow followed leaves leave lives live
moves move moving changes change changed varies vary tracks track reads read reading
writes written states stated stating names named calls called equals equating
illustrates illustrate including include includes involves involve means mean meant
produces produce produced provides provide yields yield returns return become becomes
remains stays turns turn sets setting gets seems appears appear works
infer inferred chosen choose choosing reuse reusing reused twice once together apart
toward towards immediately precisely already instead rather whether though although
because since until unless upon onto into from with without about against
consequently therefore however likewise meanwhile otherwise
case cases part parts kind kinds type types form forms number numbers amount line lines
table tables figure figures section sections step steps item items point points side sides
version versions note notes term terms piece pieces sense place places way ways
true false good full half single double total various several many much more most less least
title date november december october""".split())


def _phrases(tokens: list[str], weights: dict[str, float]) -> list[str]:
    """Runs of two or three adjacent content words, heaviest first."""
    runs: list[list[str]] = []
    current: list[str] = []
    for token in tokens + [""]:
        if token:
            current.append(token)
        else:
            if len(current) >= 2:
                runs.append(current)
            current = []
    candidates: dict[str, float] = {}
    for run in runs:
        for size in (3, 2):
            for i in range(len(run) - size + 1):
                gram = run[i:i + size]
                phrase = " ".join(gram).replace("-", " ")
                candidates[phrase] = max(candidates.get(phrase, 0.0),
                                         sum(weights.get(w, 1.0) for w in gram))
    chosen: list[str] = []
    for phrase, _ in sorted(candidates.items(), key=lambda kv: -kv[1]):
        if not any(set(phrase.split()) <= set(c.split()) for c in chosen):
            chosen.append(phrase)
        if len(chosen) == 2:
            break
    return chosen


def find_items(source: Path, steps: list[Step]) -> tuple[list[Item], int]:
    """Items stated by the newest lineage level, ranked, and the number of prose files read."""
    newest = steps[-1]
    prefixes = traced_prefixes(newest.data)
    close = plain_text("report.md", closing_section(newest.report))

    raw: list[tuple[str, str, int]] = []
    files_read = 0
    for rel, blob in iter_files(Path(source)):
        if not _owned(rel):
            continue
        files_read += 1
        text = plain_text(rel, blob.decode("utf-8", "replace"))
        raw.extend((rel, s, i) for i, s in enumerate(sentences_of(text)))

    weights = recurrence_weights([s for _, s, _ in raw])
    by_file: dict[str, list[str]] = {}
    for rel, sentence, _ in raw:
        by_file.setdefault(rel, []).append(sentence)

    earlier = [_item_terms(s, prefixes_for(step)) for step in steps[:-1]
               for s in sentences_of(plain_text(REPORT_SUFFIX, step.report))]
    earlier = [t for t in earlier if t]

    items: dict[str, Item] = {}
    for rel, sentence, position in raw:
        kind = classify(sentence, prefixes)
        if not kind:
            continue
        key = re.sub(r"\W+", " ", sentence.lower()).strip()
        if key in items:
            continue
        tokens = content_tokens(sentence)
        ordered = list(dict.fromkeys(filter(None, tokens)))
        terms = sorted(ordered, key=lambda t: (-weights.get(t, 1.0), ordered.index(t)))[:8]
        borrowed = (_context_terms(by_file[rel], position, terms, weights)
                    if len(terms) < CONTEXT_FLOOR else [])
        terms = terms + borrowed
        item = Item(kind=kind, sentence=sentence, source=rel,
                    in_report=rel.endswith(REPORT_SUFFIX),
                    in_close=rel.endswith(REPORT_SUFFIX) and sentence[:60] in close,
                    terms=terms, borrowed=borrowed,
                    phrases=(named_works(sentence) + _phrases(tokens, weights))[:3])
        mine = set(terms)
        item.seen_before = sum(1 for other in earlier
                               if len(mine & other) / max(1, len(mine | other)) >= 0.3)
        item.score = (KIND_WEIGHT[kind] + (1.0 if item.in_report else 0.0)
                      + (1.0 if item.in_close else 0.0) + min(item.seen_before, 3) * 0.5)
        items[key] = item
    ranked = sorted(items.values(), key=lambda it: (-it.score, it.source, it.sentence))
    return ranked, files_read


CONTEXT_FLOOR = 4
NAME = re.compile(r"(?<=[a-z,;:(] )([A-Z][a-z]{2,}(?:(?: (?:as|of|the|and|in|for|on))? [A-Z][a-z]{2,})+)")


def named_works(sentence: str) -> list[str]:
    """Capitalized runs inside a sentence: paper titles, theorems and named methods."""
    return [m.group(1) for m in NAME.finditer(sentence)]


def _context_terms(file_sentences: list[str], position: int, have: list[str],
                   weights: dict[str, float]) -> list[str]:
    """Terms from the sentences around a short item, which usually name what "it" refers to."""
    borrowed: list[str] = []
    for offset in (-1, 1, -2):
        j = position + offset
        if not 0 <= j < len(file_sentences):
            continue
        near = [t for t in dict.fromkeys(filter(None, content_tokens(file_sentences[j])))
                if t not in have and t not in borrowed]
        near.sort(key=lambda t: -weights.get(t, 1.0))
        borrowed += near[: CONTEXT_FLOOR - len(have) - len(borrowed) + 1]
        if len(have) + len(borrowed) >= CONTEXT_FLOOR + 1:
            break
    return borrowed


def recurrence_weights(all_sentences: list[str]) -> dict[str, float]:
    """Weight a term by how often the package's own prose returns to it.

    The words a run keeps returning to are its objects (seal, radius, covector, actuator);
    a word used once is usually a verb or a turn of phrase. Terms in more than a fifth of all
    sentences are the run's background (work, source) and weigh half as much.
    """
    df: dict[str, int] = {}
    for sentence in all_sentences:
        for token in set(filter(None, content_tokens(sentence))):
            df[token] = df.get(token, 0) + 1
    n = max(1, len(all_sentences))
    weights = {}
    for token, count in df.items():
        weight = math.log(1 + count) if count >= 2 else 0.3
        if count / n > 0.2:
            weight *= 0.5
        weights[token] = weight
    return weights


def prefixes_for(step: Step) -> set[str]:
    return traced_prefixes(step.data)


def _item_terms(sentence: str, prefixes: set[str]) -> set[str]:
    if not classify(sentence, prefixes):
        return set()
    return set(filter(None, content_tokens(sentence)))
