# Demo Day Script and Public Portfolio Package

This document is the presenter's guide for Demo Day and the evidence package for the public
repository. It covers the live 7-step walkthrough, the architecture and human-in-the-loop
diagrams, the reproducible Phase 3 benchmark results, the component boundary inventory, and the
known prototype limitations. Every benchmark value below comes from a fresh run of
`run_phase3_evaluation()`; nothing in this file is a hand-written estimate.

The application runs with sample data and mock services only. No credential, internal host, or real
document is required to reproduce anything in this document.

---

## 1. Architecture & Human-in-the-Loop Diagrams

The running system is three nodes. The presentation node serves the workspace, the application node
owns the inspection logic and storage, and the AI services node supplies Stage 1 OCR and Stage 2
reasoning through either the deterministic mock providers or an OpenAI-compatible live endpoint.

```mermaid
flowchart LR
    UI["Presentation node - Next.js UI (Port 3098)"]
    API["Application node - FastAPI (Port 8098) + SQLite staging and audit_events"]
    AI["AI services node - Stage 1 Vision OCR and Stage 2 Reasoning LLM"]
    UI -->|"HTTP /api proxy"| API
    API -->|"document bytes"| AI
    AI -->|"extracted values and checklist"| API
    API -->|"staged result and audit trail"| UI
```

The same request through the human-in-the-loop path, including the moment the system refuses to
confirm on the reviewer's behalf:

```mermaid
sequenceDiagram
    actor Reviewer
    participant UI as Next.js UI 3098
    participant API as FastAPI 8098
    participant OCR as Stage 1 Vision OCR
    participant LLM as Stage 2 Reasoning LLM
    participant DB as SQLite staging and audit_events
    Reviewer->>UI: Upload Bill, Inv and PO documents
    UI->>API: POST /api/inspections/image-vs-image
    API->>OCR: Extract text and field candidates
    OCR-->>API: Extracted values with evidence
    API->>LLM: Interpret and match values against the profile rules
    LLM-->>API: Checklist, reasons and overall status
    API->>DB: Stage the inspection
    API-->>UI: READY_TO_APPROVE or NEEDS_REVIEW
    Reviewer->>UI: Press Review invoice match too early
    UI->>API: POST /api/inspections/{id}/confirm
    API-->>UI: 409 Conflict with the unresolved items
    Reviewer->>UI: Edit one dot-path field and press Recheck checklist
    UI->>API: PATCH /fields then POST /recheck
    API->>DB: Append field_edited and rechecked events
    API-->>UI: Recalculated checklist
    Reviewer->>UI: Confirm with actor and reason
    UI->>API: POST /api/inspections/{id}/confirm
    API->>DB: Append the decision event
    API-->>UI: CONFIRMED
    Reviewer->>UI: Download confirmed.csv
    UI->>API: GET /api/exports/confirmed.csv
    API-->>UI: Confirmed rows only
```

The guard is the point of the design: the AI may reach `READY_TO_APPROVE`, but only a person's
explicit confirmation with an actor and a reason turns a staged record into an exported one.

---

## 2. 7-Step Live Demo Script & Rehearsal Checklist

Start both servers before the room fills, then open the workspace. All UI steps happen on
`http://localhost:3098`.

```bash
backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8098
npm --prefix frontend run dev
```

Rehearsal checklist: the header shows the `MOCK` badge, `Backend Online` and the `TH` / `EN`
language toggle; the page opens in Thai and every explanation sits behind an `InfoTooltip` (`ⓘ`)
icon that opens on hover, keyboard focus or a tap; three profiles load in one Studio card with a
horizontal switcher; the `Sample scenario` list opens; the confirmed export panel starts in its empty
state on a clean database.

### Step 1 — Problem (30 seconds)

Talking point: accounts payable reads three documents per billing set — a bill, a tax invoice and a
purchase order — and compares numbers, items, quantities, totals, tax headers and signatures by
hand. The agent reads the documents, runs the profile's rules and explains every result, but it
never approves anything. A person still decides.

