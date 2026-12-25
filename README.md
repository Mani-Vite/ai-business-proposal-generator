# AI Business Proposal Generator

Create a five-section business proposal from a brief, edit it in the browser, and export it as Word or PDF. FastAPI serves the API and the two frontend pages from one local server.

## 1. Install backend dependencies

Use Python 3.11 or later. From the repository root, run the following commands in macOS or Linux.

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## 2. Start FastAPI

Run one of the following commands from `backend/` with the virtual environment active. SQLAlchemy creates missing SQLite tables automatically in `backend/data/proposals.sqlite3`. Existing drafts, chat history, and named versions use the same file.

### Live Gemini mode

If you already have a `backend/.env` file, keep it. For a first-time setup, run `cp .env.example .env` from `backend/`. Open the file and set `GEMINI_API_KEY` to your key. Set `GEMINI_MODEL` to the model you want to use, or leave the example default. Live mode sends proposal requests and relevant draft content to Gemini.

```sh
AI_MODE=live python -m uvicorn app.main:app --reload
```

### Sample mode

Use sample mode to try the workflow with built-in sample responses. It requires no API key.

```sh
AI_MODE=sample python -m uvicorn app.main:app --reload
```

## 3. Open and use the frontend

Keep FastAPI running and open [ProposalAI](http://127.0.0.1:8000). The frontend is served by FastAPI, so the browser is the only additional step.

1. Enter a project brief or select an example, then click **Generate proposal**.
2. On desktop, drag either divider to resize the workspace panes. Use **Reset View** to restore the defaults. On mobile, switch between **Assistant**, **Document**, and **Pages**. Use **Grid** to see the document pages together, then select a page to open it in **Single** view.
3. Click any paragraph, heading, or table cell in the document and type directly. Edits are saved automatically. If the same part of the draft changed elsewhere, use **Review changes** to choose which version to keep. Tap a phase in the implementation timeline to change its name or weeks. Use **Add phase** to extend the schedule. Leave the end week blank for a one-week phase.
4. Ask the AI to refine a section or choose a suggested follow-up. Highlight text, headings, or bullet items within one section and choose **Refine with AI** to revise only that passage. The excerpt appears above the chat input and stays in the conversation after sending. For table edits, ask the Assistant to revise the section. Use **Preview in document** to see highlights in the center pane. Choose **Apply** or **Discard**. Use **Undo** and **Redo** beside the document view switch for edits made in the current session, including applied suggestions.
5. Once the toolbar shows **Auto-saved**, use **Download & Export** (**Export** on mobile) and confirm the proposal details before downloading Word or PDF. Both formats include a cover page. PDF export is designed for English and identifies the field or section if it encounters unsupported characters.
6. Open **Versions** in the document controls to name a snapshot or preview and restore one. Restoring a different version also saves the current draft as a backup.
7. Return to Home and open the draft from **Recent drafts** to review saved edits and conversation history.

To check the guardrail, ask the workspace chat “What is the tallest mountain in the world?” The assistant should introduce itself as the Business Proposal Generator AI and suggest proposal-related requests. The draft and saved history should stay the same.

Use the [interactive API documentation](http://127.0.0.1:8000/docs) to call the backend directly.

## Run tests

From the repository root, use the backend virtual environment and Node.js.

```sh
(cd backend && .venv/bin/python -m unittest discover -s tests -v)
node --test frontend/tests/*.test.mjs
```

The Python suite uses `unittest` and FastAPI TestClient. Install Poppler if you want to run the PDF text and pagination checks that use `pdftotext`. Browser workflows have been verified separately in Chromium.

## Code quality

With Black, isort, and Ruff installed, run the following from the repository root.

```sh
black --check backend/app backend/tests
isort --check-only --profile black backend/app backend/tests
ruff check backend/app backend/tests
git ls-files -z -- 'frontend/**/*.js' 'frontend/**/*.mjs' | xargs -0 -n 1 node --check
```

See the [build plan](BUILD_PLAN.md) for the architecture, API and completion status.

## Rebuild frontend styles after editing

The compiled stylesheet is included. If you change the Tailwind source or add utility classes to the templates, run the following from the repository root with Node.js and npm installed. Then refresh the browser.

```sh
npx --yes tailwindcss@3.4.17 -i frontend/static/css/tailwind.css -o frontend/static/css/app.css --content 'frontend/templates/*.html'
```
