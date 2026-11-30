"""Shared entity type catalog and tokenizers (wizard steps 1, 2 and 4)."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbSession
from app.models import EntityTypeCatalog
from app.schemas.projects import (
    CatalogTypeIn,
    CatalogTypeOut,
    TokenizedSentenceOut,
    TokenizeIn,
    TokenizeOut,
    TokenizerOut,
)
from app.services import tokenizers

router = APIRouter(prefix="/api", tags=["catalog"])


def _catalog_out(row: EntityTypeCatalog) -> CatalogTypeOut:
    return CatalogTypeOut(
        id=row.id, code=row.code, label=row.label, group=row.group_name, color=row.color
    )


@router.get("/entity-type-catalog", response_model=list[CatalogTypeOut])
def list_catalog(db: DbSession, _: CurrentUser) -> list[CatalogTypeOut]:
    rows = db.scalars(select(EntityTypeCatalog).order_by(EntityTypeCatalog.id)).all()
    return [_catalog_out(r) for r in rows]


@router.post(
    "/entity-type-catalog", response_model=CatalogTypeOut, status_code=status.HTTP_201_CREATED
)
def add_catalog_type(body: CatalogTypeIn, db: DbSession, _: CurrentUser) -> CatalogTypeOut:
    row = EntityTypeCatalog(
        code=body.code, label=body.label.strip(), group_name=body.group, color=body.color
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"{body.code} is already in the catalog"
        ) from e
    return _catalog_out(row)


@router.get("/tokenizers", response_model=list[TokenizerOut])
def list_tokenizers(_: CurrentUser) -> list[TokenizerOut]:
    return [
        TokenizerOut(
            value=t.value,
            label=t.label,
            description=t.description,
            available=tokenizers.is_available(t.value),
        )
        for t in tokenizers.TOKENIZERS
    ]


@router.post("/tokenize", response_model=TokenizeOut)
def tokenize(body: TokenizeIn, _: CurrentUser) -> TokenizeOut:
    try:
        out = [
            TokenizedSentenceOut(id=s.id, tokens=tokenizers.tokenize(body.tokenizer, s.text))
            for s in body.sentences
        ]
    except tokenizers.TokenizerUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e
    return TokenizeOut(tokenizer=body.tokenizer, sentences=out)
