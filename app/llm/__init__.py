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


def get_llm():
    name = setting("LLM_PROVIDER", "fake")
    if name == "fake":
        return FakeLLM()
    if name == "ollama":
        model = setting("OLLAMA_MODEL")
        if not model:
            raise LLMError("Set OLLAMA_MODEL in .env")
        return OllamaLLM(setting("OLLAMA_URL", "http://localhost:11434"), model)
    if name == "gemini":
        return GeminiLLM(_gemini_key(), setting("GEMINI_MODEL", "gemini-3.1-flash-lite"))
    raise LLMError(f"Unknown LLM_PROVIDER: {name}")


def get_embedder():
    """Search embeddings. Defaults to the same provider as the answers."""
    name = setting("EMBED_PROVIDER", setting("LLM_PROVIDER", "fake"))
    if name == "fake":
        return FakeEmbedder()
    if name == "gemini":
        return GeminiEmbedder(_gemini_key(), setting("GEMINI_EMBED_MODEL", "gemini-embedding-001"))
    raise LLMError(f"No embeddings for provider: {name}. Set EMBED_PROVIDER to gemini or fake.")
