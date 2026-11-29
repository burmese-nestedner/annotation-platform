from __future__ import annotations

from pydantic import Field, field_validator

from app.schemas.common import ApiModel, initials


class RegisterIn(ApiModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or v.startswith("@") or v.endswith("@"):
            raise ValueError("enter a valid email address")
        return v


class LoginIn(ApiModel):
    email: str
    password: str


class UserOut(ApiModel):
    id: int
    email: str
    name: str
    initials: str

    @classmethod
    def of(cls, user) -> UserOut:
        return cls(
            id=user.id,
            email=user.email,
            name=user.display_name,
            initials=initials(user.display_name),
        )


class TokenOut(ApiModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
