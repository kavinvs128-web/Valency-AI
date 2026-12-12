import pytest

from app.llm import LLMError, get_embedder, get_llm, providers

SCHEMA = {"type": "OBJECT", "properties": {"type": {"type": "STRING"},
          "used": {"type": "ARRAY", "items": {"type": "INTEGER"}}}, "required": ["used"]}


@pytest.fixture
def groq(monkeypatch):
    for name, value in {"LLM_PROVIDER": "groq", "GROQ_API_KEY": "k", "GROQ_MODEL": "openai/gpt-oss-120b",
                        "GROQ_FALLBACK_MODEL": "openai/gpt-oss-20b", "GEMINI_API_KEY": "g"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("EMBED_PROVIDER", raising=False)


def replies(monkeypatch, outcome):
    sent = []

    def post(url, payload, headers=None):
        sent.append((url, payload, headers))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(providers, "_post", post)
    return sent


def test_sends_json_mode_schema_and_key(groq, monkeypatch):
    sent = replies(monkeypatch, {"choices": [{"message": {"content": '{"used": []}'}}]})
    assert get_llm().generate("Be helpful.", "hi", schema=SCHEMA) == '{"used": []}'
    url, payload, headers = sent[0]
    assert url.startswith("https://api.groq.com/")
    assert headers == {"Authorization": "Bearer k"}
    assert payload["response_format"] == {"type": "json_object"}
    system = payload["messages"][0]["content"]
    assert '"type": "object"' in system and '"type": "integer"' in system and "OBJECT" not in system


def test_plain_text_request_has_no_json_mode(groq, monkeypatch):
    sent = replies(monkeypatch, {"choices": [{"message": {"content": "hello"}}]})
    assert get_llm().generate("s", "u") == "hello"
    assert "response_format" not in sent[0][1]


def test_search_stays_on_gemini_and_has_a_groq_fallback(groq):
    assert get_embedder().name.startswith("gemini:")
    assert get_llm().fallback.model == "openai/gpt-oss-20b"


def test_too_large_for_the_minute_reads_as_busy_and_tries_the_fallback(groq, monkeypatch):
    sent = replies(monkeypatch, LLMError("Model request failed: HTTP 413", 413))
    with pytest.raises(LLMError) as error:
        get_llm().generate("s", "u")
    assert error.value.status == 429
    assert [payload["model"] for _, payload, _ in sent] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_empty_reply_is_an_error(groq, monkeypatch):
    replies(monkeypatch, {"choices": [{"message": {"content": ""}}]})
    with pytest.raises(LLMError):
        get_llm().generate("s", "u")


def test_missing_key_is_reported(groq, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    with pytest.raises(LLMError, match="GROQ_API_KEY"):
        get_llm()


def test_invalid_json_reply_is_tried_once_more(groq, monkeypatch):
    sent = replies(monkeypatch, LLMError("Model request failed: HTTP 400", 400))
    with pytest.raises(LLMError):
        get_llm().generate("s", "u", schema=SCHEMA)
    assert len(sent) == 2


def test_refusal_in_plain_words_is_passed_on(groq, monkeypatch):
    detail = {"code": "json_validate_failed", "failed_generation": "I cannot comply with that."}
    replies(monkeypatch, LLMError("Model request failed: HTTP 400", 400, detail))
    assert get_llm().generate("s", "u", schema=SCHEMA) == "I cannot comply with that."
