# Contributing to doc-inspection-agent

Thanks for your interest in contributing! This guide is for classmates and anyone
else who wants to help.

This repository is a public, sample-data-only build. It uses mock providers, synthetic
documents and in-repo fixtures. It never ships a real credential, a real document, or a
company-internal hostname.

## Repository layout

| Path | Holds |
|---|---|
| `backend/app/routes/` | FastAPI routes for inspections, review, export, profiles and the Mock PO ETL |
| `backend/app/services/` | Inspection, review, export, evaluation and document-media logic |
| `backend/app/providers/` | Mock, live OpenAI-compatible and interface code for OCR and reasoning |
| `backend/app/repositories/` | SQLite staging and append-only audit storage |
| `backend/data/profiles/` | The three sample JSON profiles |
| `backend/data/fixtures/` | Synthetic documents, Mock PO ETL records and the evaluation cases |
| `backend/tests/` | The pytest suite, including the Phase 3 evaluation and public-document checks |
| `frontend/src/app/` | Next.js pages, including the `/` workspace and `/profiles` Profile Studio |
| `frontend/src/components/` | Intake, review, export, recent-inspections and profile-editor components |
| `frontend/src/lib/` | API client and the `TH` / `EN` dictionary, with Thai as the default UI language |
| `frontend/src/styles/` | Shared design tokens and global styles |
| `DEMO_PORTFOLIO.md` | Demo Day script and the reproducible 22-case benchmark table |
| `README.md`, `README.th.md` | English and Thai setup and integration guides |

## Fixed ports

Development and the demo build both use the same two ports:

- Backend: `8098`
- Frontend: `3098`

Run the backend on `8098` and the frontend on `3098`. Do not change either port in a
pull request; the proxy, the scripts and the documentation all assume them.

## Set up a clean clone

From the repository root:

```bash
python -m venv backend/.venv
backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend install
```

Run both servers in separate terminals:

```bash
backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8098
npm --prefix frontend run dev
```

Then open `http://localhost:3098`. The header shows `MOCK` and `Backend Online` when the
backend answers `GET /health`.

## Verify a change before opening a pull request

Run the same checks the project runs:

```bash
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests/test_phase3_evaluation.py -q
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

The full backend suite is the `pytest` command above; the second command runs only the
Phase 3 evaluation and prints its per-case results. `typecheck` catches TypeScript
errors, and `build` proves the production bundle compiles. Report the exact counts and
any suite you could not run.

The reproducible benchmark table in `DEMO_PORTFOLIO.md` must be generated, never typed by
hand:

```bash
backend\.venv\Scripts\python.exe -c "from backend.app.services.evaluation import run_phase3_evaluation, format_evaluation_markdown; print(format_evaluation_markdown(run_phase3_evaluation()))"
```

The suite holds 22 cases. The last two (`EVAL-AGT-09` and `EVAL-AGT-10`) call the same Agentic
routes with `locale="th"` and prove Thai briefs, anomalies, remediation, checklist reasons, Agent
step summaries, vendor memos, Copilot answers and synthesized `ai_policies`. The web workspace
defaults to Thai and offers an `EN` toggle; both languages must keep working when a page or a
message changes.

## Add a sample profile or a synthetic fixture safely

- A profile is a JSON file under `backend/data/profiles/`. Copy an existing profile, give it
  a new `profile_id`, and save it through Profile Studio or `PUT /api/profiles/{profile_id}`
  so the same validation runs as for a user edit.
- A synthetic document belongs in `backend/data/fixtures/`, in the same shape as the existing
  sets, and must be generated or written from made-up values only.
- A Mock PO ETL record belongs in `backend/data/fixtures/mock_po_etl.json` with a synthetic
  `purchase_order_number` and `SYN-` prefixed values.
- A new evaluation case belongs in `backend/data/fixtures/phase3_eval_cases.json`, and the
  tests in `backend/tests/test_phase3_evaluation.py` and
  `backend/tests/test_portfolio_docs.py` must be updated with its count and expected statuses.
- Never point a fixture at a real person, company, document number, URL or address.

## Code conventions

- Python code files carry no comments and no non-runtime docstrings. The code and the tests
  say what it does; a pull request description says why.
- Keep machine-read directives such as `# noqa` and `# type: ignore` as they are.
- Keep each pull request small and focused on one change, and add or update tests when the
  behaviour changes.
- Keep the existing UI tokens, type scale and spacing scale in `frontend/src/styles/`; do
  not add a second palette or a one-off font size.

## Public-repository data safety

Everything here is visible to the whole world. Before you commit or push:

1. Never add an API key, token, password, connection string or private key.
2. Never commit a real `.env`. Only `.env.example` with placeholder values is tracked; a
   real `.env` stays local and untracked.
3. Never add an internal URL, hostname, IP address, infrastructure detail or real customer
   or business data.
4. Use sample and mock data only. Real scanned documents, real names and production records
   do not belong in this repository, including under `uploads/`.
5. Do not commit `uploads/`, `.handoff/`, `.scratch/`, `AGENTS.md`, `CLAUDE.md`,
   `opencode.json` or `ecosystem.config.js`.
6. Run `git status` and review `git diff --cached` before every commit. If anything looks
   like real data or a secret, remove it and ask the maintainer instead of committing it.

## How to contribute

1. **Fork** the repository to your own GitHub account.
2. **Clone** your fork locally.
3. **Create a branch** for your change:
   ```
   git checkout -b feature/your-feature-name
   ```
4. **Make your changes** and commit them with a clear message.
5. **Push** your branch to your fork.
6. Open a **pull request** against the `main` branch here.

Write a clear pull request title and description: what changed, why, which commands you ran,
and anything you could not verify.

## Reporting issues

Open an issue with:

- what you were doing,
- what you expected to happen,
- what actually happened,
- steps to reproduce.

## License

By submitting a pull request, you agree that your contribution is licensed under
the project's [MIT License](LICENSE).
