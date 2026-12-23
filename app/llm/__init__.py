"""The only place that knows which model is used. The rest of the app calls get_llm() and get_embedder()."""
from app.config import setting
from app.llm.embeddings import FakeEmbedder, GeminiEmbedder
from app.llm.providers import FakeLLM, GeminiLLM, GroqLLM, LLMError, OllamaLLM

__all__ = ["get_llm", "get_embedder", "LLMError"]


def _gemini_key() -> str:
    key = setting("GEMINI_API_KEY")
    if not key:
        raise LLMError("Set GEMINI_API_KEY in .env")
    return key


def _groq_key() -> str:
    key = setting("GROQ_API_KEY")
    if not key:
        raise LLMError("Set GROQ_API_KEY in .env")
    return key


def _model(name: str, model_name: str = ""):
    if name == "fake":
        return FakeLLM()
    if name == "ollama":
        model = setting("OLLAMA_MODEL")
        if not model:
            raise LLMError("Set OLLAMA_MODEL in .env")
        return OllamaLLM(setting("OLLAMA_URL", "http://localhost:11434"), model)
    if name == "gemini":
        return GeminiLLM(_gemini_key(), model_name or setting("GEMINI_MODEL", "gemini-3.1-flash-lite"))
    if name == "groq":
        return GroqLLM(_groq_key(), model_name or setting("GROQ_MODEL", "openai/gpt-oss-120b"))
    raise LLMError(f"Unknown LLM_PROVIDER: {name}")


def get_llm():
    """The chosen model, wrapped so that calls are limited, counted, and retried once on a second model."""
    from app.guard import GuardedLLM  # imported here because app.guard imports app.llm.providers

    name = setting("LLM_PROVIDER", "fake")
    main = _model(name)
    spare = setting(f"{name.upper()}_FALLBACK_MODEL") if name in ("gemini", "groq") else ""
    backups = [_model(name, spare)] if spare and spare != main.model else []
    # Another provider as the last resort, such as Gemini when Groq is over its limit.
    other = setting("LLM_FALLBACK_PROVIDER")
    if other and other != name:
        try:
            backups.append(_model(other))
        except LLMError:
            pass  # no key for the backup provider: run without it
    return GuardedLLM(main, backups)


def get_embedder():
    """Search embeddings. Defaults to the same provider as the answers."""
    from app.guard import GuardedEmbedder

    # Groq has no embedding models, so search stays on Gemini when Groq writes the answers.
    answers = setting("LLM_PROVIDER", "fake")
    name = setting("EMBED_PROVIDER", "gemini" if answers == "groq" else answers)
    if name == "fake":
        return GuardedEmbedder(FakeEmbedder())
    if name == "gemini":
        return GuardedEmbedder(GeminiEmbedder(_gemini_key(), setting("GEMINI_EMBED_MODEL", "gemini-embedding-001")))
    raise LLMError(f"No embeddings for provider: {name}. Set EMBED_PROVIDER to gemini or fake.")
