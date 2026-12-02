"""Load the demo projects in scripts/seed/ into the database.

Runs the same code as POST /api/projects, so the data passes the same checks. Projects
that already exist (by name) are skipped, so it is safe to run again, e.g. after a
`alembic downgrade base` wiped the tables.

    cd backend
    .venv/bin/python -m scripts.seed_demo --owner-email you@example.com
    .venv/bin/python -m scripts.seed_demo --owner-email you@example.com --dry-run

The owner must have an account already (register in the app first).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.projects import create_project
from app.models import EntityTypeCatalog, Project, User
from app.schemas.projects import (
    EntityTypeIn,
    ImportDocument,
    ImportSentence,
    ImportToken,
    ProjectCreateIn,
)
from app.services.tags import parse_tag

SEED_DIR = Path(__file__).parent / "seed"


@dataclass(frozen=True)
class DemoProject:
    name: str
    description: str
    mode: str  # "flat" | "nested"
    layers: int
    file: str
    # entity types besides the ones the file uses (for tagging the untagged sentences)
    extra_codes: tuple[str, ...] = ()


DEMO_PROJECTS = [
    DemoProject(
        name="Burmese-NestedNER v1",
        description="Nested NER with 3 layers. Some sentences are tagged, the rest are "
        "waiting for annotation; one has an unclosed span to show a BIOES error.",
        mode="nested",
        layers=3,
        file="burmese-nestedner-v1.conll",
        extra_codes=("FAC_RELIGIOUS_SITE", "DISASTER", "ORG_SPORTS_TEAM", "DAY"),
    ),
    DemoProject(
        name="BurmeseNER Flat Reference",
        description="Flat NER baseline (1 layer). Every sentence is tagged.",
        mode="flat",
        layers=1,
        file="burmese-ner-flat-reference.conll",
    ),
    DemoProject(
        name="Myanmar News Draft",
        description="Tokenized news sentences with no tags yet.",
        mode="nested",
        layers=2,
        file="myanmar-news-draft.conll",
        extra_codes=("PER", "ORG_GOVERNMENT", "URBAN_SETTLEMENT", "FAC_RELIGIOUS_SITE", "DATE"),
    ),
]


def read_conll(path: Path) -> list[ImportSentence]:
    """CoNLL: one token per line (token, POS, then one tag per layer); blank line between
    sentences."""
    sentences: list[ImportSentence] = []
    tokens: list[ImportToken] = []

    def flush() -> None:
        if tokens:
            sid = f"{path.stem}-{len(sentences) + 1}"
            sentences.append(ImportSentence(source_id=sid, tokens=list(tokens)))
            tokens.clear()

    for line in path.read_text(encoding="utf-8").splitlines():
        cols = line.strip().split("\t")
        if cols == [""]:
            flush()
            continue
        tokens.append(ImportToken(text=cols[0], tags=cols[2:]))
    flush()
    return sentences


def used_codes(sentences: list[ImportSentence]) -> set[str]:
    return {
        p.code
        for s in sentences
        for t in s.tokens
        for tag in t.tags
        if (p := parse_tag(tag)) is not None and p.code
    }


def build_body(demo: DemoProject, catalog: dict[str, EntityTypeCatalog]) -> ProjectCreateIn:
    sentences = read_conll(SEED_DIR / demo.file)
    codes = sorted(used_codes(sentences) | set(demo.extra_codes))
    missing = [c for c in codes if c not in catalog]
    if missing:
        raise SystemExit(f"{demo.file}: not in entity_type_catalog: {', '.join(missing)}")
    mapping = {"col1": "token"} | {f"col{k + 3}": f"layer{k + 1}" for k in range(demo.layers)}
    return ProjectCreateIn(
        name=demo.name,
        description=demo.description,
        language="my",
        tokenizer="none",  # CoNLL is already tokenized
        mode=demo.mode,
        layers=demo.layers,
        entity_types=[
            EntityTypeIn(
                code=c,
                label=catalog[c].label,
                group=catalog[c].group_name,
                color=catalog[c].color,
            )
            for c in codes
        ],
        document=ImportDocument(name=demo.file, format="conll", column_mapping=mapping),
        sentences=sentences,
    )


def seed(db: Session, owner_email: str, dry_run: bool = False) -> int:
    owner = db.scalar(select(User).where(func.lower(User.email) == owner_email.lower()))
    if owner is None:
        print(f"No user with email {owner_email}. Register in the app first.", file=sys.stderr)
        return 1
    catalog = {c.code: c for c in db.scalars(select(EntityTypeCatalog))}

    for demo in DEMO_PROJECTS:
        body = build_body(demo, catalog)
        exists = db.scalar(select(Project.id).where(func.lower(Project.name) == demo.name.lower()))
        summary = f"{len(body.sentences)} sentences, {len(body.entity_types)} entity types"
        if exists:
            print(f"skip    {demo.name} (already exists, id {exists})")
        elif dry_run:
            print(f"ok      {demo.name}: {summary}")
        else:
            try:
                out = create_project(body, db, owner)
            except HTTPException as e:
                print(f"failed  {demo.name}: {e.detail}", file=sys.stderr)
                return 1
            print(f"created {demo.name} (id {out.id}): {summary}, {out.completion}% complete")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--owner-email", required=True, help="account that will own the projects")
    parser.add_argument("--dry-run", action="store_true", help="check the files, write nothing")
    args = parser.parse_args()

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        return seed(db, args.owner_email, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
