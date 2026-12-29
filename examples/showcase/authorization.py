"""The authorization page: roles, who holds them and the permissions which follow."""

from collections.abc import Mapping, Sequence
from typing import Literal

from haiway import ctx
from starlette.responses import Response

from examples.showcase import roles, views
from examples.showcase.languages import ShowcaseTexts
from examples.showcase.roles import ALL_PERMISSIONS, PERMISSIONS, Role, RoleForm
from paive import (
    Action,
    Address,
    FieldMessage,
    FormErrors,
    Node,
    Submitted,
    Target,
    action,
    address,
    fragment,
    refusal,
    screen,
    ui,
    update,
    view,
)
from paive.components import Column, DescribedOption, NavTab, Row
from paive.markup import ReplaceUrl, Styles, htmx

type PanelTab = Literal["roles", "bindings", "effective"]

FORM_LIMIT = 16_384  # bytes of the form of a role

# the two cards side by side, wrapping on a narrow screen: the list is the narrow one, the editor
# takes twice its share
CARDS = htmx.style(display="flex", flex_wrap="wrap", gap="1.25rem", align_items="flex-start")
ROLES_COLUMN = htmx.style(flex="1 1 300px", max_width="440px", min_width=0)
EDITOR_COLUMN = htmx.style(flex="2 1 520px", min_width=0)
FIELDS_ROW = htmx.style(
    display="flex", flex_wrap="wrap", gap="1rem", when={" > *": {"flex": "1 1 220px"}}
)
# the groups of permissions, each a tile of its own (`checkbox_set`)
GROUPS = htmx.style(
    display="grid",
    grid_template_columns="repeat(auto-fill, minmax(240px, 1fr))",
    gap="0.75rem",
    align_items="start",
)
# the fields of the editor stand apart as the parts of a stack do. The sticky row of the buttons
# covers the bottom of the form: a control which the keyboard reaches is scrolled to above it, by
# the height of the row (padding and buttons)
FIELDS = htmx.style(
    display="flex",
    flex_direction="column",
    gap="var(--pv-gap)",
    when={" input": {"scroll-margin-bottom": "4.5rem"}},
)
# the heading of the permissions with its hint, and 12px below them the groups
# a heading with its muted line 4px under it: the margins of the heading and the text are the
# gap's job here
HEADED = htmx.style(
    display="flex",
    flex_direction="column",
    gap="0.25rem",
    when={" > *": {"margin": "0"}},
)
# the title of the editor stands apart from its form
EDITOR_HEAD = htmx.style(padding_bottom="var(--pv-gap)")
PERMISSIONS_BLOCK = htmx.style(display="flex", flex_direction="column", gap="0.75rem")
# the note of the footer: an icon and a small muted line
FOOTNOTE = htmx.style(
    display="flex", align_items="center", gap="0.5rem", color="var(--pv-muted)", font_size="0.75rem"
)
STYLES = Styles.of(
    CARDS,
    ROLES_COLUMN,
    EDITOR_COLUMN,
    FIELDS_ROW,
    GROUPS,
    FIELDS,
    HEADED,
    EDITOR_HEAD,
    PERMISSIONS_BLOCK,
    FOOTNOTE,
)

REMOVAL = Target(id="role-removal")  # the dialog which asks before a role is deleted


def values_of(role: Role | None, /) -> Mapping[str, Sequence[str]]:
    """What the form of a role sends for it: to fill the editor; none for a new role."""
    if role is None:
        return {}

    return {"name": [role.name], "description": [role.description], "permissions": role.permissions}


def permission_group_id(group: str, /) -> str:
    return f"permissions-{group}"


