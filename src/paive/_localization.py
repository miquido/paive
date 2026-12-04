import re
from collections.abc import Awaitable, Mapping, MutableSequence, Sequence, Set
from functools import partial
from inspect import iscoroutinefunction
from typing import Annotated, Any, Final, Self, cast, final
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from haiway import ContextMissing, ContextStateMissing, State, Verifier, ctx
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from paive._errors import ExceptionHandler
from paive._routing import Carried, root_of
from paive.formatting import Formats
from paive.markup import MarkupError, htmx
from paive.texts import Texts

__all__ = (
    "Language",
    "Localization",
    "LocalizationMiddleware",
    "language_address",
    "localization_middleware",
    "localized_handler",
)

# what the name of the query parameter may be made of: written into addresses as it is
_PARAMETER: Final = re.compile(r"[A-Za-z0-9_.~-]+")


def _verified_parameter(value: str) -> str:
    if _PARAMETER.fullmatch(value) is None:
        raise ValueError(
            f"{value!r} is not a name of a query parameter: letters, digits and _ . ~ - only"
        )

    return value


def _same(left: str, right: str, /) -> bool:
    # language tags are case insensitive
    return left.casefold() == right.casefold()


def _names(types: Set[type[State]], /) -> str:
    return ", ".join(sorted(item.__name__ for item in types))


def _fields(state: State, /) -> Mapping[str, Any]:
    # the fields as they are, to make the value again: not ``to_mapping``, which turns the content
    # of a language, a ``State`` of any type, into plain mappings. The names are the class's own,
    # so a field added later is not silently reset
    return {attribute.name: getattr(state, attribute.name) for attribute in type(state).__FIELDS__}


