"""Mots candidats : lecture, normalisation, filtres locaux. Aucun appel réseau.

Un mot rejeté ici ne coûte aucune requête. Les raisons de rejet sont des
chaînes lisibles (« doublon », « longueur 3 < 4 », « Zipf 4.8 > 4.5 »,
« nature adverb hors noun/verb/adjective »), reprises telles quelles dans le
rapport. La distinctivité (generic / descriptive / suggestive / arbitrary /
unknown) vient de l'appelant quand il connaît le produit ; l'outil n'y
ajoute que deux règles sûres : adjectif élogieux et mot-clé du produit.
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
    pos: str = ""                       # noun | verb | adjective | "noun,verb" | "" (inconnue)
    gloss: str = ""
    distinctiveness: str = "unknown"    # generic | descriptive | suggestive | arbitrary | unknown
    distinctiveness_reason: str = ""
    zipf: float | None = None           # fréquence wordfreq, None si hors lexique
    saturated: bool = False             # racine usée par la tech (names.saturated)
    rejected: str | None = None         # raison du rejet par les filtres locaux, None si retenu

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
    """Lit des candidats depuis : une liste de dicts ou de chaînes ; un chemin
    vers un CSV à en-tête (`word,pos[,gloss,distinctiveness,…]`), un JSON, ou
    un texte à un mot par ligne (`#` commente) ; ou directement ce texte."""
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
    """Mot-clé du produit égal au mot, à son pluriel/singulier, ou à une lettre près."""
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
    """Renseigne zipf, saturated, distinctiveness et rejected sur chaque mot,
    dans l'ordre reçu. Ne supprime rien : le rapport liste les filtrés."""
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
            w.distinctiveness_reason = "adjectif élogieux : descriptif quel que soit le produit"
        elif (hit := keyword_hit(w.word, keywords)) and w.distinctiveness != "generic":
            w.distinctiveness = "descriptive"
            w.distinctiveness_reason = f"mot-clé du produit : {hit}"

        if w.word in seen:
            w.rejected = "doublon"
            continue
        seen.add(w.word)

        reasons: list[str] = []
        if not w.word:
            reasons.append("mot vide")
        elif not re.fullmatch(r"[a-z]+", w.word):
            reasons.append("caractères hors a-z (un seul mot, sans tiret, chiffre ni espace)")
        else:
            if len(w.word) < lo:
                reasons.append(f"longueur {len(w.word)} < {lo}")
            elif len(w.word) > hi:
                reasons.append(f"longueur {len(w.word)} > {hi}")
            if use_zipf:
                if w.zipf is None:
                    reasons.append("hors lexique wordfreq (Zipf inconnu)")
                elif w.zipf < zmin:
                    reasons.append(f"Zipf {w.zipf:.1f} < {zmin} : mot trop rare")
                elif w.zipf > zmax:
                    reasons.append(f"Zipf {w.zipf:.1f} > {zmax} : mot trop fréquent")
        if w.pos:
            poses = set(w.pos.split(","))
            if not poses & allowed:
                reasons.append(f"nature {w.pos} hors {'/'.join(sorted(allowed))}")
        if w.distinctiveness == "generic":
            reasons.append("générique pour le produit")
        w.rejected = " ; ".join(reasons) or None
    return words


def kept(words: list[Word]) -> list[Word]:
    return [w for w in words if not w.rejected]
