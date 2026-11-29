"""Check imported sentences before anything is written (pure, no database).

Imported tags may break BIOES rules: they are stored as they are and show up red in the
grid, which is how an annotator corrects an existing dataset. What cannot be stored is
rejected up front: an unparseable tag, an entity type the project does not have, or a
tag on a layer the project does not have.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.schemas.projects import ImportSentence
from app.services.tags import OUTSIDE, parse_tag

MAX_PROBLEMS = 20


@dataclass
class ImportProblems:
    unknown_types: set[str]
    messages: list[str]

    def __bool__(self) -> bool:
        return bool(self.unknown_types or self.messages)

    def detail(self) -> dict:
        return {
            "message": "The file has tags that cannot be imported.",
            "unknownTypes": sorted(self.unknown_types),
            "problems": self.messages[:MAX_PROBLEMS],
            "problemCount": len(self.messages),
        }


def check_import(
    sentences: Sequence[ImportSentence], codes: set[str], layers: int
) -> ImportProblems:
    unknown: set[str] = set()
    messages: list[str] = []
    for s_idx, sent in enumerate(sentences):
        where_s = sent.source_id or str(s_idx + 1)
        for t_idx, tok in enumerate(sent.tokens):
            for k, raw in enumerate(tok.tags):
                p = parse_tag(raw)
                where = f"sentence {where_s}, token {t_idx + 1}, layer {k + 1}"
                if p is None:
                    messages.append(f'{where}: "{raw}" is not a BIOES tag')
                elif p.prefix != OUTSIDE and k >= layers:
                    messages.append(f"{where}: the project has only {layers} layer(s)")
                elif p.code is not None and p.code not in codes:
                    unknown.add(p.code)
    return ImportProblems(unknown, messages)


def sentence_text(sent: ImportSentence) -> str:
    return (
        sent.text.strip()
        if sent.text and sent.text.strip()
        else "".join(t.text for t in sent.tokens)
    )
