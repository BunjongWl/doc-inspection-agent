# doc-inspection-agent

A configurable document inspection agent that reads documents, checks them against per-profile
rules, and hands the result to a person for review and confirmation.

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

[English](README.md) · [ไทย](README.th.md)

## About

`doc-inspection-agent` is a document inspection assistant built as a "Mini AI Agent Engineering"
final project. It separates document reading, rule-based analysis, and human confirmation, and
supports three work modes.

| Mode | Input | What it does |
|---|---|---|
| `IMAGE_VS_IMAGE` | `Bill` + `Inv` + `PO` documents, or a two-document invoice/PO set (PDF or PNG) | compares document numbers, items, quantities and totals across the billing set |
| `IMAGE_VS_API` | one document plus a contract reference | fetches reference data from the mock reference API and compares it with the document |
| `IMAGE_TO_RECORD` | one filled form (PDF or PNG) | extracts fields into records for human review and CSV export |

Documents may be uploaded as `.pdf` or `.png`. A PDF is normalized in memory to a PNG of its first
page with `pypdfium2`; the original file is not stored.

The LLM interprets unstructured data and matches meaning, but only items a person confirms are
recorded or exported. The AI never approves anything by itself. The public version uses sample data
and mock services only.

## Human-in-the-loop guarantee

- Every inspection ends as `NEEDS_REVIEW` or `READY_TO_APPROVE`; neither one records anything by
  itself.
- A confirmation request with unresolved required fields or non-`PASS` checklist items is refused
  with `409 Conflict`. The reviewer must edit the fields (or recheck) first.
- Confirming is an explicit action with an actor and a reason, and it is appended to an append-only
  audit trail together with every earlier edit and recheck.
- Only records in the `CONFIRMED` state are returned by the CSV export, and the export is generated
  on request — no unconfirmed record ever leaves the system.

## Architecture

- **Frontend** — Next.js (App Router) + Tailwind CSS, served on `3098`. It proxies `/api/*` and
  `/backend-health` to the backend through `next.config.mjs`.
- **Backend** — FastAPI + Pydantic, served on `8098`. It owns the inspection services, the profile
  registry, the review service, the export service and the provider adapters.
- **Storage** — SQLite. Inspections are staged in one table and every review action is appended to
  an `audit_events` table; both live in `backend/data/inspection.sqlite3` by default.
- **Providers** — `mock` by default, or `live` through any OpenAI-compatible Vision OCR and
  Reasoning LLM endpoint. The adapter is configured entirely from environment variables and behaves
  the same way for both providers.
- **Profiles** — JSON files under `backend/data/profiles/`, editable through the Profile Studio at
  `/profiles` or the profile API. A profile may also carry natural-language `ai_policies`, which the
  review service evaluates as extra checklist items.
- **Evaluation** — a 22-case synthetic benchmark that drives every work mode and the eight agentic
  flows through the real HTTP routes with `TestClient` and asserts the match, the CSV membership and
  the human-confirmation guard, including two Thai-first (`locale="th"`) Agentic cases.

```text
backend/
  app/            FastAPI app, routes, services, providers, profiles registry, SQLite access
  data/           profiles, fixtures and the local SQLite database (database is gitignored)
  tests/          pytest suites, including the Phase 3 evaluation benchmark
frontend/
  src/app/        Next.js pages: / (Document intake, Review & Confirm with 3 sub-views,
                  Recent History), /exports (CSV Table, JSON API Feed) and /profiles (Profile Studio)
  src/components/ shared InfoTooltip and sub-menu bar, plus intake, review, export and
                  profile-editing components
  src/lib/        typed backend client and document helpers
  src/styles/     shared design tokens
```

## Prerequisites

- **Python 3.10+** (`backend/pyproject.toml` requires `>=3.10`)
- **Node.js 20+** and npm
- Git

No OCR or LLM service is required for the default mock mode.

## Clean-clone quickstart

All commands are run from the repository root. Use the `backend\.venv\Scripts\...` form on
Windows; on macOS and Linux use `backend/.venv/bin/...` instead.

### 1. Clone and enter the project

```bash
git clone <your-fork-url> doc-inspection-agent
cd doc-inspection-agent
```

### 2. Backend

```bash
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Create the local backend environment file from the tracked template:

```bash
copy .env.example .env
```

(On macOS and Linux: `cp .env.example .env`.) The template already binds the backend to
`127.0.0.1:8098`, the frontend origin to `http://localhost:3098`, and the provider mode to `mock`.
Edit the copy only for a live provider; never commit it.

