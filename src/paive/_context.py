from haiway import ContextMissing, State, ctx

__all__ = ("state_of",)


def state_of[Value: State](state: type[Value], /) -> Value:
    # what the context does not hold is its default, outside of a context as well
    try:
        return ctx.state(state)

    except ContextMissing:
        return state()
