import httpx


class LLMError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _post(url: str, payload: dict, headers: dict | None = None) -> dict:
    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=120)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        raise LLMError(f"Model request failed: HTTP {status}", status) from error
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
        })
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as error:
            raise LLMError("Unexpected reply from Ollama") from error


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
