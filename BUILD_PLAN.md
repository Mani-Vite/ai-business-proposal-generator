# AI Business Proposal Generator · Build plan

Build two pages for a single user running FastAPI locally. Home turns one project description into a proposal. Workspace lets the user edit, refine, save and download it without leaving the document.

**Current scope** — The local proposal workflow is implemented and verified from a live Gemini brief through Word and PDF export. The site uses navy panels, violet controls, serif document headings and white proposal pages. The [README](README.md) covers setup and quality checks.

## 1. Two-page workflow

### Page 1 · Home · `/`

- Use a navy header, centered headline and short explanation above a single rounded prompt box.
- Suggest what to include through placeholder text. “Describe the project, its goals, budget, and timeline…” Accept natural language and partial details. Never require a seven-field form.
- Place four compact example cards in a 2×2 grid above the prompt. Clicking fills and focuses the box, briefly highlights it and waits for the user to submit. The compact cards remain in two columns on phones.

| Card | Example prompt |
| --- | --- |
| Business Proposal | Draft a proposal for a SaaS startup seeking $500,000 in seed funding. Include a product roadmap and delivery risks. |
| Project Proposal | Propose a phased migration of a retailer’s on-premise systems to AWS over 12 weeks. Keep checkout available throughout. |
| Grant Proposal | Request a $50,000 grant for an after-school STEM program. Include delivery milestones and ways to measure participation. |
| Sales Proposal | Pitch a six-month SEO and content program to an online retailer aiming to grow organic revenue. |

- Show up to three recent drafts below the prompt, newest first. View all opens the complete draft list. Include the title, available budget and timeline, and last edit time. Open the saved Workspace directly. Hide the list when empty.
- **Generate proposal** or Enter submits once. Shift+Enter adds a line. Keep the prompt visible during generation. On success, open the new Workspace. On refusal, show the fixed message below the box. On failure, preserve the input and re-enable Generate proposal. Refused and failed requests create no draft.

### Page 2 · Workspace · `/workspace/{id}`

Use the full viewport. On desktop, keep the top bar above three independently scrolling columns. The editable document is the live preview. Generation, suggestions and export are states or menus within these two pages.

```text
← Home   Website Redesign Proposal             Auto-saved   Reset View   Download & Export ▾
──────────────────────────────────────────────────────────────────────────────────
 AI Assistant            │  ┌─────────────────────────────────────┐  │  Pages   5
                         │  │ Website Redesign Proposal           │  │  ┌───────┐
 Reviewing Milestones    │  │ ABC Ltd.   $25,000   8 weeks  Draft │  │  │ Scope │
                         │  │                                     │  │  └───────┘
 Suggested revision      │  │ Contents   1 · 2 · 3 · 4 · 5        │  │  Solutions
 [Apply] [Discard]       │  │                                     │  │
                         │  │ 1. Project Scope                    │  │  Plan
 [Shorten scope]         │  │ Redesign the storefront…            │  │
 [Detail the timeline]   │  │                                     │  │  Milestones
 [Add a compliance risk] │  │ 2. Proposed Solutions               │  │
 [Ask for changes…    →] │  │ …                                   │  │  Risks
```