Start the API from the repository root:

```bash
backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8098 --reload
```

The SQLite file and its tables are created on first use under `backend/data/`. The database file is
gitignored; delete it to start from a clean inspection history.

### 3. Frontend

```bash
copy frontend\.env.example frontend\.env.local
npm --prefix frontend install
npm --prefix frontend run dev
```

(On macOS and Linux: `cp frontend/.env.example frontend/.env.local`.) The frontend listens on
`http://localhost:3098` and proxies API calls to `BACKEND_BASE_URL`, which defaults to
`http://127.0.0.1:8098`.

### 4. Verify

```bash
curl http://127.0.0.1:8098/health
curl http://127.0.0.1:8098/api/runtime
```

`/health` returns `{"status":"ok"}`. `/api/runtime` reports the active provider mode and whether an
OCR endpoint and an LLM endpoint are configured. Open `http://localhost:3098` for the inspection
workspace, `http://localhost:3098/exports` for the confirmed CSV and JSON exports, and
`http://localhost:3098/profiles` for the Profile Studio.

## Configuration — mock vs live providers

The backend reads `.env` from the working directory (the repository root when the quickstart is
followed). `INSPECTION_PROVIDER_MODE=mock` is the safe default and needs no external service. Set it
to `live` to use an OpenAI-compatible OCR endpoint and an OpenAI-compatible reasoning endpoint.

| Variable | Purpose | Default |
|---|---|---|
| `BACKEND_HOST` | Interface the API binds to | `127.0.0.1` |
| `BACKEND_PORT` | Backend port | `8098` |
| `FRONTEND_PORT` | Port used to build the default allowed origins | `3098` |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins | `http://localhost:3098,http://127.0.0.1:3098` |
| `DATABASE_PATH` | SQLite file path | `backend/data/inspection.sqlite3` |
| `INSPECTION_PROVIDER_MODE` | `mock` or `live` | `mock` |
| `OCR_API_BASE` | Base URL of the Vision OCR endpoint, for example `https://your-ocr-gateway.example/v1` | empty |
| `OCR_API_KEY` | Vision OCR API key | empty |
| `OCR_MODEL` | Vision OCR model name | empty |
| `OCR_API_STYLE` | OCR transport: `auto`, `openai`, `openai_markdown` or `ollama_markdown` | `auto` |
| `AI_API_BASE` | Fallback base URL for both providers when `OCR_API_BASE` or `LLM_API_BASE` is empty | empty |
| `AI_API_KEY` | Fallback API key for both providers | empty |
| `AI_MODEL` | Fallback model name for both providers | empty |
| `LLM_API_BASE` | Base URL of the reasoning endpoint, for example `https://your-llm-gateway.example/v1` | empty |
| `LLM_API_KEY` | Reasoning LLM API key | empty |
| `LLM_MODEL` | Reasoning model name | empty |
| `PROVIDER_TIMEOUT_SEC` | Per-request timeout for both live providers | `30` |

`OCR_API_STYLE` selects how the live OCR provider reads a page.

- `openai` keeps the one-stage OpenAI Vision path: the page image goes to `OCR_API_BASE` as a
  `chat/completions` request that returns the final JSON in one answer.
- `openai_markdown` uses a two-stage path for a task-specific Markdown OCR model served behind an
  authenticated OpenAI-compatible API (for example a hosted Typhoon OCR endpoint or vLLM serving an
  OCR Markdown model). Stage 1 sends the page image and the full v1.5 OCR prompt to the
  `chat/completions` route of `OCR_API_BASE` with `Authorization: Bearer <OCR_API_KEY>` and reads the
  Markdown answer, which is stored as the raw text. Stage 2 sends that Markdown to `LLM_API_BASE` and
  asks for the profile's JSON.
- `ollama_markdown` uses the same two-stage path against a task-specific OCR model served by Ollama.
  Stage 1 posts the page and the full v1.5 OCR prompt to the `/api/chat` route of the host in
  `OCR_API_BASE` and reads the Markdown answer. Stage 2 sends that Markdown, with thinking disabled
  through `/no_think` and `chat_template_kwargs`, to `LLM_API_BASE` and asks for the profile's JSON.
  If the LLM rejects `chat_template_kwargs` with HTTP `400`, the request is retried once without it.
