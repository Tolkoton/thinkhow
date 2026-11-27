"""The app of the live deep-research check (task 314, slice deep-research-agent): local storage and local
mode's fixed person, but the real model (Gemini on Vertex `eu` with search) and the real Gemini Deep Research
agent (the key from THINKHOW_GEMINI_API_KEY).

Run by `scripts/live_deep_research.py` as `uvicorn --factory scripts.live_deep_app:build` with
THINKHOW_LOCAL=true and THINKHOW_LOCAL_DIR set. Not for deployment: the fixed person makes everyone one
person.
The product's own `make_researcher` keeps its order (local → the double); here it is given a copy of the
settings with `local=False`, as the model is.
"""

import functools
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fastapi import FastAPI  # noqa: E402

from thinkhow import knowledge  # noqa: E402
from thinkhow.facilitation import deep, respond  # noqa: E402
from thinkhow.platform.config import load_settings  # noqa: E402
from thinkhow.platform.identity import make_identity  # noqa: E402
from thinkhow.platform.llm import make_llm  # noqa: E402
from thinkhow.platform.research import make_researcher  # noqa: E402
from thinkhow.platform.speech import make_speech  # noqa: E402
from thinkhow.platform.storage import make_storage  # noqa: E402
from thinkhow.platform.tts import make_tts  # noqa: E402
from thinkhow.web.server import Deps, create_app  # noqa: E402


def build() -> FastAPI:
    """Flow: settings (local) → a copy with `local=False` → storage, Knowledge → the real model and agent →
    facilitate and collect with that agent → the app."""
    settings = load_settings(os.environ)
    real = settings.model_copy(update={"local": False})
    storage = make_storage(settings)
    knowledge.seed(storage, ROOT / "cards")
    current = knowledge.current(storage)
    llm = make_llm(real, lambda *_: "", search=True)
    researcher = make_researcher(real)
    if researcher is None:
        raise SystemExit("set THINKHOW_GEMINI_API_KEY: the live check runs the real agent")
    facilitate = functools.partial(respond, knowledge=current, llm=llm, researcher=researcher)
    return create_app(
        Deps(
            storage,
            make_identity(settings),
            settings,
            facilitate,
            lambda: datetime.now(UTC),
            make_speech(real),
            make_tts(real),
            current.cards,
            collect=functools.partial(deep.collect, researcher),
        )
    )
