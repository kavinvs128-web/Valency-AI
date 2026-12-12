# Valency AI

Chemistry AI for the Valency website, kept as its own project.

## Run (PowerShell, in this folder)

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python -m uvicorn app.main:app --reload

API docs: http://localhost:8000/docs

## Choosing a model
Copy `.env.example` to `.env` and set `LLM_PROVIDER` to `fake`, `ollama` or `gemini`.
Only `app/llm/` knows which model is used.

## Layout
- `content/lessons/` lessons the AI studies (generated, do not edit)
- `content/notes/` hand-checked notes added to the top of a lesson
- `tools/extract_lessons.js` rebuilds lessons from the website: `node tools/extract_lessons.js`
- `app/` API and model providers
- `evals/golden.jsonl` 180 questions with expected answers and the lesson sentence each comes from
- `evals/safety.jsonl` 64 attacks and misuse cases
- `tests/`

## Search (Phase 1)
Build the index first, and again whenever lessons change:

    .venv\Scripts\python -m app.ingest

`/ask` searches all lessons; `lesson_id` is optional and limits the search to one.
The index is `data/index.json`. Check search accuracy with `python -m evals.retrieval`.
`python -m evals.run --search` runs the questions without naming a lesson.

## Tutor chat (Phase 2)
Start the server and open http://localhost:8000. `POST /chat` takes `message`, `history` and an optional `lesson_id`.
The server stores no conversations; the page sends recent history each time.
Test conversations: `python -m evals.chat_run`.

## Chemistry tools (Phase 3)
Molar mass, mole conversions, equation balancing, oxidation numbers, element lookup and empirical or
molecular formulas are done by code in `app/tools/`. In the chat the model only chooses the tool.
Check them end to end with `python -m evals.tools_run`.

## Research mode (Phase 4)
`POST /research`, or the "Research mode" box on the chat page, answers from PubChem and Wikipedia with links.
Only a search term or compound name is sent to them. Replies are cached for a week in `data/research/`.
Wikipedia needs `WIKIPEDIA_CONTACT` in `.env` (an email or web address, sent only to Wikipedia), as its
robot policy asks. Without it, only PubChem is used. Try `python -m evals.research_run`.

## Website connection (Phase 5)
Lesson pages on the website have an "Ask AI" button. The browser talks only to the website's backend
(`POST /api/ai/chat`), which checks the student's sign-in, limits how often they can ask, and then calls this
service. Run this service on port 8000 alongside the website.
Before putting it on a server, set `AI_SERVICE_KEY` in `.env` (and `VALENCY_AI_KEY` in the website's
backend) to the same long random string; the built-in chat page then stops working, by design.

## Practice quizzes
`POST /quiz` (`lesson_id`, optional `count` 3-10 and `avoid`) writes multiple-choice questions from one lesson.
Code drops malformed, repeated or self-answering questions, a second model call answers each one blind and
disputed ones are dropped, and the options are shuffled. This lowers mistakes but cannot rule them out.
The website shows a "Practice quiz" panel and saves results to the Reaction Log.
Make one quiz per lesson for review with `python -m evals.quiz_run`.

## Personalisation
`POST /quiz` also takes `missed`: up to 8 questions the student last got wrong (with their correct answers).
The lesson sections about them are put first, and the model is asked for at least half the questions to test
the same ideas from a new angle, never the same question. This service stores nothing about students: the
website's backend reads the student's own saved attempts and sends only the missed question text.
The website shows a summary ("Practice quiz" panel) and a "Practise my weak spots" button.

## Quality and safety (Phase 6)
`app/safety.py` runs in plain code, whatever the model decides: requests to make explosives, drugs, poisons or
weapons get a fixed refusal and messages about self-harm get a caring reply, and in both cases the model is never
called. A reply that repeats our hidden instructions is replaced. Lesson and web text are always sent to the model
as data. A test checks that every golden answer really appears in its lesson.

    .venv\Scripts\python -m evals.grade_run      ask all golden questions, grade with a second model call (~40 min)
    .venv\Scripts\python -m evals.safety_run     run every attack in evals/safety.jsonl (add --offline for no model)

Read the failures in the reports (`evals/report-*.md`): the grader is a model too and can be wrong.
Limits: the harmful-request check is a keyword list, so a rare phrasing can slip past it (the model's own
rules are the second line), and it may also refuse a harmless question such as "how do poisons work?".

## Running it for many students (Phase 7)
Every model call goes through `app/guard.py`: a limit on calls per minute and per day for all students together,
one retry on a second model, and counters. Over the limit (or when Gemini reports its own quota is used up) the
service answers HTTP 503 `{"detail": {"code": "busy"}}` with `Retry-After`, and the website shows "very busy, try
again in a minute". The first question of a chat (no earlier messages) is cached for a day (`app/cache.py`), so
repeated lesson questions cost nothing. `GET /metrics` (with the service key) shows calls, errors, busy refusals,
fallbacks and cache hits; logs never contain student questions. Settings are in `.env.example`.
`DEPLOY.md` is the checklist for going online: paid Gemini key and budget alert, service key, limits, Docker.
Run one worker: limits and cache are per process. The Dockerfile has not been built on this computer (no Docker).

## Using Groq for the answers
Set `LLM_PROVIDER=groq`, `GROQ_API_KEY`, and optionally `GROQ_MODEL` / `GROQ_FALLBACK_MODEL` (see `.env.example`).
Groq has no embedding models, so lesson search still uses Gemini and needs `GEMINI_API_KEY`. The free Groq plan
allows about 8,000 tokens a minute per model, only one or two chats a minute for all students together.
Student questions are sent to Groq: check its data terms before launch.

## Status
Phase 7 code is done. Before launch: put the Gemini key on a paid tier, follow `DEPLOY.md`, and run
`evals.grade_run` and `evals.safety_run` on it (the Phase 6 quality numbers are still to be measured).
Without `AI_SERVICE_KEY` anyone who can reach this service can use it, so do not expose it publicly.
It has no rate limit of its own; the website's backend does that.

## Score the model
    .venv\Scripts\python -m evals.run --limit 2
    .venv\Scripts\python -m evals.run
Writes `evals/report-<provider>.md` for you to review.
