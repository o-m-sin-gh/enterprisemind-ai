"""Roles, permissions and document access rules (one place, enforced server-side).

Roles (PLANNING §1.2): employee, hr_manager, it_admin, sys_admin. Every role is also an
employee: it can use the assistant for its own records. Being someone's manager is a
relationship, not a role; the leave service checks it per request.

Document access: a role sees a document if one of its grants matches the document's access
level and department. The same grants become a SQL condition in every retriever, so search,
RAG, the agents and the MCP server all filter in the database, before ranking.
"""

from __future__ import annotations

from dataclasses import replace

from enterprisemind.db.models import AccessLevel
from enterprisemind.retrieval.base import SearchFilters

ROLES = ("employee", "hr_manager", "it_admin", "sys_admin")

_BASE = {"assistant:use", "documents:read"}
PERMISSIONS: dict[str, frozenset[str]] = {
    "employee": frozenset(_BASE),
    "hr_manager": frozenset(_BASE | {"leave:review_all"}),
    "it_admin": frozenset(_BASE | {"tickets:approve_access"}),
    "sys_admin": frozenset(_BASE | {"documents:manage", "audit:read", "runs:read_all", "ops:read"}),
}

_OPEN = frozenset({AccessLevel.PUBLIC.value, AccessLevel.INTERNAL.value})
ALL_LEVELS = frozenset(a.value for a in AccessLevel)

# (access levels, departments or None for all departments)
Grant = tuple[frozenset[str], frozenset[str] | None]
DOCUMENT_GRANTS: dict[str, tuple[Grant, ...]] = {
    "employee": ((_OPEN, None),),
    "hr_manager": ((_OPEN, None), (frozenset({"confidential", "restricted"}), frozenset({"hr"}))),
    "it_admin": ((_OPEN, None), (frozenset({"confidential"}), frozenset({"it", "security"}))),
    "sys_admin": ((_OPEN, None), (frozenset({"confidential"}), None)),
}  # fmt: skip


def has_permission(role: str, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, frozenset())


def can_read_document(role: str, access_level: str, department: str) -> bool:
    return any(
        access_level in levels and (depts is None or department.lower() in depts)
        for levels, depts in DOCUMENT_GRANTS.get(role, ())
    )


def readable_levels(role: str) -> frozenset[str]:
    return frozenset().union(*(levels for levels, _ in DOCUMENT_GRANTS.get(role, ())))


def scoped_filters(role: str, requested: SearchFilters | None = None) -> SearchFilters:
    """The caller's filters narrowed to what the role may read. A request can only narrow
    its scope: asking for ``restricted`` without a grant simply matches nothing extra."""
    f = requested or SearchFilters(access_levels=ALL_LEVELS)
    return replace(
        f,
        access_levels=frozenset(f.access_levels) & readable_levels(role),
        grants=DOCUMENT_GRANTS.get(role, ()),
    )
