"""The form an action is sent: ``Submitted``, and how it is read (internal but for the type)."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated, Any, Final, Self, final, get_origin

from haiway import Sensitive, State
from starlette.exceptions import HTTPException
from starlette.requests import Request

from paive._bodies import MultipartForm, UploadedFile, read_form_values, read_multipart
from paive.binding import FormErrors, bind_form, field_shapes, given_by_field, unwrapped

__all__ = (
    "FormReader",
    "FormRules",
    "Submitted",
    "is_submitted",
)


@final
class Submitted[F: State](State):
    """The form sent to an ``action``, its first parameter: what was sent, and what it was read as.

    ::

        @action("/tasks/{task_id}", method="put", limit=65_536)
        async def save_task(submitted: Submitted[TaskForm], task_id: int) -> Response:
            match submitted.result:
                case FormErrors() as errors:
                    return update(
                        task_form(task_id, submitted.values, errors.fields), status_code=422
                    )

                case form:
                    ...

    ``F`` is the ``State`` which ``bind_form`` makes of the form. A refused form is the handler's to
    answer, with ``422`` and the form again. In a test make one:
    ``await save_task(Submitted(values={}, files={}, result=TaskForm(title="A")), task_id=7)``.

    Parameters
    ----------
    values : Mapping[str, Sequence[str]]
        Every value of every field which is no file, as sent - blank ones too, not stripped -, to
        write the form again. Not shown when a ``Submitted`` is printed, as a secret may be in it.
    files : Mapping[str, Sequence[UploadedFile]]
        The files by the name of their field, each one with a file chosen; empty for a form which is
        not ``multipart/form-data``.
    result : F | FormErrors
        What ``bind_form`` made of ``values``.
    """

    values: Annotated[Mapping[str, Sequence[str]], Sensitive]
    files: Mapping[str, Sequence[UploadedFile]]
    result: F | FormErrors


@final
@dataclass(frozen=True, slots=True)
class FormRules:
    """How an action reads its form, whatever the form is (internal)."""

    limit: int
    strip: bool
    # fixed, or made for each request, in its context
    messages: Mapping[str, str] | Callable[[], Mapping[str, str]]


def is_submitted(annotation: Any, /) -> bool:
    """Whether a parameter is a ``Submitted``, with or without its ``State`` (internal)."""
    kind: Any = unwrapped(annotation)
    return get_origin(kind) is Submitted or (isinstance(kind, type) and issubclass(kind, Submitted))


@final
@dataclass(frozen=True, slots=True)
class FormReader:
    """The form of one action (internal)."""

    # the ``Submitted`` of the ``state``, as the parameter is annotated
    kind: type[Submitted[State]]
    state: type[State]
    rules: FormRules

    @classmethod
    def of(cls, annotation: Any, rules: FormRules, /, *, where: str) -> Self:
        """The reader of the form of a parameter, checked; ``where`` names the parameter.

        Raises
        ------
        TypeError
            When the ``Submitted`` does not say what it is read as, ``bind_form`` cannot read that,
            or a message is of no field of it.
        """
        kind: Any = unwrapped(annotation)
        arguments: Sequence[Any] = getattr(kind, "__args__", ())
        state: Any = unwrapped(arguments[0]) if arguments else None
        if not (isinstance(state, type) and issubclass(state, State)):
            raise TypeError(f"{where} does not say what its form is read as: Submitted[TaskForm]")

        # those of a function are checked by ``bind_form``, once it is called
        fixed: Mapping[str, str] = {} if callable(rules.messages) else rules.messages
        given_by_field(state, field_shapes(state), fixed, what="messages")
        return cls(kind=kind, state=state, rules=rules)

    async def read(self, request: Request, /) -> Submitted[State]:
        """Read the form of ``request``.

        Raises
        ------
        HTTPException
            With ``413`` when the body is above the limit, and ``400`` as the readers raise it.
        """
        limit: Final = self.rules.limit
        values: Mapping[str, Sequence[str]] | None
        files: Mapping[str, Sequence[UploadedFile]] = {}
        if request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
            form: MultipartForm | None = await read_multipart(request, limit=limit)
            values = None if form is None else form.fields
            files = {} if form is None else form.files

        else:
            # blank values too, as a multipart form has them: what was cleared is written cleared
            values = await read_form_values(request, limit=limit, keep_blank_values=True)

        if values is None:
            raise HTTPException(HTTPStatus.CONTENT_TOO_LARGE)

        messages = self.rules.messages
        return self.kind(
            values=values,
            files=files,
            result=bind_form(
                self.state,
                values,
                messages=messages() if callable(messages) else messages,
                strip=self.rules.strip,
            ),
        )
