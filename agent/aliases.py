"""Resolve English and Arabic names to the exact values used in the data.

Reads ``data/reference/aliases.csv`` (columns: kind, canonical, alias), written by
``scripts/build_reference_data.py``. Kinds: type, developer, city, neighborhood.

"flat", "شقة" -> Apartment; "TMG", "طلعت مصطفى" -> Talaat Mostafa Group;
"بالتجمع الخامس" -> Fifth Settlement. If the file is missing the agent keeps working,
it just skips alias handling.
"""

from __future__ import annotations

import csv
import difflib
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

logger = logging.getLogger(__name__)
DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "reference" / "aliases.csv"

_DIACRITICS = re.compile("[\u064B-\u065F\u0670\u0640]")  # tashkeel + tatweel
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_ARABIC = re.compile("[\u0600-\u06FF]")
_AR_PREFIX = "(?:[وبلفك]{1,2})?"  # glued Arabic prefixes: و ب ل ف ك
KINDS = ("type", "developer", "city", "neighborhood")


def norm(text: str) -> str:
    """Lowercase, strip Arabic diacritics, unify alef/ya/ta-marbuta and digits, drop punctuation."""
    text = _DIACRITICS.sub("", str(text).lower()).translate(_LETTERS).translate(_DIGITS)
    return re.sub(r"[\W_]+", " ", text).strip()


def _variants(alias_norm: str) -> set[str]:
    out = {alias_norm}
    if alias_norm.startswith("ال") and len(alias_norm) > 5:
        out.add(alias_norm[2:])
    if alias_norm.startswith("the "):
        out.add(alias_norm[4:])
    return out


@dataclass(frozen=True)
class Match:
    kind: str
    canonical: str
    text: str
    start: int
    end: int


@dataclass
class Resolution:
    """What the user's message mentions, in the data's own spelling."""

    matches: list[Match] = field(default_factory=list)

    @property
    def by_kind(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for m in sorted(self.matches, key=lambda m: m.start):
            names = out.setdefault(m.kind, [])
            if m.canonical not in names:
                names.append(m.canonical)
        return out

    def canonical_names(self) -> list[str]:
        seen: list[str] = []
        for names in self.by_kind.values():
            seen.extend(n for n in names if n not in seen)
        return seen


class AliasIndex:
    """Fast lookup built from (kind, canonical, alias) rows."""

    def __init__(self, rows: Iterable[tuple[str, str, str]] = ()) -> None:
        self._entries: list[tuple[str, str, re.Pattern[str]]] = []
        self._exact: dict[tuple[str, str], str] = {}
        self._fuzzy: dict[str, list[tuple[str, str]]] = {}
        seen: set[tuple[str, str, str]] = set()
        for kind, canonical, alias in rows:
            kind, canonical = kind.strip(), canonical.strip()
            for variant in _variants(norm(alias)):
                if len(variant) < 2 or (kind, canonical, variant) in seen:
                    continue
                seen.add((kind, canonical, variant))
                body = re.escape(variant).replace(r"\ ", " ")
                prefix = _AR_PREFIX if _ARABIC.search(variant) else ""
                self._entries.append((kind, canonical, re.compile(rf"(?<!\w){prefix}{body}(?!\w)")))
                self._exact.setdefault((kind, variant), canonical)
                self._fuzzy.setdefault(kind, []).append((variant, canonical))

    def __bool__(self) -> bool:
        return bool(self._entries)

    @classmethod
    def from_csv(cls, path: Path = DEFAULT_PATH) -> "AliasIndex":
        if not Path(path).exists():
            logger.warning("Alias file not found; alias handling is off", extra={"path": str(path)})
            return cls()
        with open(path, encoding="utf-8-sig", newline="") as handle:
            rows = [(r["kind"], r["canonical"], r["alias"]) for r in csv.DictReader(handle)
                    if r.get("kind") and r.get("canonical") and r.get("alias")]
        return cls(rows)

    def resolve(self, message: str) -> Resolution:
        """Find every known name in ``message``; longest match wins, no overlaps."""
        text = norm(message)
        hits = [(m.start(), m.end(), kind, canonical, m.group(0))
                for kind, canonical, pattern in self._entries for m in pattern.finditer(text)]
        hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
        taken: list[tuple[int, int]] = []
        matches: list[Match] = []
        for start, end, kind, canonical, shown in hits:
            if (start, end) in taken:  # same words, other kind (e.g. Giza = city and area)
                pass
            elif any(start < t_end and end > t_start for t_start, t_end in taken):
                continue
            else:
                taken.append((start, end))
            if not any(m.kind == kind and m.canonical == canonical for m in matches):
                matches.append(Match(kind, canonical, shown, start, end))
        return Resolution(matches)

    def canonicalize(
        self, name: str, kinds: tuple[str, ...] = ("neighborhood", "city")
    ) -> tuple[Optional[str], list[str]]:
        """Map one name (maybe misspelled) to the data's spelling.

        Returns (canonical, []) when known, or (None, suggestions) for a "did you mean".
        """
        key = norm(name)
        for kind in kinds:
            if (kind, key) in self._exact:
                return self._exact[(kind, key)], []
        pool = {v: c for kind in kinds for v, c in self._fuzzy.get(kind, [])}
        close = difflib.get_close_matches(key, list(pool), n=5, cutoff=0.75)
        if close and difflib.SequenceMatcher(None, key, close[0]).ratio() >= 0.92:
            return pool[close[0]], []
        suggestions: list[str] = []
        for variant in close:
            if pool[variant] not in suggestions:
                suggestions.append(pool[variant])
        return None, suggestions[:3]

    def augment_query(self, query: str, resolution: Resolution) -> str:
        """Append the data's English names that the query does not already contain."""
        lowered = query.lower()
        extra = [n for n in resolution.canonical_names() if n.lower() not in lowered]
        return f"{query} {' '.join(extra)}".strip() if extra else query


@lru_cache(maxsize=1)
def load_aliases(path: str = str(DEFAULT_PATH)) -> AliasIndex:
    return AliasIndex.from_csv(Path(path))