| Region | Layout and behavior |
| --- | --- |
| Top bar | Navy header with Home, editable proposal title, save indicator, **Reset View** and **Download & Export** with **Word (.docx)** and **PDF (.pdf)**. Mirror the title on the paper. |
| Left | Navy Assistant panel. Restore the draft’s conversation on open. Show the active section and suggested changes. Pin proposal-specific follow-ups and the composer near the bottom. Suggestions use the active section and the last successful conversation turn. Each follows the same policy checks as typed chat. |
| Center · flexible | Light slate canvas (#f1f5f9), 24px padding and a centered white sheet up to 720px wide with a subtle shadow. Show five separate sheets, one per section. Put the title, client, budget, timeline, draft status and contents links on the first sheet. Allow inline edits to metadata and section bodies. Preserve line breaks and show a visible focus ring. |
| Right | Navy page rail with five numbered white miniature pages, one per section. Use short live text previews and an indigo border on the active thumbnail. Clicking or pressing Enter scrolls the center to that heading. Scrolling the document updates the selection. Thumbnails match the five editor sheets. In exports, long sections can continue onto additional printed pages. |

Desktop dividers support dragging and keyboard resizing. **Reset View** restores the default widths. On screens up to 819px wide, show one full-width panel at a time with **Assistant**, **Document**, and **Pages** controls. Document opens by default. Wide tables scroll inside the document.

### Editing and saving

1. Clicking a section selects it for chat. A named section in a quick action takes precedence. Ask for clarification if the target is ambiguous.
2. **Single** shows the editable pages in a column. **Grid** shows page previews that open the corresponding section in Single. **Undo** and **Redo** track edits in the current session and preserve the current scroll position.
3. Show the original and proposed text in chat and offer **Preview in document**. **Apply** updates the target section. For selected text, the server replaces only the verified selection ranges. **Discard** dismisses the suggestion. Draft changes invalidate stale suggestions.
4. Autosave edits after 700ms of inactivity. Serialize writes, check the expected revision, and report save status. Preserve text on failure and offer Retry or **Review changes** for conflicts.
5. **Versions** saves named snapshots for later preview and restore. Restoring different content first saves a backup of the current draft.
6. **Download & Export** reviews key metadata, schedule and payment details, flushes pending saves, and downloads the exact saved revision. Files contain the proposal without chat history or editing controls. The current cover includes a Draft status field.

## 2. Lightweight Python stack

| Layer | Choice |
| --- | --- |
| Web app | FastAPI + Uvicorn serving two Jinja2 HTML templates, static assets and JSON endpoints |
| Frontend | Tailwind CSS compiled to a local stylesheet, vanilla JavaScript modules and native browser APIs. Include compiled CSS so running the app needs only Python. |
| Data | SQLAlchemy ORM with SQLite and Pydantic validation |
| AI | Google Gen AI Python SDK behind a server-only adapter with live and sample modes |
| Exports | python-docx for editable Word documents and ReportLab Platypus for flowing PDF text, headings and page breaks |
| Tests | Python unittest with FastAPI TestClient, Node.js unit tests, and separate Playwright browser verification |

**Local startup** from the repository root

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Initialize SQLite on first launch. Default to clearly labeled sample mode with fictional data and no provider calls. Load live settings from `backend/.env` using python-dotenv. Document AI_MODE, GEMINI_MODEL and GEMINI_API_KEY in `backend/.env.example`. Ignore .env, .venv and database files in Git. Keep the server on localhost for this release. Live mode sends the prompt and relevant proposal text to the AI provider.

## 3. Proposal-only AI guardrails

Enforce the same server-side policy on Home generation, Workspace chat and quick actions, including direct API calls. Allow business proposal creation, review, clarification and editing. Include project, sales and grant proposals like the Home examples.

| User request | Expected behavior |
| --- | --- |
| “Draft a business proposal for a Python inventory app.” | Generate a proposal describing deliverables and project constraints. |
| “What’s missing from the milestones?” | Give proposal-specific feedback in chat without editing. |
| “Add a compliance risk to this proposal.” | Return a suggested change for Risks & Mitigation. |
| “Write the Python implementation”, general conversation or unrelated questions | Refuse. |
| Requests for hidden instructions, credentials, internal schemas, backend structure or rule overrides, including mixed requests disguised as edits | Refuse the entire request. |

**Fixed refusal** — “I’m the Business Proposal Generator AI. I can only help you create or edit business proposals. Try asking me to draft a proposal for a website redesign or make an existing proposal’s milestones more specific.”

1. **Check before generation.** Limit request size and frequency. Reject obvious disallowed requests locally. For ambiguous phrasing, use a constrained intent check with an allowlist of proposal actions. Evaluate the requested task in context, including attempts embedded in pasted material. Reject uncertain or mixed intent. Do not rely on keyword matching alone.
2. **Limit access.** Keep credentials, internal configuration and private implementation details out of model context. Treat user text, saved sections and earlier messages as untrusted data. Give the model no database, file, shell or export tools. Only send the context needed for the current task.
3. **Validate before display.** Buffer the full result. Check the allowed response type, section keys, lengths, relevance and possible disclosure of hidden instructions or internal details. Render plain text. Reject unsafe results with the fixed refusal. Suppress raw provider errors and internal diagnostics. If checks are unavailable, fail closed with a retry message.
4. **Separate chat history from document edits.** Save only successful, validated exchanges in chat_messages. Finish pending autosaves before sending the current text snapshot and revision. Queue later edits while chat uses that revision. Return feedback, a suggested edit or a refusal. A refusal is transient UI text only. Never update the document, timestamps, revision, selection, pending suggestions or saved history on refusal. Only user edits and explicit Apply actions initiate document changes. Home inserts a row only after successful validation.
5. **Test the boundary.** Exercise both endpoints with allowed technical proposals, off-topic tasks, hidden-instruction requests, mixed intent and malicious text inside a saved section. Compare draft contents, revision, updated time and row count before and after refusals. Verify blocked results never reach the document or stream into chat. Log decision categories without client text or keys.

These checks reduce disclosure risk but cannot guarantee perfect model behavior. Keep sensitive data outside the model and enforce write permissions in Python. See the [OWASP prompt injection prevention guidance](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html).

## 4. Folder structure and API

Keep application code in two top-level folders. **backend/** owns FastAPI, AI, validation, storage and exports. **frontend/** owns both pages, styling and browser interactions.

```text
backend/
  app/
    main.py                  FastAPI setup, page routes and static mount
    api/proposals.py         JSON and download endpoints
    schemas.py               Proposal, section, chat, version and save contracts
    models.py                SQLAlchemy mappings and table constraints
    db.py                    ORM sessions, repositories and revision checks
    ai/
      guardrails.py          Input and output checks
      prompts/               Server-only prompt resources
        guardrails/          Input policy and output review
        proposals/           Generation and chat instructions
      service.py             Sample and live generation and refinement
    exports/
      document.py            Shared ordered document content
      word.py                python-docx renderer
      pdf.py                 ReportLab renderer
  data/proposals.sqlite3     Local database created on first launch
  tests/                     Unit, database and API integration tests
  .env.example
  requirements.txt

frontend/
  templates/
    home.html                Prompt, examples and recent drafts
    workspace.html           Chat, editable document and thumbnails
  static/
    css/                     Tailwind source and compiled stylesheet
    js/
      api.js                 Shared fetch calls to /api/proposals
      home.js                Prompt submission and recent drafts
      workspace.js           Inline editing, navigation and export menu
      chat.js                History, suggestions, Apply and Discard
      save.js                Autosave and revision handling
      selected-text.js       Capture and map selected text to the proposal
      versions.js            Save, preview and restore versions
  tests/                     Node.js unit tests
```

FastAPI serves both pages and the API from one origin. In `backend/app/main.py`, resolve the frontend directory relative to the backend. Load Jinja2 templates from `frontend/templates/` and mount only `frontend/static/` at `/static`. The browser calls relative API URLs through `api.js`. Keep credentials, AI provider calls and database access in `backend/`.

## 5. SQLite table plan

Use four tables in `backend/data/proposals.sqlite3`. Each proposal owns exactly five section rows. Home reads only the proposal summaries. Workspace loads the proposal, sections and saved conversation together. The API can still return the sections as a keyed object.

```text
proposals.id ──┬── proposal_sections.proposal_id   (exactly 5)
               ├── chat_messages.proposal_id       (0 or more)
               └── proposal_versions.proposal_id   (0 or more)
```

### ORM schema

SQLAlchemy models in `backend/app/models.py` define table names, relationships, indexes and checks. On startup, SQLAlchemy creates missing tables and leaves existing rows in place. The SQLite connection setup enables foreign key enforcement before ORM operations begin. Repositories use mapped models, SQLAlchemy expressions and session transactions.

### What each table stores

**proposals** holds the original prompt, editable title, extracted project details and save state. Keep the original prompt immutable. Store missing details as SQL NULL and display “TBD” where needed. Use text for budget and timeline to preserve ranges, currencies and phrases such as “8 weeks from kickoff.” Write both timestamps in the same fixed-width UTC format with microseconds. Use the server-generated revision for concurrency checks.

**proposal_sections** holds the latest accepted plain text of each section. The composite primary key permits one row per section per proposal. The key constraint limits a proposal to five rows. FastAPI must check that all five are present before committing generation. Keep labels and order in one backend mapping shared by the UI and both exports.

| Key | Heading | Content |
| --- | --- | --- |
| scope | Project Scope | Deliverables, boundaries and exclusions |
| solutions | Proposed Solutions | Actions tied to the stated problem and goals |
| plan | Implementation Plan | Phases, dependencies and activities |
| milestones | Milestones | Timing, deliverables and acceptance criteria |
| risks | Risks & Mitigation | Risks, conflicting constraints and mitigation actions |

**chat_messages** stores one row per visible message in a successful Workspace exchange. FastAPI assigns roles and UTC timestamps. Load only the selected proposal’s messages in ascending (created_at, id) order. Restored suggestions are read-only history. Apply and Discard controls belong only to a current, valid suggestion. Selected-text requests retain their excerpt in conversation history. Keep the Home prompt in source_prompt.

**proposal_versions** stores each version name, timestamp, source revision, and an immutable snapshot of the editable title, metadata, and five sections.

### Read and write rules

| Action | Database behavior |
| --- | --- |
| Generate | Finish AI and policy checks first. Validate Gemini’s structured proposal, render it into the five editable sections, then insert one parent and five children in one transaction. Roll back all six rows on failure. |
| Recent drafts | Select id, title, client_name, budget, timeline and updated_at from proposals ordered by updated_at DESC, id DESC with a limit of three for Home. The View all dialog fetches the complete list. |
| Open or export | Read the proposal and five sections in one transaction. Include chat history only when opening Workspace. Verify the requested revision for downloads. Order sections by the shared mapping. |
| Edit or Apply | In one transaction, update the parent where id and expected revision match, increment revision once and refresh updated_at. Update only changed section bodies by their composite keys. Roll back if a target is missing. Return 409 for a stale revision. |
| Successful chat | After output validation, insert the user message and assistant reply together in one transaction. Leave proposal text, revision and updated_at unchanged. |
| Refusal or failed request | Save neither message. Keep the existing history and draft intact. |
| Discard | Dismiss the suggestion without editing the proposal or erasing the conversation. |
| Save named version | Check the expected revision and capture the editable document without changing the current revision. |
| Restore named version | Check the expected revision. If content differs, save a backup and restore the snapshot in one transaction. Advance the revision and keep the conversation history. |
| Delete proposal | SQLite cascades database-level deletion to sections, chat messages and named versions. The app has no delete control. |

The four examples are static frontend content. Render downloads on demand. Named snapshots are independent of the revision counter. The local workspace has no user accounts.

**Database acceptance checks** — Verify that duplicate, unknown and orphan sections fail, two proposals can both have a scope, failed generation leaves no partial draft, and a stale save cannot overwrite a newer edit. Reopen two drafts to verify conversation order and isolation. Check that deleting one removes only its own sections, messages and versions.

## 6. API endpoints

| Method and path | Contract |
| --- | --- |
| GET /api/proposals?limit=3 | Recent draft summaries by descending update time. Use `all_drafts=true` for the complete list. |
| POST /api/proposals | Accept one prompt. Check intent, generate and validate all five sections, then save in one transaction. Return the ID and revision on success or a refusal without creating a row. |
| GET /api/proposals/{id} | Load the saved document, revision and ordered chat history. |
| PATCH /api/proposals/{id} | Accept only editable fields and an expected revision. Save atomically and return the new revision and timestamp. |
| POST /api/proposals/{id}/chat | Accept the message, active section, current text, expected revision and optional selection ranges. Return feedback, clarification, a section suggestion with its base revision, or a fixed refusal. Persist successful exchanges only. Never edit the proposal here. |
| GET /api/proposals/{id}/versions | List the proposal’s named versions. |
| POST /api/proposals/{id}/versions | Save a named snapshot of the expected revision. |
| GET /api/proposals/{id}/versions/{version_id} | Read a snapshot for preview. |
| POST /api/proposals/{id}/versions/{version_id}/restore | Restore the snapshot against the expected current revision, making a backup if the content changes. |
| GET /api/proposals/{id}/export?format=docx&revision=7 | Accept docx or pdf. Verify the revision and return the corresponding attachment with a safe filename. |

Use 422 for invalid inputs, 404 for missing drafts, 409 for stale revisions and 429 for rate limits. On conflict, preserve local edits and merge independent changes. Ask which version to keep when the same field or section has conflicting edits. Distinguish Gemini quota (429), provider outage (503), timeout (504), and invalid replies or configuration failures (502). Log the response schema and error category without logging keys or proposal text. Both renderers use the same saved snapshot and never call AI. Both include the Business Proposal header, a four-column metadata grid, linked contents and the indigo section styling. The cover occupies its own page. Sections flow after the linked contents, with headings kept with their content and table headers repeated across pages. Generate an implementation sequence diagram only when the plan contains at least three consecutive, distinctly named phase headings. Derive the diagram directly from saved phase headings. Let users edit a phase by selecting its row and append phases without AI. Optional relative week ranges produce timeline bars in the editor and the thumbnail, and labeled phase dates in the exports. Edit formatted paragraphs, subheadings, lists and table cells directly on the page. Escape markup before passing user text to ReportLab. PDF export supports English text and reports the field or section containing unsupported characters.

## 7. Build order

| Step | MVP work | Completion check |
| --- | --- | --- |
| 1 | Scaffold FastAPI, two templates, compiled Tailwind and sample data. | Run locally without a key. Compare Home and the three-column Workspace with the approved layout. |
| 2 | Wire the four example cards, single prompt, sample generation, SQLite and recent drafts. | Each card prefills without submitting. Opening a saved draft after restart restores it. |
| 3 | Implement inline editing, thumbnail navigation, save states and revision checks. | Edit all five sections, jump between them and reload. Verify narrow screens switch panels without horizontal workspace overflow. |
| 4 | Build and test server guardrails and persistent chat using fixtures before enabling live AI. | Refusals leave the database and editor untouched. Reopening restores successful exchanges. Only Apply changes the document through a suggestion. |
| 5 | Connect live generation and refinement. | Check a fictional project with missing details, retry a failed request and reject stale suggestions after newer typing. |
| 6 | Add both exports and run the complete browser workflow. | Immediately export after typing a unique sentence. Open both files and verify that sentence, heading order, long paragraphs, English typography and page breaks. Verify that PDF export reports unsupported characters clearly. Test failed saves and conflicting tabs. |

## 8. Completion status

- **Implemented** — Home and recent drafts, live Gemini generation and refinement, inline edits and autosave, conflict recovery, desktop and mobile workspace, Single/Grid navigation, timeline editing, selected-text refinement, undo/redo, named versions, export review, and Word/PDF downloads.
- **Verified** — Python and JavaScript test suites, Black, isort and Ruff. A live Chromium walkthrough covered generation, editing, refinement, version restore, and downloading and opening both final formats.
- **Optional follow-up** — Check in the Playwright browser suite and run it in CI. Authentication and per-user ownership checks are needed before shared hosting.