@view(name="roles-list")
def roles_list(selected: str | None, text: str, /) -> Node:
    """The table of the roles whose name holds ``text``, the ``selected`` one current."""
    words = ctx.state(ShowcaseTexts)
    return ui.region(
        ui.table(
            [
                Column(name=words.role),
                Column(name=words.permissions, numeric=True),
                Column(name=words.bindings, numeric=True),
            ],
            (
                Row(
                    cells=[
                        ui.hstack(
                            htmx.span(
                                ui.link(role.name, href=role_page.at(role.name)),
                                css=views.TITLE_LINK,
                            ),
                            ui.badge(words.system) if role.system else None,
                            gap="small",
                        ),
                        str(len(role.permissions)),
                        str(roles.bound(role.name)),
                    ],
                    current=role.name == selected,
                )
                for role in roles.find(text)
            ),
            label=words.roles,
            empty=words.no_role_match,
            row_headers=True,
        ),
        id=roles_list.target(),
        # a filter, a save or a delete rebuilds the whole table: not to be read out each time
        live="off",
    )


@view(name="roles-card")
def roles_card(selected: str | None, /) -> Node:
    """The list of the roles: a filter, the table and the note on system roles."""
    words = ctx.state(ShowcaseTexts)
    return htmx.div(
        ui.card(
            ui.hstack(
                ui.heading(words.roles, level=2),
                ui.link_button(
                    words.new_role, href=new_role, variant="secondary", size="small", icon="plus"
                ),
                justify="between",
            ),
            ui.search(
                words.filter_roles,
                name="filter",
                # the table is built again with the role which is open current
                endpoint=roles_filter.at(role=selected),
                target=roles_list.target(),
                placeholder=words.filter_roles,
            ),
            roles_list(selected, ""),
            ui.text(words.system_note, size="small", tone="muted"),
        ),
        css=ROLES_COLUMN,
    )


@view(name="role-editor")
def role_editor(
    role: Role | None,
    values: Mapping[str, Sequence[str]],
    errors: Mapping[str, str],
    /,
) -> Node:
    """The editor of a ``role``, or of a new one: built from what was sent (or from the role, to
    start with), so the page, the refused form and the saved one are the same markup."""
    words = ctx.state(ShowcaseTexts)
    chosen = frozenset(values.get("permissions", ()))
    removable = role is not None and not role.system
    first_group = next(iter(PERMISSIONS))

    def sent(name: str) -> str:
        return next(iter(values.get(name, ())), "")

    return htmx.div(
        ui.card(
            htmx.div(
                ui.hstack(
                    htmx.div(
                        ui.heading(words.new_role if role is None else role.name, level=2),
                        ui.text(
                            words.role_used_by.format(count=roles.bound(role.name)),
                            size="small",
                            tone="muted",
                        )
                        if role
                        else None,
                        css=HEADED,
                    ),
                    # a role which is not saved has nothing to delete
                    (
                        ui.open_dialog(
                            [ui.icon("trash", size="small"), words.delete_role],
                            target=REMOVAL,
                            variant="subtle-danger",
                            size="small",
                        )
                        if removable
                        else ui.button(
                            words.delete_role,
                            variant="subtle-danger",
                            size="small",
                            disabled=True,
                            icon="trash",
                        )
                    ),
                    justify="between",
                    align="start",
                ),
                css=EDITOR_HEAD,
            ),
            ui.form(
                htmx.div(
                    ui.error_summary(
                        *(FieldMessage(field=name, message=text) for name, text in errors.items()),
                        ids={"permissions": permission_group_id(first_group)},
                    ),
                    htmx.div(
                        ui.field(
                            words.role_name,
                            name="name",
                            value=sent("name"),
                            error=errors.get("name"),
                            required=True,
                            max_length=roles.NAME_MAX,
                            pattern=roles.NAME_PATTERN.pattern,
                            hint=words.role_name_hint,
                        ),
                        ui.field(
                            words.role_description,
                            name="description",
                            value=sent("description"),
                            error=errors.get("description"),
                            max_length=roles.DESCRIPTION_MAX,
                            hint=words.role_description_hint,
                        ),
                        css=FIELDS_ROW,
                    ),
                    htmx.div(
                        htmx.div(
                            ui.heading(words.permissions, level=3),
                            ui.text(words.permissions_hint, size="small", tone="muted"),
                            css=HEADED,
                        ),
                        htmx.div(
                            *(
                                ui.checkbox_set(
                                    group,
                                    name="permissions",
                                    id=permission_group_id(group),
                                    options=[
                                        DescribedOption(
                                            value=key,
                                            description=words.permission_descriptions[key],
                                        )
                                        for key in keys
                                    ],
                                    values=[key for key in keys if key in chosen],
                                    mono=True,
                                    # the one error of the permissions is shown on the first group
                                    error=errors.get("permissions")
                                    if group == first_group
                                    else None,
                                )
                                for group, keys in PERMISSIONS.items()
                            ),
                            css=GROUPS,
                        ),
                        css=PERMISSIONS_BLOCK,
                    ),
                    css=FIELDS,
                ),
                ui.form_actions(
                    htmx.div(
                        ui.icon("info", size="small"), htmx.span(words.changes_apply), css=FOOTNOTE
                    ),
                    ui.hstack(
                        ui.unsaved_status(),
                        ui.button(words.discard, "reset", variant="secondary"),
                        ui.button(words.save_role, "submit", icon="check"),
                    ),
                    sticky=True,
                    align="between",
                ),
                endpoint=create_role if role is None else save_role.at(role.name),
                method="post" if role is None else "put",
                label=words.role,
                native_validation=False,  # the server answers with every error, summary included
            ),
        ),
        ui.confirm_dialog(
            id=REMOVAL,
            title=words.delete_role_title,
            message=words.delete_role_message.format(name=role.name),
            action=Action(endpoint=delete_role.at(role.name)),
            confirm_label=words.delete_role,
            confirm_icon="trash",
        )
        if role is not None and removable
        else None,
        css=EDITOR_COLUMN,
    )


