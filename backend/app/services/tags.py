"""BIOES tag strings <-> (prefix, entity code)."""

from __future__ import annotations

import re
from dataclasses import dataclass

TAG_RE = re.compile(r"^([BIES])-(\S+)$")
OUTSIDE = "O"


@dataclass(frozen=True)
class Tag:
    prefix: str  # B I E S O
    code: str | None  # None for O

    def __str__(self) -> str:
        return OUTSIDE if self.prefix == OUTSIDE else f"{self.prefix}-{self.code}"


def parse_tag(tag: str | None) -> Tag | None:
    """ "O" / "" / None -> O tag, "B-PER" -> Tag("B", "PER"), anything else -> None."""
    if tag is None or tag.strip() in ("", OUTSIDE):
        return Tag(OUTSIDE, None)
    m = TAG_RE.match(tag.strip())
    return Tag(m.group(1), m.group(2)) if m else None


def format_tag(prefix: str, code: str | None) -> str:
    return OUTSIDE if prefix == OUTSIDE or code is None else f"{prefix}-{code}"
