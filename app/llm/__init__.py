"""The only place that knows which model is used. The rest of the app calls get_llm() and get_embedder()."""
from app.config import setting
from app.llm.embeddings import FakeEmbedder, GeminiEmbedder
from app.llm.providers import FakeLLM, GeminiLLM, LLMError, OllamaLLM

__all__ = ["get_llm", "get_embedder", "LLMError"]


def _gemini_key() -> str:
    key = setting("GEMINI_API_KEY")
    if not key:
        raise LLMError("Set GEMINI_API_KEY in .env")
    return key


def _model(name: str, gemini_model: str = ""):
    if name == "fake":
        return FakeLLM()
    if name == "ollama":
        model = setting("OLLAMA_MODEL")
        if not model:
            raise LLMError("Set OLLAMA_MODEL in .env")
        return OllamaLLM(setting("OLLAMA_URL", "http://localhost:11434"), model)
    if name == "gemini":
        return GeminiLLM(_gemini_key(), gemini_model or setting("GEMINI_MODEL", "gemini-3.1-flash-lite"))
    raise LLMError(f"Unknown LLM_PROVIDER: {name}")


def get_llm():
    """The chosen model, wrapped so that calls are limited, counted, and retried once on a second model."""
    from app.guard import GuardedLLM  # imported here because app.guard imports app.llm.providers

    name = setting("LLM_PROVIDER", "fake")
    main = _model(name)
    spare = setting("GEMINI_FALLBACK_MODEL")
    fallback = _model("gemini", spare) if name == "gemini" and spare and spare != setting("GEMINI_MODEL") else None
    return GuardedLLM(main, fallback)


def get_embedder():
    """Search embeddings. Defaults to the same provider as the answers."""
    from app.guard import GuardedEmbedder

    name = setting("EMBED_PROVIDER", setting("LLM_PROVIDER", "fake"))
    if name == "fake":
        return GuardedEmbedder(FakeEmbedder())
    if name == "gemini":
        return GuardedEmbedder(GeminiEmbedder(_gemini_key(), setting("GEMINI_EMBED_MODEL", "gemini-embedding-001")))
    raise LLMError(f"No embeddings for provider: {name}. Set EMBED_PROVIDER to gemini or fake.")
