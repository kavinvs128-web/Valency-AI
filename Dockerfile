FROM python:3.11-slim

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY content ./content
RUN useradd --create-home valency && mkdir -p data && chown -R valency data
USER valency

# Build the lesson search index into the image, so it matches the lessons and survives redeploys on hosts
# with no persistent disk (Render). The key is only needed while building; it is not kept as a runtime variable.
# Local build:  docker build --build-arg GEMINI_API_KEY=... -t valency-ai .   (Render passes its env vars itself)
ARG GEMINI_API_KEY
RUN EMBED_PROVIDER=gemini python -m app.ingest

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')"
# One worker on purpose: the usage limits and the answer cache live in the process (see app/guard.py).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
