import json

import httpx

from app.config import setting


class LLMError(Exception):
    def __init__(self, message: str, status: int | None = None, detail: dict | None = None):
        super().__init__(message)
        self.status = status
        self.detail = detail or {}  # the provider's own error object; never shown to students


def _post(url: str, payload: dict, headers: dict | None = None, timeout: float | None = None) -> dict:
    # A stalled call must fail soon enough for the backup model to answer before the website gives up (60 s).
    timeout = timeout or float(setting("LLM_TIMEOUT_SECONDS", "25") or 25)
    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        try:
            detail = error.response.json()["error"]
        except (ValueError, KeyError, TypeError):
            detail = None
        raise LLMError(f"Model request failed: HTTP {status}", status, detail if isinstance(detail, dict) else None) from error
    except (httpx.HTTPError, ValueError) as error:
        raise LLMError(f"Model request failed: {type(error).__name__}") from error


class FakeLLM:
    """No model at all. Lets the app and tests run offline."""

    def generate(self, system: str, user: str, schema: dict | None = None) -> str:
        return "[fake model] No real model is configured."


class OllamaLLM:
    def __init__(self, url: str, model: str):
        self.url, self.model = url.rstrip("/"), model

    def generate(self, system: str, user: str, schema: dict | None = None) -> str:
        data = _post(f"{self.url}/api/chat", {
            **({"format": "json"} if schema else {}),
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0.3},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }, timeout=float(setting("LLM_TIMEOUT_SECONDS", "120") or 120))  # a model on your own computer can be slow
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as error:
            raise LLMError("Unexpected reply from Ollama") from error


def _json_schema(schema: dict) -> dict:
    """Our schemas are written for Gemini ("OBJECT", "STRING"); other models expect lower case."""
    return {key: value.lower() if key == "type" else
            {name: _json_schema(item) for name, item in value.items()} if key == "properties" else
            _json_schema(value) if key == "items" else value
            for key, value in schema.items()}


class GroqLLM:
    """Groq's hosted open models, through its OpenAI-style API."""

    def __init__(self, key: str, model: str):
        self.key, self.model = key, model

    def generate(self, system: str, user: str, schema: dict | None = None) -> str:
        payload = {"model": self.model, "temperature": 0.3}
        if schema:
            payload["response_format"] = {"type": "json_object"}
            system += "\n\nReply with one JSON object matching this JSON schema:\n" + json.dumps(_json_schema(schema))
        if "gpt-oss" in self.model:
            payload["reasoning_effort"] = "low"  # these models think first; low keeps replies quick and cheap
        payload["messages"] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for last_try in (False, True):
            try:
                data = _post("https://api.groq.com/openai/v1/chat/completions", payload,
                             {"Authorization": f"Bearer {self.key}"})
                break
            except LLMError as error:
                if error.status == 413:  # too many tokens for this minute on the plan: the same as "busy"
                    raise LLMError("Model request failed: HTTP 429", 429) from error
                # In JSON mode Groq answers 400 when the model's reply was not valid JSON. A second go usually is.
                if not (error.status == 400 and schema):
                    raise
                # Still not JSON: usually a refusal in plain words. Pass the words on; callers already
                # treat unreadable JSON safely (no calculator, no sources).
                if last_try:
                    text = error.detail.get("failed_generation")
                    if error.detail.get("code") == "json_validate_failed" and text:
                        return text
                    raise
        try:
            answer = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise LLMError("Unexpected reply from Groq") from error
        if not answer:
            raise LLMError("Groq returned an empty reply")
        return answer


class GeminiLLM:
    def __init__(self, key: str, model: str):
        self.key, self.model = key, model

    def generate(self, system: str, user: str, schema: dict | None = None) -> str:
        config = {"temperature": 0.3}
        if schema:
            config |= {"responseMimeType": "application/json", "responseSchema": schema}
        data = _post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": config,
            },
            {"x-goog-api-key": self.key},
        )
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as error:
            raise LLMError("Unexpected reply from Gemini") from error