- `auto`, the default, chooses `openai_markdown` when `OCR_API_BASE` contains `opentyphoon.ai` or
  `OCR_MODEL` contains `ocr-markdown`; `ollama_markdown` when `OCR_MODEL` contains `typhoon-ocr` and
  it is a `scb10x/` model, the base URL holds `11434`, or no key is set; `openai_markdown` for any
  other `typhoon-ocr` model with a key; and `openai` otherwise.

`AI_API_BASE`, `AI_API_KEY` and `AI_MODEL` fill in whichever per-provider variable is empty, so one
endpoint and one key can power OCR, reasoning, or both. When the OCR style resolves to `openai` and
neither `LLM_API_BASE` nor `LLM_MODEL` is set, the same one-stage VLM is reused for reasoning.

Three copy-paste recipes:

Preset A — no GPU, mock services (the safe default):

```bash
INSPECTION_PROVIDER_MODE=mock
```

Preset B — one local VLM or one cloud API key:

```bash
INSPECTION_PROVIDER_MODE=live
AI_API_BASE=https://your-single-model-gateway.example/v1
AI_API_KEY=your-api-key-here
AI_MODEL=your-vision-model
```

`/api/runtime` reports `"topology": "single_model"` for this shape, and all three workflows run.

Preset C — split OCR and reasoning with a local Ollama Markdown OCR model:

```bash
INSPECTION_PROVIDER_MODE=live
OCR_API_STYLE=auto
OCR_API_BASE=http://your-ollama-host.example:11434
OCR_MODEL=scb10x/typhoon-ocr1.5-3b
OCR_API_KEY=
LLM_API_BASE=https://your-llm-gateway.example/v1
LLM_API_KEY=your-api-key-here
LLM_MODEL=your-reasoning-model
```

Preset C with an authenticated cloud or vLLM Markdown OCR endpoint instead of Ollama:

```bash
INSPECTION_PROVIDER_MODE=live
OCR_API_STYLE=openai_markdown
OCR_API_BASE=https://your-ocr-gateway.example/v1
OCR_API_KEY=your-api-key-here
OCR_MODEL=your-ocr-markdown-model
LLM_API_BASE=https://your-llm-gateway.example/v1
LLM_API_KEY=your-api-key-here
LLM_MODEL=your-reasoning-model
```

`GET /api/runtime` reports `provider_mode`, `topology` (`mock`, `unconfigured`, `ocr_only`,
`llm_only`, `single_model` or `split_ocr_llm`), the resolved `ocr_api_style`, `ocr_configured`,
`llm_configured`, `ocr_auth_configured` and `llm_auth_configured`. It never returns a URL, an API key
or a model name.

Both two-stage styles require a stage-2 endpoint. When `LLM_API_BASE`/`LLM_MODEL` and `AI_*` are all
empty, or when either stage fails, the inspection is still stored as `NEEDS_REVIEW` with a WARNING.

A live-mode failure never corrupts a record. If the OCR call times out or cannot be reached, the
inspection is stored as `NEEDS_REVIEW` with an `ocr_provider_status` WARNING and a reason. If the
reasoning call fails or its endpoint is not configured, the checklist falls back to the
deterministic rule checks for the selected profile.

The frontend `.env.local` holds `PORT`, `BACKEND_BASE_URL`, `NEXT_PUBLIC_BACKEND_PORT`,
`NEXT_PUBLIC_FRONTEND_PORT` and optional `ALLOWED_DEV_ORIGINS` (comma-separated hostnames that the
Next.js dev server accepts for cross-origin requests; `localhost` and `127.0.0.1` are always
allowed); only the tracked `frontend/.env.example` template is committed.

## Using the app

The top main menu has three categories:

| Main menu | Route | What it holds |
|---|---|---|
| `Document inspection` | `/` | `Document intake`, `Review & Confirm` and `Recent History` sub-menus |
| `Exports` | `/exports` | `CSV Table` and `JSON API Feed` sub-menus |
| `Profile Studio` | `/profiles` | `General & Fields`, `Rules & Focus`, `Warnings & API`, `Schema & Status Guide` and `AI Rule Assistant` sub-menus |

Each page shows its sub-menus as a horizontal tab bar, so one page holds one task-focused view at a
time. The header on every page also carries a `TH` / `EN` language toggle that switches the interface
language at once and remembers the choice in the browser.

