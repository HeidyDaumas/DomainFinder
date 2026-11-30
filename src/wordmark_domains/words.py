"""Candidate words: reading, normalisation, local filters. No network calls.

A word rejected here costs no request. Rejection reasons are readable
strings ("duplicate", "length 3 < 4", "Zipf 4.8 > 4.5: word too frequent",
"part of speech adverb not in adjective/noun/verb"), copied as is into the
report. Distinctiveness (generic / descriptive / suggestive / arbitrary /
unknown) comes from the caller when it knows the product. The tool only
adds two safe rules: laudatory adjective and product keyword.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

import jellyfish
from wordfreq import zipf_frequency

DISTINCTIVENESS = ("generic", "descriptive", "suggestive", "arbitrary", "unknown")
POS_ALIASES = {
    "n": "noun", "noun": "noun", "nom": "noun", "substantif": "noun",
    "v": "verb", "verb": "verb", "verbe": "verb",
    "a": "adjective", "adj": "adjective", "adjective": "adjective", "adjectif": "adjective",
    "adv": "adverb", "adverb": "adverb", "adverbe": "adverb",
}
WORD_KEYS = ("word", "mot", "name", "nom")
POS_KEYS = ("pos", "nature")
GLOSS_KEYS = ("gloss", "glose", "sens", "rationale", "pourquoi")


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def number_variants(word: str) -> set[str]:
    out = {word + "s", word + "es"}
    if word.endswith("y") and len(word) > 3:
        out.add(word[:-1] + "ies")
    if word.endswith("ies") and len(word) > 4:
        out.add(word[:-3] + "y")
    if word.endswith("es") and len(word) > 5:
        out.add(word[:-2])
    if word.endswith("s") and len(word) > 4:
        out.add(word[:-1])
    out.discard(word)
    return out


def normalize_pos(raw: str | None) -> str:
    seen: list[str] = []
    for part in re.split(r"[,/;+|& ]+", (raw or "").strip().lower()):
        if part and (p := POS_ALIASES.get(part, part)) not in seen:
            seen.append(p)
    return ",".join(seen)


@dataclass
class Word:
    word: str
    pos: str = ""                       # noun | verb | adjective | "noun,verb" | "" (unknown)
    gloss: str = ""
    distinctiveness: str = "unknown"    # generic | descriptive | suggestive | arbitrary | unknown
    distinctiveness_reason: str = ""
    zipf: float | None = None           # wordfreq frequency, None if not in the lexicon
    saturated: bool = False             # root worn out by tech names (names.saturated)
    rejected: str | None = None         # why the local filters rejected it, None if kept

    def to_dict(self) -> dict:
        return asdict(self)


def _make(word, pos="", gloss="", distinctiveness="", reason="") -> Word:
    text = unicodedata.normalize("NFKD", str(word or "")).encode("ascii", "ignore").decode()
    d = str(distinctiveness or "").strip().lower() or "unknown"
    return Word(word=text.strip().lower(), pos=normalize_pos(str(pos or "")),
                gloss=str(gloss or "").strip(),
                distinctiveness=d if d in DISTINCTIVENESS else "unknown",
                distinctiveness_reason=str(reason or "").strip())


def _from_obj(obj) -> Word:
    if isinstance(obj, str):
        return _make(obj)
    row = {str(k).strip().lower(): v for k, v in dict(obj).items() if k is not None}

    def pick(keys: tuple[str, ...]) -> str:
        return next((str(row[k]) for k in keys if k in row and row[k] not in (None, "")), "")

    return _make(pick(WORD_KEYS), pick(POS_KEYS), pick(GLOSS_KEYS),
                 row.get("distinctiveness", ""), row.get("distinctiveness_reason", ""))


def parse(source) -> list[Word]:
    """Read candidates from a list of dicts or strings; from a path to a CSV
    with a header (`word,pos[,gloss,distinctiveness,…]`), a JSON file, or a
    text file with one word per line (`#` starts a comment); or from that
    text directly."""
    if isinstance(source, dict):
        return [_from_obj(source)]
    if isinstance(source, (list, tuple)):
        return [_from_obj(o) for o in source]

    path = Path(str(source)).expanduser()
    if path.is_file():
        text, suffix = path.read_text(encoding="utf-8-sig"), path.suffix.lower()
    else:
        text, suffix = str(source), ""

    if suffix == ".json" or text.lstrip().startswith(("[", "{")):
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("words") or [data]
        return [_from_obj(o) for o in data]

    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        return []
    header = [h.strip().lower() for h in next(csv.reader([lines[0]]))]
    if any(h in WORD_KEYS for h in header):
        return [_from_obj(r) for r in csv.DictReader(lines)]
    out = []
    for ln in lines:
        parts = [p.strip() for p in next(csv.reader([ln.replace("\t", ",").replace(";", ",")]))]
        out.append(_make(parts[0], parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else ""))
    return out


def keyword_hit(word: str, keywords: set[str]) -> str | None:
    """Product keyword equal to the word, to its plural/singular, or one letter away."""
    if word in keywords:
        return word
    for v in number_variants(word):
        if v in keywords:
            return v
    if len(word) >= 6:
        for k in keywords:
            if len(k) >= 6 and jellyfish.levenshtein_distance(word, k) <= 1:
                return k
    return None


def apply_filters(words: list[Word], cfg: dict, *, use_zipf: bool = True) -> list[Word]:
    """Set zipf, saturated, distinctiveness and rejected on each word, in
    the order received. Removes nothing: the report lists the filtered words."""
    names = cfg.get("names") or {}
    allowed = set(names.get("pos") or ["noun", "verb", "adjective"])
    length = names.get("length") or {}
    lo, hi = int(length.get("min", 4)), int(length.get("max", 9))
    zc = names.get("zipf") or {}
    zmin, zmax = float(zc.get("min", 2.5)), float(zc.get("max", 4.5))
    laudatory = {slug(w) for w in names.get("laudatory") or []}
    saturated = {slug(w) for w in names.get("saturated") or []}
    keywords = {slug(k) for k in (cfg.get("project") or {}).get("field_keywords") or []} - {""}
    seen: set[str] = set()

    for w in words:
        z = zipf_frequency(w.word, "en") if w.word else 0.0
        w.zipf = round(z, 2) if z > 0 else None
        w.saturated = w.word in saturated

        if w.word in laudatory:
            w.distinctiveness = "descriptive"
            w.distinctiveness_reason = "laudatory adjective: descriptive whatever the product"
        elif (hit := keyword_hit(w.word, keywords)) and w.distinctiveness != "generic":
            w.distinctiveness = "descriptive"
            w.distinctiveness_reason = f"product keyword: {hit}"

        if w.word in seen:
            w.rejected = "duplicate"
            continue
        seen.add(w.word)

        reasons: list[str] = []
        if not w.word:
            reasons.append("empty word")
        elif not re.fullmatch(r"[a-z]+", w.word):
            reasons.append("characters outside a-z (one word, no hyphen, digit or space)")
        else:
            if len(w.word) < lo:
                reasons.append(f"length {len(w.word)} < {lo}")
            elif len(w.word) > hi:
                reasons.append(f"length {len(w.word)} > {hi}")
            if use_zipf:
                if w.zipf is None:
                    reasons.append("not in the wordfreq lexicon (Zipf unknown)")
                elif w.zipf < zmin:
                    reasons.append(f"Zipf {w.zipf:.1f} < {zmin}: word too rare")
                elif w.zipf > zmax:
                    reasons.append(f"Zipf {w.zipf:.1f} > {zmax}: word too frequent")
        if w.pos:
            poses = set(w.pos.split(","))
            if not poses & allowed:
                reasons.append(f"part of speech {w.pos} not in {'/'.join(sorted(allowed))}")
        if w.distinctiveness == "generic":
            reasons.append("generic for the product")
        w.rejected = "; ".join(reasons) or None
    return words


def kept(words: list[Word]) -> list[Word]:
    return [w for w in words if not w.rejected]
