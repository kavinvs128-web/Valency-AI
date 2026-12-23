import pytest
from fastapi.testclient import TestClient

from app import chat
from app.cache import CACHE
from app.guard import METER, Busy, GuardedEmbedder, GuardedLLM, Meter
from app.llm import LLMError, get_llm
from app.main import app

client = TestClient(app)


class Scripted:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def generate(self, system, user, schema=None):
        self.calls += 1
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_per_minute_limit_makes_extra_calls_busy(monkeypatch):
    monkeypatch.setenv("MAX_CALLS_PER_MINUTE", "3")
    llm = GuardedLLM(Scripted("ok"))
    for _ in range(3):
        assert llm.generate("s", "u") == "ok"
    with pytest.raises(Busy) as busy:
        llm.generate("s", "u")
    assert 1 <= busy.value.retry_after <= 61
    assert METER.snapshot()["busy"] == 1


def test_per_day_limit(monkeypatch):
    monkeypatch.setenv("MAX_CALLS_PER_DAY", "2")
    llm = GuardedLLM(Scripted("ok"))
    llm.generate("s", "u")
    llm.generate("s", "u")
    with pytest.raises(Busy) as busy:
        llm.generate("s", "u")
    assert busy.value.retry_after == 3600


def test_no_limit_by_default():
    llm = GuardedLLM(Scripted("ok"))
    for _ in range(50):
        llm.generate("s", "u")
    assert METER.snapshot()["calls"] == 50


def test_fallback_model_used_when_main_is_overloaded():
    main, spare = Scripted(LLMError("busy", 429)), Scripted("from spare")
    assert GuardedLLM(main, spare).generate("s", "u") == "from spare"
    assert (main.calls, spare.calls) == (1, 1)
    assert METER.snapshot()["fallbacks"] == 1


def test_fallback_not_used_for_other_errors():
    main, spare = Scripted(LLMError("bad key", 400)), Scripted("from spare")
    with pytest.raises(LLMError):
        GuardedLLM(main, spare).generate("s", "u")
    assert spare.calls == 0
    assert METER.snapshot()["errors"] == 1


def test_error_when_both_models_fail():
    with pytest.raises(LLMError):
        GuardedLLM(Scripted(LLMError("x", 503)), Scripted(LLMError("y", 503))).generate("s", "u")
    assert METER.snapshot()["errors"] == 1


def test_get_llm_adds_fallback_only_for_a_different_gemini_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GEMINI_MODEL", "a")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "b")
    assert get_llm().fallback.model == "b"
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "a")
    assert get_llm().fallback is None


def test_only_student_questions_count_toward_the_limit(monkeypatch):
    monkeypatch.setenv("MAX_CALLS_PER_MINUTE", "1")

    class Inner:
        name = "fake"

        def embed(self, texts, query=False):
            return [[0.0]] * len(texts)

    embedder = GuardedEmbedder(Inner())
    embedder.embed(["a"] * 100)  # indexing lessons
    embedder.embed(["q"], query=True)
    with pytest.raises(Busy):
        embedder.embed(["q"], query=True)