Help text lives in an `InfoTooltip` (`ⓘ`) icon instead of an inline paragraph: the icon opens its text
on mouse hover, on keyboard focus and on a tap, and closes on `Escape` or a click outside. The
workspace is Thai-first, so a cold load starts with `lang="th"`, and every tooltip follows the chosen
language. The same compaction keeps `/`, `/exports` and `/profiles` on one desktop screen: the
`Review & Confirm` workspace splits into `Summary & Confirm`, `Fields & Edit` and
`AI Memo & Copilot` sub-views, and `Profile Studio` shows a single card whose horizontal switcher
chooses the profile instead of a grid of cards.

1. Open `Document inspection` (`/`) and pick one of the three sample profiles on the `Document intake`
   sub-menu. The runtime badge shows whether the backend is in `mock` or `live` mode.
2. Add the required documents as PDF or PNG files, or take a camera shot for a PNG. The
   `IMAGE_VS_IMAGE` profile also accepts the optional third `Bill`/`Inv`/`PO` document for a
   three-document billing set.
3. Run the inspection. The workspace moves to the `Review & Confirm` sub-menu and opens the
   `Summary & Confirm` sub-view; its tab shows the passing ratio. The result lists each rule with
   `PASS`, `FAIL` or `WARNING`, the extracted values and the reason behind every check.
4. Open `Fields & Edit` to change any field with an actor and a reason, then recheck; the audit trail
   sits under the same sub-view. `AI Memo & Copilot` holds the agent step trace, the anomalies, the
   vendor memo and the Copilot. Edits and rechecks are appended to the audit trail.
5. Confirm in `Summary & Confirm` only when the review is complete. A premature confirmation is
   refused with `409` while required values or checklist items are unresolved.
6. Open the `Recent History` sub-menu to reopen a staged or confirmed record without uploading the
   document again.
7. Open `Exports` (`/exports`) and use the `CSV Table` or `JSON API Feed` sub-menu. Both exports
   contain only `CONFIRMED` rows.
8. Open `Profile Studio` (`/profiles`), choose a profile in the single Studio card's horizontal
   switcher, then move between `General & Fields`, `Rules & Focus`, `Warnings & API`,
   `Schema & Status Guide` and `AI Rule Assistant`; unsaved edits stay in the shared draft. Every
   save is validated by the backend before it replaces the stored profile.

### Agentic workflows

- **Smart Agent Dropzone** (on `/`, `Document intake`): drop one to five unlabelled PDF or PNG files.
  `POST /api/agent/triage` classifies each document, routes the bundle to `IMAGE_VS_IMAGE`,
  `IMAGE_VS_API` or `IMAGE_TO_RECORD`, fetches a missing purchase order from the Mock PO ETL lookup,
  and stages the inspection. The staged record still stops at `NEEDS_REVIEW` or `READY_TO_APPROVE`;
  a person confirms it.
- **Agent Step Trace and anomalies** (`Review & Confirm`): every staged inspection keeps its ordered
  `agent_steps` — classify, PO or contract lookup, duplicate-history scan, line-math check, policy
  checks and memo synthesis — together with the `anomalies` those tools found, such as
  `duplicate_document_history`, `line_math_discrepancy` and `unsigned_document`. Tools only report;
  the checklist and the human confirmation gate still decide the status.
- **Natural-language AI policies** (`Profile Studio`, `Rules & Focus`): a profile may carry an
  `ai_policies` list. Each statement becomes an `ai_policy_<n>` checklist item that can pass, warn or
  fail, and a failing policy blocks confirmation with `409`.
- **Vendor memo draft** (`Review & Confirm`): `POST /api/inspections/{id}/draft-memo` turns the
  current findings into a polite vendor correction or an internal escalation memo, in Thai or
  English, and appends a `memo_drafted` audit event.
- **Agent Copilot** (`Review & Confirm`): `POST /api/inspections/{id}/copilot` answers a reviewer's
  question from the stored values, the checklist and the tool findings, and appends an
  `agent_copilot` audit event. Neither the memo nor the copilot can confirm or export a record.

The agentic layer is grouped into three pillars:

- **Cross-Document Root-Cause Analyst + Auto-Draft Vendor Email.** When `total_match` or
  `billing_total_match` fails, `investigate_root_causes_tool` back-calculates the monetary delta and
  traces it to a document note, such as the `+450.00 THB` freight charge on the billing note, and
  records a `cross_doc_root_cause` anomaly with a concrete `remediation`. `POST
  /api/inspections/{id}/draft-memo` turns that finding into a vendor clarification or rejection email
  with a subject line that a person can copy and send; the system never sends it.
