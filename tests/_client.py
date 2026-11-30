from pathlib import Path

# the modules of the client script, bundled by make assets into paive.min.js
CLIENT = Path(__file__).parent.parent / "client"


def client_source() -> str:
    """The text of every module of the client script, in the order of their file names."""
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(CLIENT.glob("*.js")))
