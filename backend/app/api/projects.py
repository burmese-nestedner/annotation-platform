"""Projects: Home cards, sidebar/header data, the wizard's Create Project, live validation."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, batch_access, get_project_for
from app.models import (
    Annotation,
    Batch,
    BatchPurpose,
    BatchSentence,
    Document,
    EntityType,
    NerMode,
    NestingRule,
    Project,
    ProjectMember,
    ProjectRole,
    Sentence,
    TagPrefix,
    Token,
    User,
)
from app.schemas.annotations import IssueOut, ValidateIn, ValidateOut
from app.schemas.common import initials
from app.schemas.projects import (
    BatchOut,
    EntityTypeOut,
    MemberOut,
    ProjectCreatedOut,
    ProjectCreateIn,
    ProjectOut,
    ProjectStats,
)
from app.services.importer import check_import, sentence_text
from app.services.tags import OUTSIDE, parse_tag
from app.services.validation import ProjectRules, validate_sentence

router = APIRouter(prefix="/api/projects", tags=["projects"])

DEFAULT_BATCH_NAME = "Default batch"


# ---- shared helpers ---------------------------------------------------------------------


def load_rules(db: Session, project: Project) -> tuple[ProjectRules, dict[str, int]]:
    """Validation rules for a project, plus entity code -> entity_types.id."""
    types = db.scalars(select(EntityType).where(EntityType.project_id == project.id)).all()
    code_to_id = {t.code: t.id for t in types}
    id_to_code = {t.id: t.code for t in types}
    pairs = db.execute(
        select(NestingRule.parent_type_id, NestingRule.child_type_id).where(
            NestingRule.project_id == project.id
        )
    ).all()
    rules = ProjectRules(
        num_layers=project.num_layers,
        entity_codes=set(code_to_id),
        nestable={t.code for t in types if t.nestable}
        if project.ner_mode == NerMode.nested
        else None,
        nesting_rules={(id_to_code[p], id_to_code[c]) for p, c in pairs},
    )
    return rules, code_to_id


def _count_by_project(db: Session, stmt, ids: Sequence[int]) -> dict[int, int]:
    return {pid: n for pid, n in db.execute(stmt).all()} if ids else {}


def project_outs(db: Session, projects: Sequence[Project], user: User) -> list[ProjectOut]:
    """Project cards with stats in a fixed number of queries (no per-project loop)."""
    ids = [p.id for p in projects]
    if not ids:
        return []

    sentences = _count_by_project(
        db,
        select(Document.project_id, func.count(Sentence.id))
        .join(Sentence, Sentence.document_id == Document.id)
        .where(Document.project_id.in_(ids))
        .group_by(Document.project_id),
        ids,
    )
    # a sentence counts once it has an entity; imported all-O rows do not count
    has_tag = (
        select(Annotation.id)
        .join(Token, Token.id == Annotation.token_id)
        .where(Token.sentence_id == Sentence.id, Annotation.prefix != TagPrefix.O)
        .exists()
    )
    annotated = _count_by_project(
        db,
        select(Document.project_id, func.count(Sentence.id))
        .join(Sentence, Sentence.document_id == Document.id)
        .where(Document.project_id.in_(ids), has_tag)
        .group_by(Document.project_id),
        ids,
    )
    batches = _count_by_project(
        db,
        select(Batch.project_id, func.count(Batch.id))
        .where(Batch.project_id.in_(ids))
        .group_by(Batch.project_id),
        ids,
    )
    types = _count_by_project(
        db,
        select(EntityType.project_id, func.count(EntityType.id))
        .where(EntityType.project_id.in_(ids))
        .group_by(EntityType.project_id),
        ids,
    )
    members: dict[int, list[MemberOut]] = {pid: [] for pid in ids}
    my_role: dict[int, str] = {}
    rows = db.execute(
        select(ProjectMember.project_id, ProjectMember.role, User.id, User.display_name)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id.in_(ids))
        .order_by(ProjectMember.project_id, User.display_name)
    ).all()
    for pid, role, uid, name in rows:
        members[pid].append(MemberOut(id=uid, name=name, initials=initials(name), role=role.value))
        if uid == user.id:
            my_role[pid] = role.value

    out = []
    for p in projects:
        total = sentences.get(p.id, 0)
        out.append(
            ProjectOut(
                id=p.id,
                name=p.name,
                description=p.description or "",
                mode=p.ner_mode.value,
                layers=p.num_layers,
                tokenizer=p.tokenizer,
                language=p.language,
                stats=ProjectStats(
                    sentences=total,
                    batches=batches.get(p.id, 0),
                    entity_types=types.get(p.id, 0),
                ),
                completion=round(100 * annotated.get(p.id, 0) / total) if total else 0,
                annotators=members[p.id],
                role=my_role.get(p.id),
                created_at=p.created_at,
            )
        )
    return out


# ---- read -------------------------------------------------------------------------------


@router.get("", response_model=list[ProjectOut])
def list_projects(
    db: DbSession,
    user: CurrentUser,
    search: str | None = Query(default=None, max_length=200),
) -> list[ProjectOut]:
    stmt = (
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == user.id)
        .order_by(Project.created_at.desc())
    )
    if search and search.strip():
        stmt = stmt.where(Project.name.ilike(f"%{search.strip()}%"))
    return project_outs(db, db.scalars(stmt).all(), user)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: DbSession, user: CurrentUser) -> ProjectOut:
    project, _ = get_project_for(db, user, project_id)
    return project_outs(db, [project], user)[0]


@router.get("/{project_id}/batches", response_model=list[BatchOut])
def list_batches(project_id: int, db: DbSession, user: CurrentUser) -> list[BatchOut]:
    get_project_for(db, user, project_id)
    counts = dict(
        db.execute(
            select(BatchSentence.batch_id, func.count())
            .join(Batch, Batch.id == BatchSentence.batch_id)
            .where(Batch.project_id == project_id)
            .group_by(BatchSentence.batch_id)
        ).all()
    )
    out = []
    for b in db.scalars(
        select(Batch).where(Batch.project_id == project_id).order_by(Batch.id)
    ).all():
        access = batch_access(db, b, user)
        if access is None:  # annotators only see batches assigned to them
            continue
        out.append(
            BatchOut(
                id=b.id,
                name=b.name,
                purpose=b.purpose.value,
                sentence_count=counts.get(b.id, 0),
                access=access.value,
                created_at=b.created_at,
            )
        )
    return out


@router.get("/{project_id}/entity-types", response_model=list[EntityTypeOut])
def list_entity_types(project_id: int, db: DbSession, user: CurrentUser) -> list[EntityTypeOut]:
    get_project_for(db, user, project_id)
    rows = db.scalars(
        select(EntityType).where(EntityType.project_id == project_id).order_by(EntityType.id)
    ).all()
    return [
        EntityTypeOut(
            id=t.id,
            code=t.code,
            label=t.label,
            group=t.group_name,
            color=t.color,
            nestable=t.nestable,
        )
        for t in rows
    ]


# ---- validate (no save) -----------------------------------------------------------------


@router.post("/{project_id}/validate", response_model=ValidateOut)
def validate(project_id: int, body: ValidateIn, db: DbSession, user: CurrentUser) -> ValidateOut:
    project, _ = get_project_for(db, user, project_id)
    rules, _ = load_rules(db, project)
    issues = validate_sentence(body.tags, rules)
    return ValidateOut(
        valid=not issues,
        errors=[
            IssueOut(token_index=i.token_index, layer=i.layer, code=i.code, message=i.message)
            for i in issues
        ],
    )


# ---- create (wizard step 6, one transaction) --------------------------------------------


def _name_taken() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail="A project with this name already exists")


@router.post("", response_model=ProjectCreatedOut, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreateIn, db: DbSession, user: CurrentUser) -> ProjectCreatedOut:
    if db.scalar(select(Project.id).where(func.lower(Project.name) == body.name.lower())):
        raise _name_taken()

    codes = {e.code for e in body.entity_types}
    problems = check_import(body.sentences, codes, body.layers)
    if problems:
        raise HTTPException(422, detail=problems.detail())

    try:
        project = Project(
            name=body.name,
            description=body.description,
            ner_mode=NerMode(body.mode),
            num_layers=body.layers,
            tokenizer=body.tokenizer,
            language=body.language,
            created_by=user.id,
        )
        db.add(project)
        db.flush()
        db.add(ProjectMember(project_id=project.id, user_id=user.id, role=ProjectRole.owner))

        type_ids = dict(
            zip(
                [e.code for e in body.entity_types],
                db.scalars(
                    insert(EntityType).returning(EntityType.id, sort_by_parameter_order=True),
                    [
                        {
                            "project_id": project.id,
                            "code": e.code,
                            "label": e.label.strip(),
                            "group_name": e.group,
                            "color": e.color,
                            "nestable": e.nestable,
                        }
                        for e in body.entity_types
                    ],
                ).all(),
                strict=True,
            )
        )
        rules = {(r.parent, r.child) for r in body.nesting_rules}
        if rules:
            db.execute(
                insert(NestingRule),
                [
                    {
                        "project_id": project.id,
                        "parent_type_id": type_ids[p],
                        "child_type_id": type_ids[c],
                    }
                    for p, c in sorted(rules)
                ],
            )

        document = Document(
            project_id=project.id,
            name=body.document.name,
            meta={
                "format": body.document.format,
                "columnMapping": body.document.column_mapping,
                "importedBy": user.id,
                "importedAt": datetime.now(timezone.utc).isoformat(),
                "sourceIds": [s.source_id for s in body.sentences],
            },
        )
        db.add(document)
        batch = Batch(
            project_id=project.id, name=DEFAULT_BATCH_NAME, purpose=BatchPurpose.annotation
        )
        db.add(batch)
        db.flush()

        sentence_ids = db.scalars(
            insert(Sentence).returning(Sentence.id, sort_by_parameter_order=True),
            [
                {"document_id": document.id, "position": i, "text": sentence_text(s)}
                for i, s in enumerate(body.sentences)
            ],
        ).all()
        token_rows = [
            {"sentence_id": sid, "position": j, "text": tok.text}
            for sid, s in zip(sentence_ids, body.sentences, strict=True)
            for j, tok in enumerate(s.tokens)
        ]
        token_ids = db.scalars(
            insert(Token).returning(Token.id, sort_by_parameter_order=True), token_rows
        ).all()
        db.execute(
            insert(BatchSentence),
            [{"batch_id": batch.id, "sentence_id": sid} for sid in sentence_ids],
        )

        # imported tags -> annotations by the creator, O included (one row per token+layer)
        tag_rows = []
        flat_tokens = [tok for s in body.sentences for tok in s.tokens]
        for token_id, tok in zip(token_ids, flat_tokens, strict=True):
            for k, raw in enumerate(tok.tags[: body.layers]):
                p = parse_tag(raw)
                assert p is not None  # checked by check_import
                tag_rows.append(
                    {
                        "batch_id": batch.id,
                        "token_id": token_id,
                        "layer": k + 1,
                        "annotator_id": user.id,
                        "prefix": TagPrefix(p.prefix),
                        "entity_type_id": None if p.prefix == OUTSIDE else type_ids[p.code],
                    }
                )
        if tag_rows:
            db.execute(insert(Annotation), tag_rows)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if "uq_projects_name" in str(e.orig):
            raise _name_taken() from e
        raise

    out = project_outs(db, [project], user)[0]
    return ProjectCreatedOut(**out.model_dump(), default_batch_id=batch.id)
