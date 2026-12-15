"""The roles of the showcase: who can do what, kept in memory, and what the pages ask of them."""

import re
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from typing import Annotated

from haiway import State, Verifier, ctx

from examples.showcase.languages import ShowcaseTexts
from paive import FieldError

# the permissions by group, each a key of the group and what it allows (their words, in the language
# of the request: ``ShowcaseTexts.permission_descriptions``)
PERMISSIONS: Mapping[str, Sequence[str]] = {
    "tasks": ("tasks:read", "tasks:write", "tasks:assign", "tasks:delete"),
    "activity": ("activity:read", "activity:export"),
    "flow": ("flow:read", "flow:advance", "flow:configure"),
    "chat": ("chat:read", "chat:send", "chat:moderate"),
    "files": ("files:read", "files:upload", "files:delete"),
    "authorization": ("audit:read", "roles:read", "roles:admin"),
}
ALL_PERMISSIONS: Sequence[str] = tuple(key for keys in PERMISSIONS.values() for key in keys)
NAME_PATTERN = re.compile(r"[a-z0-9\-]+")
NAME_MAX = 40
DESCRIPTION_MAX = 120


class Role(State):
    name: str
    description: str
    permissions: Sequence[str]  # in the order of ``ALL_PERMISSIONS``
    system: bool = False  # a system role can be changed, never deleted


class Binding(State):
    """A member who holds a role."""

    member: str
    role: str  # the name of a role


def _name(value: str) -> str:
    words = ctx.state(ShowcaseTexts)
    if len(value) > NAME_MAX:
        raise FieldError(words.name_long.format(limit=NAME_MAX))

    if not NAME_PATTERN.fullmatch(value):
        raise FieldError(words.role_name_pattern)

    return value


def _description(value: str) -> str:
    if len(value) > DESCRIPTION_MAX:
        raise FieldError(ctx.state(ShowcaseTexts).name_long.format(limit=DESCRIPTION_MAX))

    return value


def _permissions(value: Sequence[str]) -> Sequence[str]:
    # a permission chosen twice is kept once; the form offers only the ones listed
    if any(key not in ALL_PERMISSIONS for key in value):
        raise FieldError(ctx.state(ShowcaseTexts).unknown_permission)

    return tuple(key for key in ALL_PERMISSIONS if key in value)


class RoleForm(State):
    """What the form of a role sends; ``bind_form`` reads it and says what is wrong."""

    name: Annotated[str, Verifier(_name)]
    description: Annotated[str, Verifier(_description)] = ""
    permissions: Annotated[Sequence[str], Verifier(_permissions)] = ()


# the roles in the order they are shown, by name, and who holds which
ROLES: MutableMapping[str, Role] = {}
BINDINGS: MutableSequence[Binding] = []

START_ROLES: Sequence[Role] = (
    Role(
        name="admin",
        description="Everything, including who may do what",
        permissions=ALL_PERMISSIONS,
        system=True,
    ),
    Role(
        name="editor",
        description="Edits tasks and moves them through the flow",
        permissions=(
            "tasks:read",
            "tasks:write",
            "tasks:assign",
            "flow:read",
            "flow:advance",
            "chat:read",
            "chat:send",
            "files:read",
            "files:upload",
        ),
    ),
    Role(
        name="reviewer",
        description="Reads and edits tasks and takes part in the chat",
        permissions=("tasks:read", "tasks:write", "activity:read", "chat:read", "chat:send"),
    ),
    Role(
        name="viewer",
        description="Reads everything except the audit log",
        permissions=(
            "tasks:read",
            "activity:read",
            "flow:read",
            "chat:read",
            "files:read",
            "roles:read",
        ),
    ),
    Role(
        name="auditor",
        description="Reads the audit log and exports the activity",
        permissions=("activity:read", "activity:export", "audit:read"),
    ),
)
# by role: the members who hold it
START_BINDINGS: Mapping[str, Sequence[str]] = {
    "admin": ("Ada Lovelace",),
    "editor": ("Grace Hopper", "Linus Torvalds", "Margaret Hamilton"),
    "reviewer": ("Alan Turing", "Katherine Johnson"),
    "viewer": ("Edsger Dijkstra", "Barbara Liskov", "Donald Knuth", "Radia Perlman"),
    "auditor": ("Dennis Ritchie",),
}


def reset() -> None:
    """Put the sample roles and bindings back."""
    ROLES.clear()
    ROLES.update((role.name, role) for role in START_ROLES)
    BINDINGS[:] = [
        Binding(member=member, role=role)
        for role, members in START_BINDINGS.items()
        for member in members
    ]


reset()


def first() -> Role:
    """The role the page shows to start with: the first one, which is a system role, so there is
    always one."""
    return next(iter(ROLES.values()))


def bound(name: str, /) -> int:
    """How many bindings a role has."""
    return sum(1 for binding in BINDINGS if binding.role == name)


def granting(permission: str, /) -> Sequence[str]:
    """The names of the roles which hold a permission."""
    return [role.name for role in ROLES.values() if permission in role.permissions]


def find(text: str, /) -> Sequence[Role]:
    """The roles whose name holds the text."""
    return [role for role in ROLES.values() if text.strip().lower() in role.name]


def add(form: RoleForm, /) -> Role:
    role = Role(name=form.name, description=form.description, permissions=form.permissions)
    ROLES[role.name] = role
    return role


def change(role: Role, form: RoleForm, /) -> Role:
    """Change a role, renamed too: it keeps its place and its bindings follow the name."""
    changed = role.updating(
        name=form.name, description=form.description, permissions=form.permissions
    )
    placed = {
        (changed.name if name == role.name else name): changed if name == role.name else kept
        for name, kept in ROLES.items()
    }
    ROLES.clear()
    ROLES.update(placed)
    BINDINGS[:] = [
        binding.updating(role=changed.name) if binding.role == role.name else binding
        for binding in BINDINGS
    ]
    return changed


def remove(role: Role, /) -> Role:
    """Delete a role with its bindings, and give the role which takes its place on the page: the
    one after it, else the one before."""
    names = list(ROLES)
    index = names.index(role.name)
    taken = ROLES[names[index + 1 if index + 1 < len(names) else index - 1]]
    del ROLES[role.name]
    BINDINGS[:] = [binding for binding in BINDINGS if binding.role != role.name]
    return taken
