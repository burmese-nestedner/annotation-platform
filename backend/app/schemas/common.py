"""Request/response models. JSON keys are camelCase to match the frontend types."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,49}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


def _code(v: str) -> str:
    v = v.strip().upper()
    if not CODE_RE.match(v):
        raise ValueError(
            "use capital letters, digits and _ only, starting with a letter (max 50), e.g. ORG_NGO"
        )
    return v


def _color(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    if not COLOR_RE.match(v):
        raise ValueError("use a hex colour such as #a78bfa")
    return v.lower()


EntityCode = Annotated[str, AfterValidator(_code)]
HexColor = Annotated[str | None, AfterValidator(_color)]


def initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:1].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()
