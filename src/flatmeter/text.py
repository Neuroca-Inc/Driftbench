"""Text primitives: how a report is read as words, exact numbers and sentences."""

from __future__ import annotations

import re

STOPWORDS = frozenset("""
about above after again against also among another any are around because been before
being below between both but by came can come could does doing down during each even
every few for from further gives given gets give had has have having here hers herself
him himself his how however into its itself just keep keeps kept like made make makes
many more most much must near never next nor now off once only onto other our ours out
over own per same shall she should since some such than that the their them then there
these they this those though through thus too under until upon very via was were what
when where which while who whom whose why will with within without would yet you your
each one two three four five six seven eight nine zero first second third last both
also than then into onto here there where thus hence page table figure shows show shown
uses used using use gives give given take takes taken holds hold held stays stay
""".split())

DEFERRAL = re.compile(
    r"\b(would|could|requires?|required|remain(?:s|ing)?|open|unresolved|undetermined|needed)\b",
    re.IGNORECASE,
)
DEFERRAL_WORDS = frozenset({
    "would", "could", "require", "requires", "required", "remain", "remains",
    "remaining", "open", "unresolved", "undetermined", "needed",
})
HAND_DEFERRAL = re.compile(r"\b(would|requires?)\b", re.IGNORECASE)
BANNED = re.compile(r"\b(not|establish\w*)\b", re.IGNORECASE)
HOLDOUT = re.compile(r"\b(predict|holdout)", re.IGNORECASE)

NUMBER = re.compile(r"(?<![\d.])[−+-]?\d+\.\d{5,}")
DATA_NUMBER = re.compile(r"[-+]?\d+\.\d+(?:[eE][-+]?\d+)?")
MATH_BLOCK = re.compile(r"\$\$.*?\$\$", re.DOTALL)
MATH_INLINE = re.compile(r"\$[^$\n]*\$")
IMAGE_LINE = re.compile(r"^!\[.*$", re.MULTILINE)
WORD = re.compile(r"[a-z]+")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
SECTION = re.compile(r"^# ", re.MULTILINE)

GREEK = {
    "α": " alpha ", "τ": " tau ", "δ": " delta ",
    "κ": " kappa ", "π": " pi ",
}


def parse_value(text: str) -> float:
    """Absolute value of a printed number, reading the typographic minus as a minus."""
    return abs(float(text.replace("−", "-").lstrip("+")))


def number_key(text: str) -> str | None:
    """First six significant digits, independent of sign and exponent. Zero has no key."""
    value = parse_value(text)
    if value == 0:
        return None
    return ("%.5e" % value).split("e")[0].replace(".", "")


def data_keys(text: str) -> set[str]:
    """Keys of every decimal number in a data file's text."""
    keys: set[str] = set()
    for raw in DATA_NUMBER.findall(text):
        try:
            key = number_key(raw)
        except ValueError:
            continue
        if key:
            keys.add(key)
    return keys


def stem(word: str) -> str:
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def prose(text: str) -> str:
    """The report with math replaced by a placeholder and image lines removed."""
    text = MATH_BLOCK.sub(" [eq] ", text)
    text = MATH_INLINE.sub(" [eq] ", text)
    return IMAGE_LINE.sub(" ", text)


def terms_of(text: str) -> set[str]:
    """Content terms: lowercase words of four or more letters, stopwords removed, plurals trimmed."""
    text = prose(text)
    for letter, name in GREEK.items():
        text = text.replace(letter, name)
    words = WORD.findall(text.lower())
    return {stem(w) for w in words if len(w) >= 4 and w not in STOPWORDS}


def word_count(text: str) -> int:
    return max(1, len(WORD.findall(prose(text).lower())))


def closing_section(text: str) -> str:
    """Body of the last top-level section, its heading line removed."""
    parts = SECTION.split(text)
    if len(parts) < 2:
        return text
    body = parts[-1].split("\n", 1)
    return body[1] if len(body) > 1 else ""


def sentences(text: str) -> list[str]:
    return [s for s in SENTENCE.split(text) if s.strip()]


def squash(text: str, limit: int | None = None) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    return flat if limit is None else flat[:limit]