def bindings_panel() -> Node:
    words = ctx.state(ShowcaseTexts)
    return ui.card(
        ui.table(
            [Column(name=words.member), Column(name=words.role)],
            ([binding.member, binding.role] for binding in roles.BINDINGS),
            label=words.bindings,
            row_headers=True,
        ),
        title=words.bindings,
        heading_level=2,
    )


def effective_panel() -> Node:
    words = ctx.state(ShowcaseTexts)
    return ui.card(
        ui.table(
            [Column(name=words.permissions), Column(name=words.granted_by)],
            (
                [
                    ui.text(key, mono=True, inline=True),
                    ", ".join(roles.granting(key)) or words.no_roles,
                ]
                for key in ALL_PERMISSIONS
            ),
            label=words.tab_effective,
            row_headers=True,
        ),
        title=words.tab_effective,
        heading_level=2,
    )


@view(name="authorization-views")
def authorization_views(tab: PanelTab, role: Role | None, /) -> Node:
    """The tabs and the panel of the one chosen, which every tab answers with whole.

    ``role`` is the one the editor of the roles tab opens, none for a new one.
    """
    words = ctx.state(ShowcaseTexts)
    match tab:
        case "roles":
            panel = htmx.div(
                roles_card(None if role is None else role.name),
                role_editor(role, values_of(role), {}),
                css=CARDS,
            )

        case "bindings":
            panel = bindings_panel()

        case "effective":
            panel = effective_panel()

    return ui.region(
        ui.vstack(
            ui.nav_tabs(
                NavTab(
                    label=words.tab_roles,
                    endpoint=panel_of.at("roles"),
                    push_url=roles_page,
                    icon="users",
                ),
                NavTab(
                    label=words.tab_bindings,
                    endpoint=panel_of.at("bindings"),
                    push_url=bindings_page,
                    icon="link",
                ),
                NavTab(
                    label=words.tab_effective,
                    endpoint=panel_of.at("effective"),
                    push_url=effective_page,
                    icon="key-round",
                    count=len(ALL_PERMISSIONS),
                ),
                current=PAGES[tab],
                target=authorization_views.target(),
                label=words.authorization_views,
            ),
            panel,
        ),
        id=authorization_views.target(),
        live="off",
    )


def authorization_page(tab: PanelTab, role: Role | None, /) -> Response:
    words = ctx.state(ShowcaseTexts)
    return views.shell(
        words.authorization,
        authorization_views(tab, role),
        description=words.authorization_lead,
    )