- **AI Rule Assistant: Prompt-to-Profile Generator + Learn from Past Corrections.** On `Profile
  Studio`, `AI Rule Assistant` posts a plain-language rule to `POST
  /api/profiles/{profile_id}/synthesize` and receives a validated `draft_profile` whose
  `ai_policies` become `ai_policy_<n>` checklist items; a person reviews the applied changes before
  saving. `GET /api/profiles/{profile_id}/learn-corrections` mines the stored `field_edited` audit
  events and proposes `item_aliases`, AI policies and warning conditions, which a person applies by
  hand.
- **Chronological Anomaly Reasoning + 3-Line Executive Risk Brief.** A backdated invoice raises a
  `chronological_order_violation` anomaly that names both dates, after the fixed checklist has already
  passed. Every inspection also carries `risk_level` (`LOW`, `MEDIUM` or `HIGH`) and exactly three
  `executive_brief_lines`: the risk and the documents, the primary finding, and the approver's next
  action.

## API reference

All routes are served by the backend on `8098` and proxied under the same paths by the frontend on
`3098`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `GET` | `/api/runtime` | Active provider mode and endpoint configuration |
| `POST` | `/api/inspections/image-vs-image` | Inspect a two- or three-document billing set |
| `POST` | `/api/inspections/image-vs-api` | Inspect a document against mock reference data |
| `POST` | `/api/inspections/image-to-record` | Inspect one PDF or PNG document as a raw body |
| `GET` | `/api/inspections` | List recent staged and confirmed inspections, newest first, bounded by `limit` |
| `GET` | `/api/inspections/{inspection_id}` | Read the staged inspection and its effective values |
| `PATCH` | `/api/inspections/{inspection_id}/fields` | Edit one field with `field`, `value`, `actor`, `reason` |
| `POST` | `/api/inspections/{inspection_id}/recheck` | Recompute the checklist and overall status |
| `POST` | `/api/inspections/{inspection_id}/confirm` | Confirm with `action`, `actor`, `reason` |
| `POST` | `/api/agent/triage` | Classify one to five unlabelled documents, route and stage an inspection |
| `POST` | `/api/inspections/{id}/copilot` | Ask the Agent Copilot a question about one inspection |
| `POST` | `/api/inspections/{id}/draft-memo` | Draft a vendor correction or internal escalation memo |
| `GET` | `/api/exports/confirmed.csv` | CSV export of confirmed records only |
| `GET` | `/api/exports/confirmed.json` | JSON pull feed of confirmed records only |
| `GET` | `/api/mock-etl/purchase-orders` | List the synthetic purchase-order reference records |
| `GET` | `/api/mock-etl/purchase-orders/{po_number}` | Look up one synthetic purchase order, `404` when unknown |
| `GET` | `/api/profiles` | List every profile |
| `GET` | `/api/profiles/{profile_id}` | Read one profile |
| `PUT` | `/api/profiles/{profile_id}` | Validate and save one profile |
| `POST` | `/api/profiles/{profile_id}/synthesize` | Turn a plain-language rule into a validated `draft_profile` |
| `GET` | `/api/profiles/{profile_id}/learn-corrections` | Mine past `field_edited` events into profile suggestions |

`IMAGE_TO_RECORD` takes the file as the raw request body with `Content-Type: image/png` or
`application/pdf`. `IMAGE_VS_IMAGE` and `IMAGE_VS_API` take JSON with base64 document fields
(`invoice_image_base64`, optional `purchase_order_image_base64`, optional `billing_note_image_base64`,
`image_base64`, optional `contract_no`, and `fixture_id`). `POST /api/inspections/image-vs-image`
accepts optional `purchase_order_number`: when `purchase_order_image_base64` is omitted, the Mock PO
ETL lookup supplies the reference purchase order from the synthetic
`backend/data/fixtures/mock_po_etl.json`, and an unknown number still stages a `NEEDS_REVIEW` record
with a WARNING. Unsupported upload types return `415`; undecodable or corrupt documents return `400`.

`GET /api/exports/confirmed.json` returns `{"count": <n>, "records": [...]}` and applies the same
confirmation gate as the CSV export, so a staged `NEEDS_REVIEW` or `READY_TO_APPROVE` record never
appears. Each record carries `inspection_id`, `profile_id`, `mode`, the edited `confirmed_values` as
nested JSON, `decision_time`, `confirmation_actor` and `confirmation_reason`. A profile may declare
`export_endpoint` (for example `/api/exports/confirmed.json`) and a `lookup_api` template such as
`/api/mock-etl/purchase-orders/{purchase_order_number}`; the Mock PO ETL routes read the synthetic
`backend/data/fixtures/mock_po_etl.json` and are read-only, so no outbound call leaves the process.

