"""Shared FastAPI dependencies: database session, current user, access checks."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token, hash_password
from app.db.session import get_db
from app.models import (
    Batch,
    BatchAccess,
    BatchPermission,
    Project,
    ProjectMember,
    ProjectRole,
    User,
)

DbSession = Annotated[Session, Depends(get_db)]


def _unauthorized(detail: str = "Not signed in") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"}
    )


def _dev_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            display_name=get_settings().dev_user_name,
            # random unusable hash: the dev user signs in without a password, never with one
            password_hash=hash_password(secrets.token_urlsafe(32)),
        )
        db.add(user)
        db.commit()
    return user


def get_current_user(db: DbSession, authorization: Annotated[str | None, Header()] = None) -> User:
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise _unauthorized("Use an Authorization: Bearer <token> header")
        user_id = decode_access_token(token)
        user = db.get(User, user_id) if user_id is not None else None
        if user is None or not user.is_active:
            raise _unauthorized("Token is invalid or expired")
        return user
    dev_email = get_settings().dev_user_email
    if dev_email:
        return _dev_user(db, dev_email)
    raise _unauthorized()


CurrentUser = Annotated[User, Depends(get_current_user)]


def project_role(db: Session, project_id: int, user_id: int) -> ProjectRole | None:
    return db.scalar(
        select(ProjectMember.role).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    )


def get_project_for(db: Session, user: User, project_id: int) -> tuple[Project, ProjectRole]:
    """The project if the user is a member; 404 otherwise (do not reveal it exists)."""
    project = db.get(Project, project_id)
    role = project_role(db, project_id, user.id) if project else None
    if project is None or role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project, role


def batch_access(db: Session, batch: Batch, user: User) -> BatchAccess | None:
    """Owners edit every batch; everyone else needs a batch_permissions row (spec §3)."""
    if project_role(db, batch.project_id, user.id) == ProjectRole.owner:
        return BatchAccess.edit
    return db.scalar(
        select(BatchPermission.access).where(
            BatchPermission.batch_id == batch.id, BatchPermission.user_id == user.id
        )
    )


def get_batch_for(
    db: Session, user: User, batch_id: int, *, edit: bool = False
) -> tuple[Batch, Project]:
    batch = db.get(Batch, batch_id)
    access = batch_access(db, batch, user) if batch else None
    if batch is None or access is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Batch not found")
    if edit and access != BatchAccess.edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="You can only view this batch")
    project = db.get(Project, batch.project_id)
    assert project is not None
    return batch, project
