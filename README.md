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
- `evals/golden.jsonl` 61 questions with expected answers, reviewed by hand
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

## Status
Phase 5 is complete: website chat, practice quizzes and weak-spot practice. Next: Phase 6 (quality and safety).
Without `AI_SERVICE_KEY` anyone who can reach this service can use it, so do not expose it publicly.
It has no rate limit of its own; the website's backend does that.

## Score the model
    .venv\Scripts\python -m evals.run --limit 2
    .venv\Scripts\python -m evals.run
Writes `evals/report-<provider>.md` for you to review.
