from __future__ import annotations

import hashlib
import hmac

from fastapi import HTTPException, Request, status

from app.domain import Actor, Permission, Role, can

COOKIE_NAME = "loss_desk_actor"


def csrf_token(secret: str, actor_id: str) -> str:
    return hmac.new(secret.encode(), actor_id.encode(), hashlib.sha256).hexdigest()


def verify_csrf(secret: str, actor_id: str, supplied: str) -> None:
    expected = csrf_token(secret, actor_id)
    if not supplied or not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid form token.")


def actor_from_row(row: object | None) -> Actor | None:
    if row is None:
        return None
    return Actor(id=row["id"], name=row["name"], role=Role(row["role"]), title=row["title"])


def is_person(repositories, actor_id: str) -> bool:
    """System accounts (like the partner connection) never sign in to the web desk."""
    return actor_id in {a.id for a in repositories.list_actors(kind="person")}


def current_actor(request: Request) -> Actor | None:
    actor_id = request.cookies.get(COOKIE_NAME)
    if not actor_id:
        return None
    repositories = request.app.state.repositories
    if not is_person(repositories, actor_id):
        return None
    return repositories.get_actor(actor_id)


def require_actor(request: Request) -> Actor:
    actor = current_actor(request)
    if actor is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Choose a local role.")
    return actor


# Plain words for pages some roles can't open (week 3 client review).
PERMISSION_WORDS = {
    Permission.VIEW_SYSTEM: "This page is for the technical lead.",
}


class NotYourRole(HTTPException):
    """A signed-in person whose role can't open this page (shown as "isn't open to your role")."""


def require_permission(request: Request, permission: Permission) -> Actor:
    actor = require_actor(request)
    if not can(actor.role, permission):
        raise NotYourRole(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=PERMISSION_WORDS.get(permission, f"{actor.title} cannot perform this action."),
        )
    return actor
