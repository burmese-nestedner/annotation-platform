from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator

from app.schemas.common import ApiModel, EntityCode, HexColor

TokenizerName = Literal["oppaword", "myword", "pipe", "none"]
MAX_LAYERS = 10  # projects.num_layers check constraint; the wizard offers up to 6
MAX_SENTENCES = 50_000


# ---- catalog / entity types -------------------------------------------------------------


class CatalogTypeOut(ApiModel):
    id: int
    code: str
    label: str
    group: str | None
    color: str | None


class CatalogTypeIn(ApiModel):
    code: EntityCode
    label: str = Field(min_length=1, max_length=100)
    group: str | None = Field(default=None, max_length=50)
    color: HexColor = None


class EntityTypeOut(ApiModel):
    id: int
    code: str
    label: str
    group: str | None
    color: str | None
    nestable: bool


class EntityTypeIn(ApiModel):
    code: EntityCode
    label: str = Field(min_length=1, max_length=100)
    group: str | None = Field(default=None, max_length=50)
    color: HexColor = None
    # the wizard sends "nested" and ticks it by default; "nestable" is accepted too
    nestable: bool = Field(default=True, validation_alias=AliasChoices("nestable", "nested"))


class NestingRuleIn(ApiModel):
    parent: EntityCode
    child: EntityCode


# ---- project list / detail --------------------------------------------------------------


class ProjectStats(ApiModel):
    sentences: int
    batches: int
    entity_types: int


class MemberOut(ApiModel):
    id: int
    name: str
    initials: str
    role: str


class ProjectOut(ApiModel):
    id: int
    name: str
    description: str
    mode: Literal["flat", "nested"]
    layers: int
    tokenizer: str
    language: str
    stats: ProjectStats
    completion: int  # % of sentences with at least one entity (non-O tag)
    annotators: list[MemberOut]
    role: str | None  # current user's role in the project
    created_at: datetime


class ProjectCreatedOut(ProjectOut):
    default_batch_id: int


class BatchOut(ApiModel):
    id: int
    name: str
    purpose: str
    sentence_count: int
    access: Literal["edit", "view"]
    created_at: datetime


# ---- create project (wizard step 6) -----------------------------------------------------


class ImportToken(ApiModel):
    text: str = Field(min_length=1, max_length=200)
    # one tag per layer from the mapped tag columns; omit (or []) when the file has none
    tags: list[str] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("token text is empty")
        return v


class ImportSentence(ApiModel):
    source_id: str | None = Field(default=None, max_length=100)  # id from the file
    text: str | None = None  # defaults to the tokens joined without spaces
    tokens: list[ImportToken] = Field(min_length=1)


class ImportDocument(ApiModel):
    name: str = Field(min_length=1, max_length=255)  # uploaded file name
    format: Literal["csv", "conll", "json"]
    column_mapping: dict[str, str] = Field(default_factory=dict)  # file column -> token/layerN


class ProjectCreateIn(ApiModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    language: str = Field(default="my", min_length=1, max_length=10)
    tokenizer: TokenizerName = "oppaword"
    mode: Literal["flat", "nested"]
    layers: int = Field(default=1, ge=1, le=MAX_LAYERS)
    entity_types: list[EntityTypeIn] = Field(min_length=1)
    # explicit allowed parent -> child pairs; empty = any parent, children limited by `nestable`
    nesting_rules: list[NestingRuleIn] = Field(default_factory=list)
    document: ImportDocument
    sentences: list[ImportSentence] = Field(min_length=1, max_length=MAX_SENTENCES)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("project name is empty")
        return v

    @model_validator(mode="after")
    def _check(self) -> ProjectCreateIn:
        if self.mode == "flat":
            self.layers = 1
        codes = [e.code for e in self.entity_types]
        dupes = sorted({c for c in codes if codes.count(c) > 1})
        if dupes:
            raise ValueError(f"entity type listed twice: {', '.join(dupes)}")
        known = set(codes)
        for r in self.nesting_rules:
            missing = {r.parent, r.child} - known
            if missing:
                raise ValueError(f"nesting rule uses unknown type: {', '.join(sorted(missing))}")
        return self


# ---- tokenizers -------------------------------------------------------------------------


class TokenizerOut(ApiModel):
    value: str
    label: str
    available: bool
    description: str


class TokenizeSentenceIn(ApiModel):
    id: str = Field(max_length=100)
    text: str


class TokenizeIn(ApiModel):
    tokenizer: TokenizerName
    sentences: list[TokenizeSentenceIn] = Field(min_length=1, max_length=MAX_SENTENCES)


class TokenizedSentenceOut(ApiModel):
    id: str
    tokens: list[str]


class TokenizeOut(ApiModel):
    tokenizer: str
    sentences: list[TokenizedSentenceOut]