@final
class Language(State):
    """One language of an application: its words, its number and date conventions, its content.

    The tag of the language is the ``lang`` of ``texts``: there is no other, so the two cannot
    disagree.

    Parameters
    ----------
    texts : Texts
        The words of the library in this language; its ``lang`` is the tag of the language.
    formats : Formats
        How numbers and moments are written in this language; the defaults of ``Formats()`` when
        not given, whatever the language of ``texts``.
    content : Sequence[State]
        The own ``State`` of the application for this language - its texts, its page strings - put
        into the context of each request in the language, to be read with ``ctx.state(Type)``. At
        most one of a type, and neither ``Texts`` nor ``Formats``, which have their own fields.

    Raises
    ------
    ValidationError
        When a field breaks its rule, as for any ``State``.
    ValueError
        When ``content`` holds two instances of a type, a ``Texts`` or a ``Formats``.
    """

    texts: Texts
    formats: Formats = Formats()
    content: Sequence[State] = ()

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)
        seen: MutableSequence[type[State]] = []
        for item in self.content:
            if isinstance(item, Texts | Formats):
                raise ValueError(
                    f"The content of the language {self.tag!r} holds a {type(item).__name__}: "
                    "give it as texts= or formats="
                )

            if type(item) in seen:
                raise ValueError(
                    f"The content of the language {self.tag!r} holds more than one "
                    f"{type(item).__name__}"
                )

            seen.append(type(item))

    @property
    def tag(self) -> str:
        """The language tag, the ``lang`` of the ``texts``."""
        return self.texts.lang

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so everything is checked."""
        return type(self)(**{**_fields(self), **values})

    def content_of[Content: State](self, kind: type[Content], /) -> Content:
        """The ``content`` of the language of the type ``kind``.

        Raises
        ------
        ValueError
            When the language has none of that type.
        """
        for item in self.content:
            if type(item) is kind:
                return cast(Content, item)

        raise ValueError(f"The language {self.tag!r} has no content of the type {kind.__name__}")

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


def _states(language: Language, /) -> Sequence[State]:
    # what the context of a request in the language holds
    return (language.texts, language.formats, *language.content)


def _kinds(language: Language, /) -> Set[type[State]]:
    return frozenset(type(item) for item in language.content)


def _tag_of(item: Any, /) -> str | None:
    # the tag of what is meant as a language, ``None`` for what is none: reported as a field later
    try:
        return Language.validate(item).tag

    except Exception:
        return None


def _spelled(default: Any, languages: Any, /) -> Any:
    # the default as the language it names spells its tag, so ``default`` is one of the tags; what
    # is none of that is left to the checks of the fields and of the constructor
    if isinstance(default, str) and isinstance(languages, Sequence):
        candidates: Sequence[Any] = cast(Sequence[Any], languages)
        for tag in map(_tag_of, candidates):
            if tag is not None and _same(tag, default):
                return tag

    return default


@final
class Localization(State):
    """The languages of an application and how a request chooses one.

    The language of a request is chosen by a query parameter, ``lang`` by default: its own, when
    its value is the tag of a language (compared without regard to case, the configured spelling
    is used); else, for a request of htmx which is not a navigation (a boosted link or form, a
    restore of history), the parameter of the page it comes from (``HX-Current-URL``), so that
    fragments and actions stay in the language of the page; else ``default``. A navigation is
    the page named by its own address. A value
    which is no tag is never an error. There is no cookie, no ``Accept-Language`` and no prefix of
    the path.

    Give it to ``application(localization=...)``. Within a request, ``Texts``, ``Formats`` and the
    ``content`` of the chosen language are in the context - overriding the ``Texts`` and the
    ``Formats`` of the ``ServerContext`` - and so is the ``Localization``, to build a language
    switch of it: ``ctx.state(Localization)``, with the tag of the language in
    ``ctx.state(Texts).lang``. A handler resolved to an address (``Action(endpoint=handler)``,
    ``address``) carries the parameter in the query unless the language is the default; text
    addresses are not changed.

    Every way of making one checks it: the constructor, ``updating``, ``copy.replace``,
    ``validate``, ``from_mapping`` and ``from_json``. The last two cannot rebuild ``content``, a
    ``State`` of any type, from plain values: they serve a localization whose languages have none.

    Parameters
    ----------
    languages : Sequence[Language]
        The languages, at least one, with different tags (compared without regard to case).
    default : str
        The tag of the language of a request which names none; one of the ``languages``, compared
        without regard to case and kept as that language spells it.
    parameter : str
        The name of the query parameter; letters, digits and ``_ . ~ -``.

    Raises
    ------
    ValidationError
        When a field breaks its rule, as for any ``State``.
    ValueError
        When ``languages`` is empty or has a tag twice, ``default`` is not one of the tags, or the
        ``content`` of a language is of other types than the one of the default language: a
        half translated language fails at start, it is not filled from the default.
    """

    languages: Sequence[Language]
    default: str
    parameter: Annotated[str, Verifier(_verified_parameter)] = "lang"

    def __init__(self, **values: Any) -> None:
        if "default" in values:
            values["default"] = _spelled(values["default"], values.get("languages"))

        super().__init__(**values)
        if not self.languages:
            raise ValueError("A localization needs at least one language")

        tags: MutableSequence[str] = []
        for language in self.languages:
            if any(_same(language.tag, tag) for tag in tags):
                raise ValueError(f"The language {language.tag!r} is given more than once")

            tags.append(language.tag)

        chosen: Language | None = self.find(self.default)
        if chosen is None:
            raise ValueError(
                f"The default language {self.default!r} is not one of the languages "
                f"({', '.join(tags)})"
            )

        expected: Set[type[State]] = _kinds(chosen)
        for language in self.languages:
            kinds: Set[type[State]] = _kinds(language)
            if kinds != expected:
                raise ValueError(
                    f"The content of the language {language.tag!r} differs from the one of the "
                    f"default language {chosen.tag!r}: missing {_names(expected - kinds) or '-'}, "
                    f"extra {_names(kinds - expected) or '-'}"
                )

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so everything is checked."""
        return type(self)(**{**_fields(self), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)

    def find(self, tag: str, /) -> Language | None:
        """The language of a tag, compared without regard to case; ``None`` for no such language."""
        for language in self.languages:
            if _same(language.tag, tag):
                return language

        return None

    @property
    def default_language(self) -> Language:
        """The language of ``default``."""
        # one of them is, checked when made
        return next(language for language in self.languages if _same(language.tag, self.default))

    @property
    def tags(self) -> Sequence[str]:
        """The tags of the languages, in the order given."""
        return tuple(language.tag for language in self.languages)


def _is_default(config: Localization, language: Language, /) -> bool:
    return _same(language.tag, config.default)


def _named(config: Localization, query: str, /) -> Language | None:
    # the last value which is a tag: what the application itself reads from the query is the last
    # value of a repeated parameter
    found: Language | None = None
    for name, value in parse_qsl(query, keep_blank_values=True):
        if name == config.parameter and (language := config.find(value)) is not None:
            found = language

    return found


def _own_path(scope: Scope, /) -> str:
    # the path the browser asked for, as it was sent (escaped): the root path of the server before
    # the path of the router, which the server may or may not have put into the path itself
    raw: bytes | None = scope.get("raw_path")
    path: str = raw.decode("latin-1") if raw else quote(str(scope.get("path", "")))
    root: str = quote(root_of(scope))
    if root and path != root and not path.startswith(f"{root}/"):
        path = f"{root}{path}"

    return path


def _page_of(scope: Scope, /) -> tuple[str, str]:
    # the page a request is for, as its path (escaped) and its query - the one owner of that. An
    # htmx request which is a navigation (a boosted link or form, a restore of history) is for the
    # page of its own address; any other - also one which replaces the body or selects a part of
    # the answer, which leave the page as it is - works on the page in ``HX-Current-URL``. Never
    # raises for what a client sends
    path: str = _own_path(scope)
    query: str = scope.get("query_string", b"").decode("latin-1")
    if scope["type"] != "http":
        return path, query

    asked = htmx.request(Request(scope))
    if asked is not None and not (asked.boosted or asked.history_restore) and asked.current_url:
        try:
            current = urlsplit(asked.current_url)

        except ValueError:
            return path, query

        return current.path or "/", current.query

    return path, query


def _language_for(config: Localization, scope: Scope, /) -> Language:
    # the language of a request, from its ASGI scope - the body is not read: its own query
    # parameter if that names a language, else the one of the page it is for (``_page_of``), else
    # the default
    found: Language | None = _named(config, scope.get("query_string", b"").decode("latin-1"))
    if found is None:
        found = _named(config, _page_of(scope)[1])

    return found or config.default_language


def _entering(config: Localization, scope: Scope, /) -> Sequence[State]:
    # what the context of the request of ``scope`` holds: its language, the localization, and the
    # parameter every address resolved in it carries - none for the default language
    language: Language = _language_for(config, scope)
    carried: Mapping[str, str] = (
        {} if _is_default(config, language) else {config.parameter: language.tag}
    )
    return (*_states(language), config, Carried(query=carried))


@final
class LocalizationMiddleware:
    def __init__(self, app: ASGIApp, localization: Localization) -> None:
        self._app: Final[ASGIApp] = app
        self._localization: Final[Localization] = localization

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self._app(scope, receive, send)
            return

        with ctx.updating(*_entering(self._localization, scope)):
            await self._app(scope, receive, send)


def localization_middleware(config: Localization, /) -> Middleware:
    """The middleware which puts the language of each request into its context.

    ``paive.application(localization=config)`` adds it itself - and also words its ``500`` page in
    the language; give it only to an application made with the constructor of Haiway or of
    Starlette, within the context of each request, first of the ``middleware`` so that the ones
    after it (the origin check, ``routing()``) see the language: ``application(context,
    routes=routes, middleware=[localization_middleware(config), routing()])``. The
    ``exception_handler`` of such an application answers outside of it, in the ``Texts`` of the
    context.

    Parameters
    ----------
    config : Localization
        The languages.

    Returns
    -------
    Middleware
        The Starlette middleware to give as ``middleware``.
    """
    return Middleware(LocalizationMiddleware, localization=config)


def _is_async(handler: ExceptionHandler, /) -> bool:
    # as Starlette decides it (``starlette._utils.is_async_callable``, which is private): a
    # coroutine function, also behind ``functools.partial``, or an object with an async ``__call__``
    while isinstance(handler, partial):
        handler = handler.func

    return iscoroutinefunction(handler) or iscoroutinefunction(getattr(handler, "__call__", None))  # noqa: B004


def localized_handler(config: Localization, handler: ExceptionHandler, /) -> ExceptionHandler:
    """The ``handler`` of failures, run in the language of the request (internal)."""

    async def answer(request: Request, exc: Exception) -> Response:
        # the failure is answered above the middleware: the language is chosen again, and a failure
        # of choosing it never hides the failure the handler was written for
        try:
            states: Sequence[State] = _entering(config, request.scope)

        except Exception:
            states = ()

        with ctx.updating(*states):
            if _is_async(handler):
                return await cast(Awaitable[Response], handler(request, exc))

            return cast(Response, await run_in_threadpool(handler, request, exc))

    return answer


def _written(path: str, /) -> str:
    # an escaped path as an address: what is not allowed in one is escaped, what is escaped stays
    # (``%2F`` is not a slash), and one slash at the start, never two, which would make the address
    # one of another host
    return "/" + quote(path, safe="/%:@!$&'()*+,;=-._~").lstrip("/")


def language_address(request: Request, tag: str, /) -> str:
    """The address of the page the request is for, in another language.

    The path and the query as a browser would send them, without scheme and host, with the
    parameter of the language set to ``tag`` and the other parameters kept. The language is always
    named, the default one too: an address without the parameter, followed over htmx without a
    navigation (``HX-Location``, a request aimed at the body), would stay in the language of the
    page it comes from.

    The page is the URL of the request itself, below the root path of the server, but for a request
    of htmx which is not a navigation (a boosted link or form, a restore of history): that one
    works on the page in ``HX-Current-URL``, which is meant. A page answered to a ``POST`` is
    the address of the ``POST``. The path is as it was sent - an escaped slash (``%2F``) stays -
    and starts with exactly one slash.

    Parameters
    ----------
    request : Request
        The request being answered, within ``paive.application(localization=...)``.
    tag : str
        The tag of the language, compared without regard to case; one of the configured ones.

    Returns
    -------
    str
        The address to link to, such as ``/tasks?page=2&lang=pl``.

    Raises
    ------
    ValueError
        When ``tag`` is not the tag of a language of the localization.
    MarkupError
        Outside a request of an application with a localization.
    """
    try:
        config: Localization = ctx.state(Localization)

    except ContextMissing, ContextStateMissing:
        raise MarkupError(
            "A language address is made while a request is served, by an application with a "
            "localization: give application(localization=Localization(...))"
        ) from None

    language: Language | None = config.find(tag)
    if language is None:
        raise ValueError(f"{tag!r} is not a language of the application ({', '.join(config.tags)})")

    path, query = _page_of(request.scope)
    kept = [
        (name, value)
        for name, value in parse_qsl(query, keep_blank_values=True)
        if name != config.parameter
    ]
    # always named, the default language too: no parameter would be the page's own language
    kept.append((config.parameter, language.tag))
    return f"{_written(path)}?{urlencode(kept)}"