`POST /api/agent/triage` takes `{"documents": [{"filename", "content_type", "data_base64"}], "hint_text",
"fixture_id"}` with one to five documents and returns the staged inspection plus `triage`
(`detected_profile_id`, `classified_documents`, `auto_lookup_used`, `routing_reason`) and
`agent_steps`. A bad base64 payload, a corrupt document or more than five files returns `400` and
stages nothing. `POST /api/inspections/{id}/copilot` takes `actor`, `message` and `locale`; the
`/draft-memo` route takes `actor`, `tone` (`polite_vendor` or `internal_escalation`) and `locale`.

## Tests and evaluation

Run the backend suite from the repository root with the project virtual environment:

```bash
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
```

Run the Phase 3 evaluation benchmark on its own:

```bash
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests/test_phase3_evaluation.py -q
```

The benchmark generates its own synthetic documents, runs all 22 cases through the real HTTP
routes against a temporary database, and asserts `matched 22/22`, 9 confirmed CSV rows and 0
unconfirmed CSV rows. The ten `EVAL-AGT-*` cases also prove Smart Auto-Triage with the automatic PO
lookup, a natural-language `ai_policies` violation with its `409` guard, duplicate-history anomaly
discovery with vendor memo drafting, a Copilot question and answer round trip, the `+450.00` freight
root-cause trace with its auto-drafted vendor email, the backdated-invoice `chronological_order_violation`,
Prompt-to-Profile synthesis saved to a temporary profile copy, and audit-trail alias learning that
turns a repeated correction into an `item_aliases` entry. `EVAL-AGT-09` and `EVAL-AGT-10` repeat the
root-cause and synthesis flows in Thai: the brief, the anomalies and their remediation, the Agent
step summaries, every checklist reason, the memo and the Copilot answer are Thai, and a Thai prompt
synthesizes Thai `ai_policies` that fail a Saturday over-cap receipt. It also asserts that premature
confirmation returns `409` and that a corrupt PDF returns `400` without staging a record.

Run the frontend checks:

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

## Troubleshooting

- **A port is already in use.** `8098` and `3098` are the fixed ports for this project. Check what
  owns the port with `netstat -ano | findstr :8098` (or `:3098`), stop that process, and start the
  dev server again. Do not change the ports in one place only.
- **The frontend says the backend cannot be reached.** Confirm `http://127.0.0.1:8098/health`
  answers, and that `frontend/.env.local` points `BACKEND_BASE_URL` at the same host and port.
- **CORS error in the browser console.** Add the frontend origin to `ALLOWED_ORIGINS` in `.env`
  and restart the backend.
- **`400` on an upload.** The bytes match neither a PNG nor a PDF signature, the PDF is corrupt, a
  PDF has no pages, or a strict PNG check failed (signature, chunk layout, CRC, image data size).
  Re-export the document as a single-page PDF or a valid PNG.
- **`415` on an upload.** The request `Content-Type` is not `image/png` or `application/pdf` for
  the `IMAGE_TO_RECORD` route.
- **`409` when confirming.** Required values or checklist items are still unresolved. Edit the
  reported fields (or recheck) until every check is `PASS`, then confirm again.
- **A live inspection returns `NEEDS_REVIEW` with an `ocr_provider_status` warning.** The live OCR
  endpoint timed out or failed. Check `OCR_API_BASE`, `OCR_API_KEY`, `OCR_MODEL` and
  `PROVIDER_TIMEOUT_SEC`, then check `/api/runtime` to confirm the endpoint is configured.
- **The PDF preview or first page looks wrong.** Only the first page is normalized; split the
  document so the page you need is page one.

## Demo and portfolio

See [DEMO_PORTFOLIO.md](DEMO_PORTFOLIO.md) for the 7-step Demo Day walkthrough, the architecture and
human-in-the-loop diagrams, the reproduced `matched 22/22` benchmark table, the component boundary
inventory and the known prototype limitations.

## Roadmap

- Development & Build Sprint — 12 Dec 2026
- Integration, Evaluation & Polish — 13–18 Dec 2026
- Demo Day & Portfolio Packaging — 19 Dec 2026

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This project is licensed under the [MIT License](LICENSE).
