FROM python:3.11-slim

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY content ./content
# data/ (the search index and cached research) is not copied: build it with `python -m app.ingest`
# or mount a volume at /srv/data. See DEPLOY.md.
RUN useradd --create-home valency && mkdir -p data && chown -R valency data
USER valency

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')"
# One worker on purpose: the usage limits and the answer cache live in the process (see app/guard.py).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
