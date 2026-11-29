"""Annotation grid: load a batch's sentences with the current user's tags, bulk save."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, get_batch_for
from app.api.projects import load_rules
from app.models import (
    Annotation,
    AnnotationAuditLog,
    AuditAction,
    BatchSentence,
    Document,
    EntityType,
    Sentence,
    TagPrefix,
    Token,
)
from app.schemas.annotations import (
    IssueOut,
    SaveIn,
    SaveOut,
    SentenceOut,
    SentencePage,
    TokenOut,
)
from app.services.tags import OUTSIDE, format_tag, parse_tag
from app.services.validation import validate_sentence

router = APIRouter(prefix="/api/batches", tags=["annotations"])


def _tags_for(
    db: Session, batch_id: int, annotator_id: int, token_ids: list[int]
) -> dict[int, dict[int, Annotation]]:
    """token id -> layer -> the annotator's saved row."""
    out: dict[int, dict[int, Annotation]] = defaultdict(dict)
    if not token_ids:
        return out
    rows = db.scalars(
        select(Annotation).where(
            Annotation.batch_id == batch_id,
            Annotation.annotator_id == annotator_id,
            Annotation.token_id.in_(token_ids),
        )
    ).all()
    for a in rows:
        out[a.token_id][a.layer] = a
    return out


def _code_map(db: Session, project_id: int) -> dict[int, str]:
    return dict(
        db.execute(
            select(EntityType.id, EntityType.code).where(EntityType.project_id == project_id)
        ).all()
    )


def _tag_text(a: Annotation | None, codes: dict[int, str]) -> str:
    if a is None:
        return OUTSIDE
    return format_tag(a.prefix.value, codes.get(a.entity_type_id) if a.entity_type_id else None)


