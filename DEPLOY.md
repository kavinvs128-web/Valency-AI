# Putting Valency AI online (Phase 7)

## 1. Before anything else
- **Paid Gemini key.** In Google AI Studio, enable billing for the project of your key. The free tier runs out
  after a few dozen questions and answers students with errors. Then, in Google Cloud Billing, set a **budget
  alert** (and a cap if you want a hard stop). Check the current price on Google's Gemini pricing page.
- Never put the key in the website, in git or in a screenshot. It lives only in this service's environment.

## 2. Settings for the AI service (environment variables or `.env`)
| Setting | Use |
|---|---|
| `LLM_PROVIDER=gemini`, `GEMINI_API_KEY` | the model |
| `GEMINI_MODEL` | main model, default `gemini-3.1-flash-lite` |
| `GEMINI_FALLBACK_MODEL` | tried once when the main model is overloaded (leave empty for none) |
| `AI_SERVICE_KEY` | long random string; the website backend sends it as `VALENCY_AI_KEY`. **Required online.** |
| `LLM_FALLBACK_PROVIDER` | last-resort provider when the main one is over its limit, such as `gemini` when `LLM_PROVIDER=groq` |
| `MAX_SECTIONS` | lesson sections sent with each question (default 8). Fewer means fewer tokens, so more questions fit in a minute; 6 still finds the right text for 98% of the test questions |
| `MAX_CALLS_PER_MINUTE` | all students together; extra calls get "busy" instead of Gemini errors. 0 = no limit |
| `MAX_CALLS_PER_DAY` | daily ceiling on model calls, so a spike cannot run up the bill. 0 = no limit |
| `CACHE_TTL_SECONDS` | how long a repeated first question is remembered, default 86400, 0 = off |
| `WIKIPEDIA_CONTACT` | email or website, needed by research mode |

How to pick the limits: one chat message costs 1 to 3 model calls. Take your paid tier's requests-per-minute
from Google AI Studio, leave some room, and set `MAX_CALLS_PER_MINUTE` a little below it. For the daily limit,
decide the most you want to spend in a day and divide by the cost of a call.

## 3. Website backend
Set `VALENCY_AI_URL` to where this service runs and `VALENCY_AI_KEY` to the same value as `AI_SERVICE_KEY`.
The backend already limits each student (30 chats and 10 quizzes per 15 minutes). When this service is busy,
students see "The AI tutor is very busy right now. Please try again in a minute."

## 4. Run it
    docker build -t valency-ai .
    docker run -d --name valency-ai --env-file .env -p 127.0.0.1:8000:8000 -v valency-ai-data:/srv/data valency-ai
    docker exec valency-ai python -m app.ingest      # builds the search index the first time and after lesson changes

- Run **one worker**. Limits and the cache are per process.
- Do not open port 8000 to the internet. Only the website backend should reach it: same machine or private
  network, or a firewall rule. The service key is a second lock, not the first.
- Put the website behind HTTPS (your host or a reverse proxy such as Caddy or nginx does this).
- Without Docker: `pip install -r requirements.txt`, `python -m app.ingest`, `uvicorn app.main:app --host 127.0.0.1 --port 8000`.

## 5. Watch it
- `GET /health` says the service is up (use it for your host's health check).
- `GET /metrics` (send the `X-Valency-Key` header) shows model calls, errors, busy refusals, fallbacks, cache
  hits, calls today and the average time. Look at it daily at first.
  - `busy` rising: raise the limits (if your paid tier allows) or students are being turned away.
  - `errors` rising: read the logs; a 429 means Google's own quota.
  - `fallbacks` rising: the main model is struggling.
- Logs go to standard output (`docker logs valency-ai`). They contain timings and error reasons, never the
  students' questions.

## 6. Before you announce it
1. `python -m evals.grade_run` and `python -m evals.safety_run` on the paid key; read the reports.
2. Ask a few questions from a phone through the real website, and one while `MAX_CALLS_PER_MINUTE=1` to see the busy message.
3. Confirm the budget alert reaches your email.

## Free-tier setup for about 100 students

- `LLM_PROVIDER=gemini`, `LLM_FALLBACK_PROVIDER=groq`: Gemini finds the lesson text and writes the answers (about 500 a day
  free). When Gemini is overloaded or over its limit, Groq answers instead (its free tier is only about 100 a day, shared by its
  two models).
- `MAX_SECTIONS=6`, `MAX_CALLS_PER_MINUTE=12`, `MAX_CALLS_PER_DAY=1200`. Each question makes two counted calls
  (search and answer), so this is about 6 questions a minute and 600 a day for everyone together (Gemini plus Groq).
- The website limits each student to 5 questions and 2 quizzes a day (`AI_CHATS_PER_DAY`, `AI_QUIZZES_PER_DAY` in the website's
  environment). A quiz is two model calls, so 100 students using every allowance would pass the free total; typical use is lower,
  and repeated questions are answered from the cache. Watch `/metrics` (`busy`, `fallbacks`) in the first weeks.
- Check the numbers against your own Groq and Google consoles: free-tier limits change.

## Deploying on Render

1. Push this repo to GitHub. In Render choose **New > Blueprint** (it reads `render.yaml`) or **New > Web Service**, runtime **Docker**.
2. In the service's **Environment** tab fill in the values marked `sync: false`: `GEMINI_API_KEY`, `GROQ_API_KEY`, and `AI_SERVICE_KEY` (the same string as `VALENCY_AI_KEY` on the website backend).
3. The search index (`data/index.json`) is committed in the repo and copied into the image, so the build needs no Gemini calls. After you change any lesson, run `python -m app.ingest` on your computer and commit the new `data/index.json`; until you do, the service answers "search index out of date".
4. On the **website backend** service set `VALENCY_AI_URL=https://<this service>.onrender.com` and `VALENCY_AI_KEY`.
5. Use a paid instance (Starter or above). The free plan sleeps after 15 minutes idle, so the first student waits longer than the website's 60 s limit, and the usage counters in memory reset each time it sleeps or restarts.
6. Check `https://<this service>.onrender.com/health`, then ask a question from a lesson page.