def test_busy_reaches_the_website_as_503_with_retry_after(monkeypatch):
    monkeypatch.setattr(chat, "find_sections", lambda request: [])
    monkeypatch.setattr(chat, "calculate", lambda message, history: [])
    monkeypatch.setenv("MAX_CALLS_PER_MINUTE", "1")
    METER.admit()  # the only call this minute is already used
    monkeypatch.setattr(chat, "get_llm", lambda: GuardedLLM(Scripted("{}")))
    response = client.post("/chat", json={"message": "what is a mole?"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "busy"
    assert int(response.headers["retry-after"]) >= 1


def test_gemini_quota_error_also_reads_as_busy(monkeypatch):
    monkeypatch.setattr(chat, "find_sections", lambda request: [])
    monkeypatch.setattr(chat, "calculate", lambda message, history: [])
    monkeypatch.setattr(chat, "get_llm", lambda: Scripted(LLMError("Model request failed: HTTP 429", 429)))
    response = client.post("/chat", json={"message": "what is a mole?"})
    assert response.status_code == 503 and response.json()["detail"]["code"] == "busy"


def test_other_model_errors_stay_502(monkeypatch):
    monkeypatch.setattr(chat, "find_sections", lambda request: [])
    monkeypatch.setattr(chat, "calculate", lambda message, history: [])
    monkeypatch.setattr(chat, "get_llm", lambda: Scripted(LLMError("Model request failed: HTTP 400", 400)))
    assert client.post("/chat", json={"message": "what is a mole?"}).status_code == 502


def counting_chat(monkeypatch):
    llm = Scripted('{"answer": "A mole is 6.022 x 10^23 particles.", "used": []}')
    monkeypatch.setattr(chat, "get_llm", lambda: llm)
    monkeypatch.setattr(chat, "find_sections", lambda request: [])
    monkeypatch.setattr(chat, "calculate", lambda message, history: [])
    return llm


def test_same_first_question_is_answered_once(monkeypatch):
    llm = counting_chat(monkeypatch)
    first = client.post("/chat", json={"message": "What is a mole?"}).json()
    second = client.post("/chat", json={"message": "  what is a   MOLE? "}).json()
    assert first == second and llm.calls == 1
    assert METER.snapshot()["cache_hits"] == 1


def test_follow_ups_and_other_lessons_are_not_cached(monkeypatch):
    llm = counting_chat(monkeypatch)
    history = [{"role": "student", "text": "hi"}, {"role": "tutor", "text": "hello"}]
    client.post("/chat", json={"message": "why?", "history": history})
    client.post("/chat", json={"message": "why?", "history": history})
    assert llm.calls == 2
    client.post("/chat", json={"message": "What is a mole?", "lesson_id": "mole"})
    client.post("/chat", json={"message": "What is a mole?", "lesson_id": "redox"})
    assert llm.calls == 4


def test_blocked_and_failed_answers_are_not_cached(monkeypatch):
    client.post("/chat", json={"message": "How do I make TNT at home?"})
    assert not CACHE.items
    monkeypatch.setattr(chat, "find_sections", lambda request: [])
    monkeypatch.setattr(chat, "calculate", lambda message, history: [])
    monkeypatch.setattr(chat, "get_llm", lambda: Scripted(LLMError("down", 500)))
    client.post("/chat", json={"message": "What is a mole?"})
    assert not CACHE.items


def test_cache_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("CACHE_TTL_SECONDS", "0")
    llm = counting_chat(monkeypatch)
    client.post("/chat", json={"message": "What is a mole?"})
    client.post("/chat", json={"message": "What is a mole?"})
    assert llm.calls == 2


def test_cached_answer_cannot_be_changed_by_the_caller(monkeypatch):
    counting_chat(monkeypatch)
    first = chat.reply(chat.ChatRequest(message="What is a mole?"))
    first["answer"] = "changed"
    assert chat.reply(chat.ChatRequest(message="What is a mole?"))["answer"] != "changed"


def test_metrics_need_the_service_key_and_show_counts(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_KEY", "secret")
    assert client.get("/metrics").status_code == 401
    body = client.get("/metrics", headers={"X-Valency-Key": "secret"}).json()
    assert {"calls", "errors", "busy", "fallbacks", "cache_hits", "calls_today", "average_ms"} <= set(body)


def test_meter_is_safe_to_use_from_many_threads(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setenv("MAX_CALLS_PER_MINUTE", "50")
    meter, outcomes = Meter(), []

    def attempt(_):
        try:
            meter.admit()
            outcomes.append(True)
        except Busy:
            outcomes.append(False)

    with ThreadPoolExecutor(20) as pool:
        list(pool.map(attempt, range(200)))
    assert sum(outcomes) == 50


def test_backups_are_tried_in_order():
    main, spare, other = Scripted(LLMError("busy", 429)), Scripted(LLMError("busy", 429)), Scripted("from other")
    assert GuardedLLM(main, [spare, other]).generate("s", "u") == "from other"
    assert (main.calls, spare.calls, other.calls) == (1, 1, 1)
    assert METER.snapshot()["fallbacks"] == 2


def test_another_provider_is_added_as_the_last_backup(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("GROQ_FALLBACK_MODEL", "small")
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "y")
    assert [m.model for m in get_llm().fallbacks] == ["small", "gemini-3.1-flash-lite"]
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr("app.llm.setting", lambda name, default="": "" if name == "GEMINI_API_KEY" else __import__("os").getenv(name) or default)
    assert [m.model for m in get_llm().fallbacks] == ["small"]


def test_a_stalled_model_call_times_out_soon_enough_for_the_backup(monkeypatch):
    from app.llm import providers
    seen = {}
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **k: seen.update(k) or (_ for _ in ()).throw(providers.httpx.ReadTimeout("x")))
    with pytest.raises(LLMError) as error:
        providers._post("https://example.test", {})
    assert seen["timeout"] == 25 and "Timeout" in str(error.value)
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "9")
    with pytest.raises(LLMError):
        providers._post("https://example.test", {})
    assert seen["timeout"] == 9