@screen("/authorization")
async def roles_page() -> Response:
    return authorization_page("roles", roles.first())


@screen("/authorization/new", parent=roles_page)
async def new_role() -> Response:
    return authorization_page("roles", None)


@screen("/authorization/roles/{name}", parent=roles_page)
async def role_page(name: str) -> Response:
    role = roles.ROLES.get(name)
    if role is None:
        words = ctx.state(ShowcaseTexts)
        return views.shell(
            words.authorization,
            ui.empty_state(
                words.role_not_found,
                title=words.no_such_role,
                heading_level=2,
                actions=ui.link_button(words.to_the_roles, href=roles_page),
            ),
            status_code=404,
        )

    return authorization_page("roles", role)


@screen("/authorization/bindings", parent=roles_page)
async def bindings_page() -> Response:
    return authorization_page("bindings", None)


@screen("/authorization/effective", parent=roles_page)
async def effective_page() -> Response:
    return authorization_page("effective", None)


# the whole page of each tab, which the tab puts in the history
PAGES: Mapping[PanelTab, Address] = {
    "roles": roles_page,
    "bindings": bindings_page,
    "effective": effective_page,
}


@fragment("/authorization/panel/{tab}")
async def panel_of(tab: PanelTab) -> Response:
    """The tabs with the panel of the tab asked for."""
    return update(authorization_views(tab, roles.first() if tab == "roles" else None))


@fragment("/authorization/filter")
async def roles_filter(
    role: str | None = None,
    filter: str = "",  # noqa: A002 - the name of the search field
) -> Response:
    """The table of the roles which the text typed matches."""
    return update(roles_list(role, filter))


def name_missing() -> Mapping[str, str]:
    return {"name": ctx.state(ShowcaseTexts).name_missing}


@action("/authorization/roles", limit=FORM_LIMIT, messages=name_missing)
async def create_role(submitted: Submitted[RoleForm]) -> Response:
    return saved_role(None, submitted)


@action("/authorization/roles/{name}", method="put", limit=FORM_LIMIT, messages=name_missing)
async def save_role(submitted: Submitted[RoleForm], name: str) -> Response:
    """Change a role, a rename too."""
    role = roles.ROLES.get(name)
    if role is None:
        return refusal(ctx.state(ShowcaseTexts).no_such_role, status_code=404)

    return saved_role(role, submitted)


def saved_role(role: Role | None, submitted: Submitted[RoleForm], /) -> Response:
    """Save what was sent as a new role or as ``role``: the list and the editor again."""
    words = ctx.state(ShowcaseTexts)
    match submitted.result:
        case FormErrors(fields=errors):
            return update(role_editor(role, submitted.values, errors), status_code=422)

        case form if form.name in roles.ROLES and (role is None or form.name != role.name):
            errors = {"name": words.role_name_taken}
            return update(role_editor(role, submitted.values, errors), status_code=422)

        case form:
            saved = roles.add(form) if role is None else roles.change(role, form)
            return update(
                roles_card(saved.name),
                role_editor(saved, values_of(saved), {}),
                ui.toast(words.role_saved.format(name=saved.name), tone="success"),
                # a reload shows the role which was saved, under its new name
                navigate=ReplaceUrl(url=address(role_page.at(saved.name))),
            )


@action("/authorization/roles/{name}", method="delete")
async def delete_role(name: str) -> Response:
    """Delete a role and its bindings, and show the one which takes its place."""
    words = ctx.state(ShowcaseTexts)
    role = roles.ROLES.get(name)
    if role is None:
        return refusal(words.no_such_role, status_code=404)

    if role.system:
        return refusal(words.system_role_kept, status_code=409)

    taken = roles.remove(role)
    return update(
        roles_card(taken.name),
        role_editor(taken, values_of(taken), {}),
        ui.toast(words.role_deleted.format(name=role.name), tone="success"),
        navigate=ReplaceUrl(url=address(role_page.at(taken.name))),
    )
