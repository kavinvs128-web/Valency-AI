FROM python:3.11-slim

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY content ./content
# The lesson search index is built on your computer (python -m app.ingest) and committed as data/index.json.
# Render's free embedding quota is too small to build it during deploy. Rebuild and commit it when lessons change.
COPY data/index.json ./data/index.json
RUN useradd --create-home valency && chown -R valency data
USER valency

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')"
# One worker on purpose: the usage limits and the answer cache live in the process (see app/guard.py).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