### Step 2 — Profile Studio and three-slot PDF intake (60 seconds)

1. Click **Profile Studio** in the top main menu, beside **Document inspection** and **Exports**,
   to open `/profiles`.
2. Choose a profile in the single Studio card's horizontal switcher: `Sample Invoice versus Purchase
   Order`, `Sample Equipment Return`, `Sample Material Request`.
3. Move between the five sub-menus and point at what each holds: `General & Fields` for the
   metadata and fields, `Rules & Focus` for the rule list and focus toggles, `Warnings & API` for
   warning conditions and integration endpoints, `Schema & Status Guide` for the read-only
   schema preview, the `Available profiles` summary and the `Status key`, and `AI Rule Assistant`
   for the prompt-to-profile generator, the audit-learning panel and the item-alias editor. Point at
   one `ⓘ` icon and open it with hover, then with keyboard focus, to show that the explanation is
   available without adding a paragraph to the page. State
   that a profile is a JSON document edited here or through `PUT /api/profiles/{profile_id}`, and
   that every save is validated before it replaces the stored profile.
4. On `Rules & Focus`, toggle one rule off and on again, and point at the boolean signature
   controls: `invoice.is_tax_invoice`, `purchase_order.approver_signed` and `billing_note.signed`.
   A disabled focus check disappears from the printed checklist on the next inspection.
5. On `Warnings & API`, read the two optional paths: `lookup_api`
   (`/api/mock-etl/purchase-orders`, the Mock PO ETL) and `export_endpoint`
   (`/api/exports/confirmed.json`, the confirmed feed).
6. Switch the header toggle from `EN` to `TH` and back: every title, helper text, status word and
   error message stays in the chosen language, with the Thai vowels and tone marks legible.
7. Click **Document inspection** in the top main menu to return to `/`; the workspace opens on the
   `Document intake` sub-menu.
8. Choose the profile `Sample Invoice versus Purchase Order`. The intake shows three document slots:
   `Billing note — Bill (optional)`, `Tax invoice — Inv` and `Purchase order — PO`, plus the
   `Purchase order source` choice between `Upload PO document` and `Look up PO from Mock ETL`.

Talking point: the top main menu separates `Document inspection`, `Exports` and `Profile Studio`,
and each page carries its own horizontal sub-menus. The same intake accepts a two-document
invoice/PO set or a full three-document billing set, as PDF or PNG, and the PO can come from a file
or from the Mock PO ETL lookup. Nothing is uploaded to a third party in mock mode.

### Step 3 — Stage 1 OCR and Stage 2 reasoning on the normal set (90 seconds)

1. On the `Document intake` sub-menu, in `Sample scenario`, choose
   `3-doc billing set 1 (clean tax invoice and signed PO)`.
2. Click **Load 3-doc demo PDF set**. Three PDF previews appear in the Bill, Inv and PO slots.
3. Click **Run inspection**.
4. When the run finishes the workspace moves automatically to the `Review & Confirm` sub-menu and
   opens the `Summary & Confirm` sub-view, and its tab shows the `10/10` ratio. In the
   `Inspection review` card, read the summary: `AI result` is
   `READY_TO_APPROVE`, `Processing node` shows the mock provider, `Latency` shows the measured
   seconds, and `Checks passing` shows `10 of 10`.
5. Scroll the checklist table and read one row aloud: rule name, document value, reference value,
   status and reason.

Talking point: Stage 1 turns each page into text and field candidates; Stage 2 interprets the values
and matches meaning across documents. The result is a checklist a reviewer can audit, not a black
box score. The same run is readable in `TH` or `EN`, and `GET /api/runtime` shows the active
`Preset A`, `Preset B` or `Preset C` topology (mock defaults, a local model, or a cloud key) as
described in [README.th.md](README.th.md).

### Step 4 — The challenging billing set (90 seconds)

1. Change `Sample scenario` to
   `3-doc billing set 3 (unsigned PO and missing tax header)`.
2. Click **Load 3-doc demo PDF set**, then **Run inspection**.
3. Read the summary: `AI result` is `NEEDS_REVIEW` and `Checks passing` shows `7 of 10`.
4. Open the checklist and find `Tax invoice header check`, `Billing note signature check` and
   `PO approver signature check`; all three are amber `WARNING` with a written reason.

Talking point: the agent did not guess or auto-correct. A missing tax header and an unsigned
purchase order are surfaced as review work, and the overall status stops at `NEEDS_REVIEW`. Each
signature row also has a boolean control (`True` / `False`) in the review panel, so a reviewer can
record the value they see instead of typing raw JSON.

### Step 5 — The 409 guard, a dot-path edit, recheck and confirmation (120 seconds)

Stay on the `Review & Confirm` sub-menu of `/`, in its `Summary & Confirm` sub-view.

1. In `Reviewer`, type `Sample Reviewer`.
2. In `Reason for confirmation`, type `Checked every value against the document`.
3. Press **Review invoice match** while the three warnings are still open. The red
   `Confirmation blocked` panel appears with the server's `409 Conflict` message.
4. Open the `Fields & Edit` sub-view. In `Edit one field`, choose `invoice.is_tax_invoice`, set
   `New value` to `true`, enter a reason such as `Tax header present on the invoice`, then press
   **Save field edit**.
5. Repeat for `purchase_order.approver_signed` with the value `true` and a reason such as
   `Signature visible on the PO`.
6. Repeat for `billing_note.signed` with the value `true` and a reason such as
   `Signature visible on the billing note`.
7. Press **Recheck checklist**. The checklist recalculates, the counts become `10 of 10`, and the
   status becomes `READY_TO_APPROVE`.
8. Return to `Summary & Confirm` and press **Review invoice match** again with the same actor and
   reason. The record becomes `CONFIRMED`, the notice says it is ready for the confirmed-only
   export, and **Open Exports** leads to `/exports`.

Talking point: the edit is a dot-path into nested billing data, so a presenter can correct one
value without replacing the whole record. The original AI value stays visible beside the current
value, and all three edits are in the audit trail. The 409 is the human-in-the-loop guarantee in
action: the system refused to let the presenter confirm an unresolved record, including on the
presenter's own first click.

### Step 6 — Append-only audit trail and confirmed-only exports (60 seconds)

1. Still on `Review & Confirm`, open `Fields & Edit` and scroll to `Audit trail`, then press
   **Append-only history**. Read the ordered events: two `Field edited`, one `Checklist rechecked`,
   one `Decision recorded`, each with actor and time.
2. Switch to the `Recent History` sub-menu. The bounded list shows the staged and confirmed records
   from this session with their status, passing-check count and update time, and `Open` restores one
   of them to `Review & Confirm` without re-uploading a document.
3. Click **Exports** in the top main menu to open `/exports`. The `CSV Table` sub-menu shows the
   confirmed-only preview, and the chip shows the row count.
4. Press **Download confirmed.csv**. Open the file and show that only `CONFIRMED` rows are present.
5. Switch to the `JSON API Feed` sub-menu. Press **Preview confirmed.json API payload** and then
   **Download confirmed.json**. The feed carries the same confirmed records with their ids, values,
   decision time and confirmation actor; the row count matches the CSV table.

Talking point: every edit, recheck and decision is appended, never overwritten, and both exports are
generated on request from confirmed rows only. A record still under review never leaves the system.
The `Recent History` sub-menu makes a reloaded record reachable without a new upload, and the top
main menu keeps inspection, exports and profile editing on separate routes.

### Step 7 — Provider outage, offline fallback and the 3-node roadmap (60 seconds)

1. Point at the header badges: `MOCK` is the deterministic default, and `Backend Online` comes from
   the `/health` probe.
2. Explain the live path: setting `INSPECTION_PROVIDER_MODE=live` with `OCR_API_BASE` and
   `LLM_API_BASE` points the same services at OpenAI-compatible endpoints, and `/api/runtime` shows
   which endpoints are configured. The same page names the active runtime preset: `Preset A` (mock
   defaults), `Preset B` (one local model serving both stages) or `Preset C` (cloud OCR and reasoning
   keys), with the setup steps in [README.th.md](README.th.md).
3. Explain the outage behavior: a failed or timed-out OCR call stages the inspection as
   `NEEDS_REVIEW` with an `ocr_provider_status` warning and a reason; a failed reasoning call falls
   back to the deterministic rule checks. A timeout never corrupts a record.
4. Explain the offline case: if the backend is unreachable, the header turns to `Offline` with a
   **Retry** button while the upload form stays usable.
5. Close on the roadmap: the same three-node shape scales to a presentation node, an application
   node, and separate Vision OCR and reasoning nodes behind OpenAI-compatible gateways. The public
   build proves the contract with mock providers; the private production build swaps the endpoints
   without changing the human-in-the-loop flow.

---

## 2b. Agentic Layer (inside Steps 2, 3 and 5)

The same seven steps carry the agentic layer; no extra step is needed on Demo Day. The layer has
three pillars, and each pillar appears inside those steps.

**Pillar 1 — Cross-Document Root-Cause Analyst + Auto-Draft Vendor Email.**

1. **Smart Agent Dropzone** — on `Document intake`, drop one to five unlabelled PDF or PNG files
   into the dropzone. The page calls `POST /api/agent/triage`, shows the classified roles and the
   detected profile, and moves to `Review & Confirm` with the staged record.
2. **Agent Step Trace** — on `Review & Confirm`, open the `AI Memo & Copilot` sub-view and the
   agent insights panel. The trace lists the
   ordered `agent_steps`: classify, PO or contract lookup, duplicate-history scan, line-math check,
   `investigate_root_causes_tool`, policy checks and memo synthesis, each with its tool name and a
   one-line result.
3. **Contextual `anomalies`** — the same panel lists what those tools found beyond the fixed
   checklist, such as `duplicate_document_history`, `line_math_discrepancy`, `unsigned_document`,
   `cross_doc_root_cause` and `chronological_order_violation`. On `freight_note_mismatch` the
   `cross_doc_root_cause` anomaly traces the `450.00` THB difference to the freight note and carries
   a concrete `remediation`.
4. **Vendor memo drafting** — press **Draft vendor memo** to call
   `POST /api/inspections/{id}/draft-memo`; the panel shows the subject, the body and the
   recommended action in `TH` or `EN`, and `Copy email` puts the subject and body on the clipboard.
   The memo is never sent by the system.

**Pillar 2 — AI Rule Assistant: Prompt-to-Profile Generator + Learn from Past Corrections.**

5. **Prompt-to-Profile Generator** — in `Profile Studio`, `AI Rule Assistant`, type a plain-language
   rule such as "Travel and toll receipts must be attached; reject weekend dates and cap the total at
   2,000 THB" and press **Generate draft with AI**. The page calls `POST
   /api/profiles/{profile_id}/synthesize`, shows the changed fields and the new `ai_policies`, and
   keeps the draft in memory until a person presses `Save profile`.
6. **Learn from Past Corrections** — on the same tab press **Learn from audit trail**. `GET
   /api/profiles/{profile_id}/learn-corrections` mines the repeated `field_edited` events, shows an
   `item_alias` suggestion and lets a person apply it; the alias then appears in the
   `Item aliases` editor under `Rules & Focus`.

**Pillar 3 — Chronological Anomaly Reasoning + 3-Line Executive Risk Brief.**

7. **Chronological anomaly** — stage the `backdated_invoice` demo: its invoice date `2026-11-05`
   precedes its purchase-order date `2026-11-12`, so a `chronological_order_violation` anomaly appears
   even though the four fixed checks pass.
8. **Risk level and 3-line brief** — the `Inspection review` summary shows `Risk level` (`HIGH` for
   both new demos), and the agent panel shows exactly three `executive_brief_lines`: the risk,
   `Primary finding` and the approver's next action. Neither the badge nor the brief can confirm or
   export anything.
9. **Natural-language `ai_policies`** — under `Rules & Focus`, add a statement such as "Every invoice
   must carry the tax invoice header". Each statement becomes an `ai_policy_<n>` checklist item that
   can pass, warn or fail; a failing policy blocks confirmation with `409`.
10. **Agent Copilot** — type a question in the Copilot box to call
    `POST /api/inspections/{id}/copilot`; the answer cites the stored values, the failing checks and
    the tool findings, and suggests follow-up questions.

Talking point: the agent layer removes the manual classification and investigation work, but it
cannot confirm, export or overwrite a record. Every tool finding, policy decision, memo and answer
is visible in the trace and appended to the audit trail for the reviewer.

---

## 3. Reproducible Evaluation Results (`matched 22/22`)

The benchmark drives three work modes and eight agentic flows through the real HTTP routes with
`TestClient`, against a temporary database, and asserts match, CSV and JSON membership and the
confirmation guard. The two Thai-first cases prove the same Agentic flows in `locale="th"`. The
table below is the exact Markdown produced by `format_evaluation_markdown()` in a fresh run on
2026-11-28.

| Test ID | Mode | Scenario | Expected HTTP | Actual HTTP | Expected status | Actual status | Checks matched | Latency (s) | In CSV |
|---|---|---|---|---|---|---|---|---|---|
| EVAL-BILL-01 | IMAGE_VS_IMAGE | synthetic_set_1 | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 10/10 | 0.8971 | yes |
| EVAL-BILL-02 | IMAGE_VS_IMAGE | synthetic_set_2 | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 10/10 | 0.3638 | no |
| EVAL-BILL-03 | IMAGE_VS_IMAGE | synthetic_set_3 | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 10/10 | 0.9464 | yes |
| EVAL-BILL-04 | IMAGE_VS_IMAGE | mismatch | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 4/4 | 0.1153 | no |
| EVAL-BILL-05 | IMAGE_VS_IMAGE | po_etl_lookup | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 10/10 | 0.5391 | yes |
| EVAL-BILL-06 | IMAGE_VS_IMAGE | po_etl_not_found | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 1/1 | 0.4662 | no |
| EVAL-API-01 | IMAGE_VS_API | matching | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 2/2 | 0.3045 | yes |
| EVAL-API-02 | IMAGE_VS_API | quantity_mismatch | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 2/2 | 0.1442 | no |
| EVAL-API-03 | IMAGE_VS_API | unavailable_reference | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 2/2 | 0.1125 | no |
| EVAL-REC-01 | IMAGE_TO_RECORD | default_sample | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 6/6 | 0.2844 | yes |
| EVAL-REC-02 | IMAGE_TO_RECORD | missing_field | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 6/6 | 0.4502 | yes |
| EVAL-ERR-01 | IMAGE_TO_RECORD | corrupt_pdf | 400 | 400 | n/a | n/a | 0/0 | 0.0967 | no |
| EVAL-AGT-01 | AGENT_TRIAGE | auto_billing_2doc_po_lookup | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 10/10 | 0.5236 | yes |
| EVAL-AGT-02 | AGENT_POLICY | custom_ai_policy_violation | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 2/2 | 0.1985 | no |
| EVAL-AGT-03 | AGENT_ANOMALY | duplicate_history_and_memo | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 10/10 | 0.6228 | no |
| EVAL-AGT-04 | AGENT_COPILOT | copilot_qa_roundtrip | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 6/6 | 0.333 | yes |
| EVAL-AGT-05 | AGENT_ROOT_CAUSE | freight_note_mismatch | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 2/2 | 0.2485 | no |
| EVAL-AGT-06 | AGENT_CHRONO | backdated_invoice | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 1/1 | 0.1458 | no |
| EVAL-AGT-07 | AGENT_SYNTHESIS | prompt_to_profile_generator | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 3/3 | 0.2163 | no |
| EVAL-AGT-08 | AGENT_LEARN | learn_from_audit_corrections | 200 | 200 | READY_TO_APPROVE | READY_TO_APPROVE | 4/4 | 0.5186 | yes |
| EVAL-AGT-09 | AGENT_ROOT_CAUSE | thai_freight_root_cause_and_memo | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 2/2 | 0.3047 | no |
| EVAL-AGT-10 | AGENT_SYNTHESIS | thai_prompt_to_profile_generator | 200 | 200 | NEEDS_REVIEW | NEEDS_REVIEW | 3/3 | 0.2234 | no |

`matched 22/22`; confirmed CSV rows `9`; unconfirmed CSV rows `0`. The same run reported `9`
confirmed JSON records and `0` unconfirmed JSON records, so `GET /api/exports/confirmed.json` matches
the CSV export row for row (`confirmed_json_rows == confirmed_csv_rows == 9`).

**How to reproduce the table.** From the repository root:

```bash
backend\.venv\Scripts\python.exe -c "from backend.app.services.evaluation import run_phase3_evaluation, format_evaluation_markdown; print(format_evaluation_markdown(run_phase3_evaluation()))"
```

**How to reproduce the pass/fail assertion.**

```bash
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests/test_phase3_evaluation.py -q
```

**Verification method.** The suite reads the same 22 cases from
`backend/data/fixtures/phase3_eval_cases.json`, runs each through the real route, and compares the
HTTP status, the overall status, every expected checklist status, the follow-up guard behavior and
the CSV and JSON membership. Latency is measured per case with `time.perf_counter()` and is expected
to change between runs; it is reported as measured, not as a target. The row-by-row meaning:

- `EVAL-BILL-01`, `EVAL-BILL-05`, `EVAL-API-01` and `EVAL-REC-01` prove the happy path from upload
  to `READY_TO_APPROVE` and into the confirmed exports. `EVAL-BILL-05` reaches it with no
  purchase-order file at all: the clean PO record comes from the Mock PO ETL lookup.
- `EVAL-BILL-02`, `EVAL-BILL-03`, `EVAL-BILL-04`, `EVAL-BILL-06`, `EVAL-API-02`, `EVAL-API-03` and
  `EVAL-REC-02` prove that warnings and mismatches stay at `NEEDS_REVIEW` and out of the export
  unless a person confirms them. `EVAL-BILL-06` is the unknown-PO case: the lookup warning blocks
  the record from both exports.
- `EVAL-BILL-03` and `EVAL-REC-02` also prove the `409 Conflict` guard, the edit, the recheck and
  the confirmation that follows.
- `EVAL-ERR-01` proves a corrupt PDF returns `400` and stages no record.
- `EVAL-AGT-01` posts two unlabelled PDFs to `POST /api/agent/triage`; the Smart Agent layer detects
  `IMAGE_VS_IMAGE`, fetches the missing purchase order from the Mock PO ETL lookup, reaches
  `READY_TO_APPROVE` with `10/10` checks, and the confirmed record joins both exports.
- `EVAL-AGT-02` runs a temporary profile copy whose natural-language `ai_policies` require a signed
  tax invoice. On `synthetic_set_2` the tax-invoice policy fails while the signature policy passes,
  the status stays `NEEDS_REVIEW`, and a premature confirmation returns `409`.
- `EVAL-AGT-03` stages a repeated invoice, so the `check_duplicate_history_tool` step and the
  `duplicate_document_history` anomaly appear in the trace, then drafts a vendor memo through
  `POST /api/inspections/{id}/draft-memo` and keeps the record out of the exports.
- `EVAL-AGT-04` stages a material request through `POST /api/agent/triage`, asks
  `POST /api/inspections/{id}/copilot` a question, checks the `agent_copilot` audit event and the
  tool list, then confirms the record, which raises the confirmed export to `9` rows.
- `EVAL-AGT-05` stages the three-document `freight_note_mismatch` set. `investigate_root_causes_tool`
  turns the `total_match` failure into a `cross_doc_root_cause` anomaly that names the `450.00` THB
  freight charge, the risk is `HIGH`, the brief has exactly three lines, and
  `POST /api/inspections/{id}/draft-memo` returns the vendor email body.
- `EVAL-AGT-06` stages the two-document `backdated_invoice` set. All four fixed checks pass, yet the
  `chronological_order_violation` anomaly names `2026-11-05` and `2026-11-12`, the risk is `HIGH` and
  the brief has three lines.
- `EVAL-AGT-07` posts the travel-receipt policy to `POST /api/profiles/IMAGE_TO_RECORD/synthesize`,
  saves the validated `draft_profile` into a temporary profile copy, and inspects a Saturday receipt
  over the 2,000 THB cap. The two synthesized policies fail, the record stays at `NEEDS_REVIEW`, and a
  premature confirmation returns `409`.
- `EVAL-AGT-08` records two identical `field_edited` events, reads `GET
  /api/profiles/IMAGE_VS_IMAGE/learn-corrections` for an `item_alias` suggestion, saves the learned
  `item_aliases` to the temporary profile, stages the abbreviated-item billing set at
  `READY_TO_APPROVE`, and confirms it, raising the confirmed export to `9` rows.
- `EVAL-AGT-09` repeats the freight root-cause flow with `locale="th"`: the three documents are
  staged in Thai, the three-line brief, the `cross_doc_root_cause` anomaly and its remediation, the
  Agent step summaries and every checklist reason carry Thai text, `450.00` appears on brief line
  two, and `draft-memo` plus `copilot` answer in Thai with no `Risk HIGH:` or `Primary finding:`
  English prefix.
- `EVAL-AGT-10` posts a Thai travel, toll, weekend and 2,000 THB instruction with `locale="th"` to
  `POST /api/profiles/IMAGE_TO_RECORD/synthesize`; every synthesized `ai_policies` entry is Thai and
  is saved to a temporary profile copy. A Saturday `2500.00` receipt staged in Thai then fails
  `ai_policy_1` with a Thai reason, stays at `NEEDS_REVIEW`, and a premature confirmation returns
  `409`.

**How to reproduce the JSON parity check.** The same run reads both export routes:

```bash
backend\.venv\Scripts\python.exe -c "from backend.app.services.evaluation import run_phase3_evaluation; s = run_phase3_evaluation(); print(s['confirmed_csv_rows'], s['confirmed_json_rows'], s['unconfirmed_csv_rows'], s['unconfirmed_json_rows'])"
```

---

## 4. Component Boundary Inventory

| Capability | Mock / Demo (this public repository) | Environment Live (this repository, opt-in) | Future Private Repo (separate project) |
|---|---|---|---|
| Document intake | PDF and PNG upload, camera PNG capture, in-browser demo documents, and a `Purchase order source` choice between an uploaded PO and the Mock PO ETL lookup | Same code path, no change | Multi-page PDF handling and batch upload |
| Stage 1 reading | Deterministic mock OCR with fixture-backed values and evidence | `OCR_API_BASE`, `OCR_API_KEY`, `OCR_MODEL` against an OpenAI-compatible Vision endpoint | Managed OCR capacity, retries and provider failover |
| Stage 2 reasoning | Deterministic mock reasoning and rule checks | `LLM_API_BASE`, `LLM_API_KEY`, `LLM_MODEL` against an OpenAI-compatible reasoning endpoint | Model routing, prompt governance and cost controls |
| Profiles | Three JSON profiles, Profile Studio, validated profile API, per-rule focus check toggles and boolean signature controls | Same registry | Company profile library with versioning and approvals |
| Inspection modes | `IMAGE_VS_IMAGE`, `IMAGE_VS_API`, `IMAGE_TO_RECORD` | Same services | Additional modes and company-specific rule packs |
| Reference data | In-repo mock reference fixtures plus the in-repo `mock_po_etl.json` Mock PO ETL lookup selected through `lookup_api` | Same interface, endpoint configured by environment | Live ERP / contract system lookup |
| Review and confirmation | Human edit, recheck, `409` guard, explicit confirm, append-only audit, and a `Recent inspections` switcher that reopens a staged or confirmed record, split across the `Summary & Confirm`, `Fields & Edit` and `AI Memo & Copilot` sub-views | Same flow | RBAC, SSO, per-user identity and four-eyes policy |
| Smart auto-triage | `POST /api/agent/triage` classifies one to five unlabelled documents, routes the bundle and fetches a missing PO from the Mock PO ETL lookup | Same interface, live classification through the reasoning model | Learned routing from real document history |
| Agentic review tools | `agent_steps` trace, contextual `anomalies`, natural-language `ai_policies`, vendor memo drafting and the read-only Agent Copilot | Same flow, optional live model for classification, policies and prose | Larger tool library and company-specific policy packs |
| Export | Confirmed-only CSV and the matching `confirmed.json` feed, both generated on request, with an in-page preview | Same endpoints | Scheduled export and write-back to company systems |
| Presentation language | `TH` / `EN` toggle for every label, status word and error message | Same UI | Per-user locale and translated company vocabulary |
| AI runtime topology | `Preset A` mock defaults, `Preset B` one local model, `Preset C` cloud keys, reported by `/api/runtime` | Same topology switch | Managed model routing and capacity behind the same OpenAI-compatible interface |
| Storage | Local SQLite, temporary database in the benchmark | Same schema | Managed database, retention and backup policy |
| Demo data | Synthetic documents and anonymized sets | Same | Real documents under company data controls |
| Deployment | Local processes on the fixed development ports | Environment-configured endpoints | Private infrastructure and access control |

The boundary is deliberate: the public repository demonstrates the full contract with mock
providers, and the private repository changes endpoints, identity and data sources without changing
the review flow.

---

## 5. Known Prototype Limitations & Mitigations

| Limitation | Effect | Mitigation in this prototype | Path in a production build |
|---|---|---|---|
| Only the first PDF page is normalized to PNG | A multi-page invoice or purchase order loses later pages | Keep each demo document to one page; the synthetic sets and fixtures are single-page by design | Multi-page rendering and page-range selection |
| Long JSON array values on narrow mobile screens | A long items or quantity array is hard to read in the edit and checklist tables | Tables scroll inside their own bounded frame with a sticky header; the layout is verified at 390 px | Structured per-item editor with one row per item |
| Thinking-model latency near the timeout | A slow reasoning model can exceed `PROVIDER_TIMEOUT_SEC` | The inspection falls back to `NEEDS_REVIEW` with a written warning instead of waiting forever | Longer asynchronous job queue with progress states |
| No per-user authentication in the public demo | The reviewer name is typed, not authenticated | Every action records the actor and reason, so the audit trail is still attributable | SSO, RBAC and server-side identity |
| Mock providers return fixture values, not page pixels | The demo proves the contract and the guard, not OCR accuracy | The evaluation asserts the deterministic contract, and the live adapter is exercised through environment configuration | Provider benchmarking and accuracy monitoring |
| In-memory normalization keeps no original file | The uploaded document cannot be re-opened later | This is intentional for a public sample build; only values and events are stored | Encrypted document storage with retention policy |

These limitations are stated on purpose. A demo that hides them invites the wrong question; a
prototype that names them invites the right one.
