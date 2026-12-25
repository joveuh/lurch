"""What --model means to the programs that try a model on the pretend screen.

"opus", "sonnet" and "haiku" are Claude models. "omlx:<id>" and "ollama:<id>" are models on this Mac, which get
Lurch's default settings for a local model. LURCH_BENCH_URL and LURCH_BENCH_KEY give the address and the key of
their server, and tools/try_models.py sets both. Without them it is the server's usual address, with no key.
The owner's own settings are never opened here.
"""
import os

URL = os.environ.get("LURCH_BENCH_URL", "")
KEY = os.environ.get("LURCH_BENCH_KEY", "")


def is_local(model: str) -> bool:
    return model.startswith(("omlx:", "ollama:"))


def model_settings(model: str) -> dict:
    """The settings that make Lurch answer with this model. For a local one they may hold a key, so the folder they
    are written to has to be a scratch one that is deleted."""
    if not is_local(model):
        return {"source": "claude", "claude_auth": "plan", "claude_model": model}
    source, _, name = model.partition(":")
    chosen = {"source": "local", "local_runner": "loop", "local_model": {"source": source, "id": name}}
    if URL:
        chosen[f"{source}_url"] = URL
    if KEY and source == "omlx":
        chosen["omlx_key"] = KEY
    return chosen
