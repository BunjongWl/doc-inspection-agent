# doc-inspection-agent

A configurable document inspection agent that reads documents, checks them against per-profile
rules, and hands the result to a human for review and confirmation.

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

## About

`doc-inspection-agent` is a document inspection assistant built as a "Mini AI Agent Engineering"
final project. It separates document reading, rule-based analysis, and human confirmation, and
supports three work modes:

| Mode | Input | What it does |
|---|---|---|
| `IMAGE_VS_IMAGE` | two document images (invoice vs PO) | reads and compares PO numbers, items, quantities and totals |
| `IMAGE_VS_API` | a document image + a reference id | fetches reference data from an API and compares it |
| `IMAGE_TO_RECORD` | a filled form image | extracts fields into records for human review and CSV export |

The LLM interprets unstructured data and matches meaning, but only items a person confirms are
recorded or exported — the AI never approves anything by itself. The public version uses sample
data and mock services only.

## Features

- Profile-based inspection rules (3 sample profiles)
- OCR reading of Thai text and tables
- LLM interpretation and matching, with a reason for each result
- `PASS` / `FAIL` / `WARNING` checklist per field, with human review, edit and confirm
- Audit log of every decision and edit
- CSV export of confirmed records only

## Prerequisites

- **Frontend** — Next.js + Tailwind CSS
- **Backend** — FastAPI (Python), Pydantic, SQLite
- **OCR** — Typhoon OCR (via an OCR worker API)
- **Reasoning** — Qwen (remote), Gemma 4 (offline failover)
- **Connectivity** — Tailscale mesh

## Getting started

<!-- TODO: install + run steps (clone, install dependencies, configure .env from .env.example, run) -->

## Roadmap

- Development & Build Sprint — 12 Dec 2026
- Integration, Evaluation & Polish — 13–18 Dec 2026
- Demo Day & Portfolio Packaging — 19 Dec 2026

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This project is licensed under the [MIT License](LICENSE).