@router.get("/{batch_id}/sentences", response_model=SentencePage)
def list_sentences(
    batch_id: int,
    db: DbSession,
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500, alias="pageSize"),
    sentence_id: int | None = Query(default=None, alias="sentenceId"),
) -> SentencePage:
    batch, project = get_batch_for(db, user, batch_id)

    base = (
        select(Sentence)
        .join(BatchSentence, BatchSentence.sentence_id == Sentence.id)
        .join(Document, Document.id == Sentence.document_id)
        .where(BatchSentence.batch_id == batch.id)
    )
    if sentence_id is not None:
        base = base.where(Sentence.id == sentence_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    sentences = db.scalars(
        base.order_by(Document.id, Sentence.position)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    tokens_by_sentence: dict[int, list[Token]] = defaultdict(list)
    if sentences:
        for t in db.scalars(
            select(Token)
            .where(Token.sentence_id.in_([s.id for s in sentences]))
            .order_by(Token.sentence_id, Token.position)
        ).all():
            tokens_by_sentence[t.sentence_id].append(t)
    all_token_ids = [t.id for ts in tokens_by_sentence.values() for t in ts]
    saved = _tags_for(db, batch.id, user.id, all_token_ids)
    codes = _code_map(db, project.id)
    layers = range(1, project.num_layers + 1)

    return SentencePage(
        items=[
            SentenceOut(
                id=s.id,
                document_id=s.document_id,
                position=s.position,
                text=s.text,
                tokens=[
                    TokenOut(
                        id=t.id,
                        position=t.position,
                        text=t.text,
                        tags=[_tag_text(saved[t.id].get(k), codes) for k in layers],
                    )
                    for t in tokens_by_sentence[s.id]
                ],
            )
            for s in sentences
        ],
        total=total,
        page=page,
        page_size=page_size,
        layers=project.num_layers,
    )


def _invalid(message: str, errors: list[IssueOut] | None = None) -> HTTPException:
    detail: dict = {"message": message}
    if errors is not None:
        detail["errors"] = [e.model_dump(by_alias=True) for e in errors]
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)


@router.put("/{batch_id}/annotations", response_model=SaveOut)
def save_annotations(batch_id: int, body: SaveIn, db: DbSession, user: CurrentUser) -> SaveOut:
    batch, project = get_batch_for(db, user, batch_id, edit=True)
    rules, code_to_id = load_rules(db, project)

    # 1. every change must be a known tag, on a real layer, for a token in this batch
    latest: dict[tuple[int, int], str] = {}  # the last change for a cell wins
    for c in body.changes:
        p = parse_tag(c.tag)
        if p is None:
            raise _invalid(f'"{c.tag}" is not a valid tag (token {c.token_id}).')
        if c.layer > project.num_layers:
            raise _invalid(f"Layer {c.layer} does not exist; the project has {project.num_layers}.")
        if p.code is not None and p.code not in code_to_id:
            raise _invalid(f'"{p.code}" is not an entity type in this project.')
        latest[(c.token_id, c.layer)] = str(p)

    token_ids = sorted({tid for tid, _ in latest})
    token_sentence = dict(
        db.execute(
            select(Token.id, Token.sentence_id)
            .join(BatchSentence, BatchSentence.sentence_id == Token.sentence_id)
            .where(BatchSentence.batch_id == batch.id, Token.id.in_(token_ids))
        ).all()
    )
    missing = [tid for tid in token_ids if tid not in token_sentence]
    if missing:
        raise _invalid(f"Tokens not in this batch: {', '.join(map(str, missing[:10]))}")

    # 2. rebuild each touched sentence with the changes applied, then validate it whole
    sentence_ids = sorted(set(token_sentence.values()))
    tokens = db.scalars(
        select(Token)
        .where(Token.sentence_id.in_(sentence_ids))
        .order_by(Token.sentence_id, Token.position)
    ).all()
    saved = _tags_for(db, batch.id, user.id, [t.id for t in tokens])
    codes = {v: k for k, v in code_to_id.items()}

    grids: dict[int, list[list[str]]] = defaultdict(list)
    for t in tokens:
        row = [
            latest.get((t.id, k), _tag_text(saved[t.id].get(k), codes))
            for k in range(1, project.num_layers + 1)
        ]
        grids[t.sentence_id].append(row)
    errors = [
        IssueOut(
            sentence_id=sid,
            token_index=i.token_index,
            layer=i.layer,
            code=i.code,
            message=i.message,
        )
        for sid in sentence_ids
        for i in validate_sentence(grids[sid], rules)
    ]
    if errors:
        raise _invalid("Fix the highlighted tags before saving.", errors)

    # 3. write rows and the audit log in the same transaction (spec §13)
    created = updated = unchanged = 0
    for (token_id, layer), tag in sorted(latest.items()):
        p = parse_tag(tag)
        assert p is not None
        type_id = code_to_id[p.code] if p.code else None
        row = saved[token_id].get(layer)
        old = _tag_text(row, codes) if row else None
        if old == tag:
            unchanged += 1
            continue
        if row is None:
            row = Annotation(
                batch_id=batch.id,
                token_id=token_id,
                layer=layer,
                annotator_id=user.id,
                prefix=TagPrefix(p.prefix),
                entity_type_id=type_id,
            )
            db.add(row)
            db.flush()
            action = AuditAction.create
            created += 1
        else:
            row.prefix = TagPrefix(p.prefix)
            row.entity_type_id = type_id
            action = AuditAction.update
            updated += 1
        db.add(
            AnnotationAuditLog(
                actor_id=user.id,
                action=action,
                target_table="annotations",
                target_id=row.id,
                batch_id=batch.id,
                token_id=token_id,
                layer=layer,
                old_value=None if old is None else {"tag": old},
                new_value={"tag": tag, "entityTypeId": type_id},
            )
        )
    try:
        db.commit()
    except IntegrityError as e:  # another save for the same cell won the race
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="These tags changed while saving. Reload and retry."
        ) from e
    return SaveOut(
        saved_at=datetime.now(timezone.utc), created=created, updated=updated, unchanged=unchanged
    )
