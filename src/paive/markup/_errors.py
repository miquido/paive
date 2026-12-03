from collections.abc import Callable

from haiway import ValidationError

__all__ = ("MarkupError", "make")


class MarkupError(ValueError):
    """Markup which is invalid, or not allowed by the library.

    Raised when an element or attribute is built with something the library refuses, and when a
    document exceeds the limits of rendering. Elements built directly through their ``State``
    constructors report the same refusals as a ``ValidationError`` caused by a ``MarkupError``.
    That is the refusal of one field; a rule across fields, checked once all of them are verified
    (the options of a ``Trigger`` against its event), is raised as the ``MarkupError`` itself.
    """


def make[Built](element: Callable[..., Built], /, **fields: object) -> Built:
    """Build an element or value, reporting what its checks refuse as a ``MarkupError``.

    States check themselves when built, which reports as a ``ValidationError``. The public
    constructor functions go through here so that they raise the ``MarkupError`` itself.
    """
    try:
        return element(**fields)

    except ValidationError as exc:
        if isinstance(exc.cause, MarkupError):
            raise exc.cause from None

        raise
