from collections.abc import Sequence
from typing import Annotated

from haiway import State, Verifier

from paive._origin_text import verified_origins

__all__ = ("MediaSources",)


class MediaSources(State):
    """The other origins the audio and video of a page are played from - a ``State`` of the context.

    By default a page plays only the audio and video its own site sends: ``page_policy`` allows
    ``media-src 'self'``. A file kept elsewhere - an object store, a CDN - is played when its origin
    is listed here, as ``media-src`` carries exactly those origins besides ``'self'``. Read from the
    context as ``Branding`` and ``Texts`` are::

        async with ctx.scope("app", MediaSources(origins=("https://media.example.com",))):
            ...

    Parameters
    ----------
    origins : Sequence[str]
        Each an origin exactly - ``https://media.example.com`` or ``https://media.example.com:8443``:
        a scheme, a host and an optional port, no path, query or trailing slash, in lower case,
        without the default port of the scheme, the host a name in punycode (no wildcard, no IPv6
        address). ``https`` only, except ``http`` for ``localhost`` and ``127.0.0.1``. An origin
        written twice is kept once, in the order it first stands. None by default: only this site.

    Raises
    ------
    ValidationError
        When an origin is not of that form or is ``http`` of a host which is not the machine itself.
    """

    origins: Annotated[Sequence[str], Verifier(verified_origins("media source"))] = ()
