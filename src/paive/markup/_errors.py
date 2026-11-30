__all__ = ("MarkupError",)


class MarkupError(ValueError):
    """Markup which is invalid, or not allowed by the library.

    Raised when an element or attribute is built with something the library refuses, and when a
    document exceeds the limits of rendering. Elements built directly through their ``State``
    constructors report the same refusals as a ``ValidationError`` caused by a ``MarkupError``.
    That is the refusal of one field; a rule across fields, checked once all of them are verified
    (the options of a ``Trigger`` against its event), is raised as the ``MarkupError`` itself.
    """
