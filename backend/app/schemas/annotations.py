from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.schemas.common import ApiModel


class TokenOut(ApiModel):
    id: int
    position: int
    text: str
    tags: list[str]  # one per layer, "O" where nothing is saved


class SentenceOut(ApiModel):
    id: int
    document_id: int
    position: int
    text: str
    tokens: list[TokenOut]


class SentencePage(ApiModel):
    items: list[SentenceOut]
    total: int
    page: int
    page_size: int
    layers: int


class IssueOut(ApiModel):
    sentence_id: int | None = None
    token_index: int  # 0-based position in the sentence
    layer: int  # 1-based
    code: str
    message: str


class ValidateIn(ApiModel):
    # tags[i][k] = token i, layer k+1; missing layers count as O
    tags: list[list[str]] = Field(max_length=2000)


class ValidateOut(ApiModel):
    valid: bool
    errors: list[IssueOut]


class TagChange(ApiModel):
    token_id: int
    layer: int = Field(ge=1)
    tag: str = Field(max_length=60)


class SaveIn(ApiModel):
    changes: list[TagChange] = Field(min_length=1, max_length=20_000)


class SaveOut(ApiModel):
    saved_at: datetime
    created: int
    updated: int
    unchanged: int
