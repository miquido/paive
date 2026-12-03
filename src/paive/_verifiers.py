from haiway import Verifying

from paive.markup._urls import UrlPolicy, check_url

__all__ = ("verified_url",)


def verified_url(policy: UrlPolicy, what: str, /) -> Verifying[str | None]:
    # an address which is optional, checked by the policy for what it is used as
    def verify(value: str | None) -> str | None:
        return None if value is None else check_url(value, policy, what=what)

    return verify
