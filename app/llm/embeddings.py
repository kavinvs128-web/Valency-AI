"""Turn text into vectors, so that text with similar meaning ends up close together."""
import hashlib
import re
import time

from app.llm.providers import LLMError, _post

BATCH = 50


class FakeEmbedder:
    """Word-overlap vectors. Only good enough to run the app and tests offline."""

    name = "fake"

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * 256
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                vector[hashlib.md5(word.encode()).digest()[0]] += 1.0
            vectors.append(vector)
        return vectors


class GeminiEmbedder:
    def __init__(self, key: str, model: str):
        self.key, self.model = key, model
        self.name = f"gemini:{model}"

    def _send(self, requests: list[dict], waits: tuple[int, ...]) -> dict:
        """Indexing waits out the per-minute limit; a student's question fails fast."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents"
        for wait in (*waits, None):
            try:
                return _post(url, {"requests": requests}, {"x-goog-api-key": self.key})
            except LLMError as error:
                if wait is None or error.status != 429:
                    raise
                print(f"Rate limit reached, waiting {wait} seconds...", flush=True)
                time.sleep(wait)

    def embed(self, texts: list[str], query: bool = False) -> list[list[float]]:
        task ="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"
        vectors = []
        for start in range(0, len(texts), BATCH):
            requests = [
                {"model": f"models/{self.model}", "content": {"parts": [{"text": text}]}, "taskType": task}
                for text in texts[start:start + BATCH]
            ]
            data = self._send(requests, waits=() if query else (65, 65))
            try:
                vectors += [item["values"] for item in data["embeddings"]]
            except (KeyError, TypeError) as error:
                raise LLMError("Unexpected embedding reply from Gemini") from error
        if len(vectors) != len(texts):
            raise LLMError("Gemini returned the wrong number of embeddings")
        return vectors
