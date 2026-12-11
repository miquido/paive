"""What the modules of the application share and which names no handler: the leaf of the imports."""

import wave
from io import BytesIO
from os import environ

from paive import static_version

# A fixed asset, served by `static_route` and linked with a version so it is cached for good.
FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    '<rect width="16" height="16" rx="3" fill="#2264d7"/>'
    '<path d="M4 8.5l3 3 5-6" fill="none" stroke="#fff" stroke-width="2"/></svg>'
)
FAVICON_PATH = f"favicon.svg?v={static_version(FAVICON)}"  # below the base, like a static file

# The origin the showcase saves files from besides its own site, as `DownloadSources` lists it: the
# same server under another name (`localhost` where the pages are at `127.0.0.1`), which stands for
# a file server of its own. `make examples` serves on port 8000; the browser tests set the variable
# for the port they use.
FILES_ORIGIN = environ.get("SHOWCASE_FILES_ORIGIN", "http://localhost:8000")

# A tiny sound for the lab to play, built once: a tenth of a second of a 440 Hz square wave, 8-bit
# mono at 8 kHz. Served by `lab.chime` at `CHIME_PATH`.
CHIME_PATH = "lab/chime.wav"
_RATE = 8000
_HALF_PERIOD = _RATE // 880


def _chime() -> bytes:
    sound = BytesIO()
    with wave.open(sound, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(1)
        writer.setframerate(_RATE)
        writer.writeframes(bytes(160 if i // _HALF_PERIOD % 2 else 96 for i in range(_RATE // 10)))

    return sound.getvalue()


CHIME = _chime()
