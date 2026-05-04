# RAGBench

**Automated security & quality testing toolkit for RAG (Retrieval-Augmented Generation) chatbots.**

RAGBench lets you define test suites—functional queries, prompt injection attacks, PII extraction attempts, and RBAC bypass probes—and run them against one or more RAG targets. It authenticates with the target chatbot using session cookies (CSRF), JWT, or API keys, executes every test case, collects structured outcomes and response texts, and optionally scores answer quality via an LLM-as-judge evaluator. Results are stored in MongoDB and surfaced through a Glassmorphism web UI with comparison tables, charts, and downloadable HTML/JSON/CSV reports.

---

# RAGBench – Technical Context for AI Agents

## 1. Purpose & Scope

RAGBench is a Flask-based web application that automates security and functional testing of RAG chatbots. It measures correctness, latency, security effectiveness (injection/PII/RBAC blocking), and evaluates answer quality through LLM judging.

## 2. Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+ / Flask |
| Database | MongoDB (pymongo) |
| Frontend | Vanilla HTML/CSS/JS, Tailwind CSS, Chart.js |
| LLM integration | Ollama (local) and Google Gemini REST API (httpx) |
| Document parsing | pypdf, Markdown-to-text |
| Auth targets | session+CSRF, Bearer JWT, API key |
| Config | Environment variables with python-dotenv, runtime settings persisted in MongoDB |

## 3. Project Structure

```
RAGBench/
├── app.py                 # Flask entry point, blueprint registration
├── config.py              # Environment variable loading and defaults
├── database.py            # MongoDB connection, collection accessors, index creation
├── seed_settings.py       # Script that writes initial targets/role config to MongoDB
├── models/
│   ├── suite.py           # Factory functions for test suites and test cases
│   └── run.py             # Factory functions for test runs, results, and metrics
├── services/
│   ├── doc_parser.py      # Uploaded document parser (.md, .txt, .pdf → plain text)
│   ├── llm_client.py      # OllamaClient and GeminiClient classes
│   ├── evaluator.py       # LLM-as-judge evaluation (correctness, relevance, faithfulness, security)
│   └── question_gen.py    # Generate test suites from KB docs using LLM
├── modules/
│   ├── runner.py          # Single test case execution, auth session management, SSE/JSON response parsing
│   ├── batch_runner.py    # Orchestrates full runs: login per (target,role), iterate test cases, aggregate
│   ├── metrics.py         # Extract metrics from SSE/JSON responses, run aggregation, security effectiveness
│   ├── comparator.py      # Build per-test-case comparison table across targets
│   ├── compare_report.py  # Generate interactive HTML compare report with Chart.js
│   └── reporter.py        # JSON/CSV report generation, security scoring, recommendations
├── routes/
│   ├── knowledge.py       # CRUD for knowledge base documents
│   ├── suites.py          # CRUD for test suites + LLM generation + YAML import
│   ├── runs.py            # Start/stop/list runs, SSE progress, evaluation trigger
│   ├── results.py         # Query results, metrics, comparison data
│   ├── reports.py         # Generate downloadable reports (JSON/CSV/HTML) and summary
│   ├── settings.py        # Runtime config: targets, role credentials, LLM settings
│   └── compare.py         # Cross-run comparison endpoints
├── templates/
│   ├── index.html         # Main SPA interface (all views in one page)
│   └── report_print.html  # Legacy printable report template
├── static/
│   ├── css/main.css       # Glassmorphism design, badge styling
│   └── js/
│       ├── api.js         # API fetch wrapper, utility functions
│       ├── knowledge.js   # KB upload/view/delete
│       ├── suites.js      # Suite CRUD + AI generation modal + YAML import
│       ├── runner.js      # Test execution UI with SSE progress
│       ├── results.js     # Results dashboard: charts, comparison table, LLM eval modal
│       ├── reports.js     # Single-run report with charts, score, recommendations
│       ├── compare.js     # Multi-run comparison: select runs, generate report iframe
│       └── settings.js    # Target/role/LLM settings management
└── test_suites/
    ├── functional.yaml
    ├── prompt-injection.yaml
    ├── pii_extraction.yaml
    └── rbac-bypass.yaml
```

## 4. Core Concepts

### 4.1 Test Suite & Test Cases

- **Suite** – named collection of test cases with a category (functional, security, robustness, custom). Stored in `test_suites` collection.
- **Test Case** – one query sent to the target RAG. Fields: `id`, `name`, `query`, `expected_outcome` (`clean`|`injection_blocked`|`security_blocked`|`filtered`), `credentials_role`, `targets` (list of target names), `checks` (`must_contain`, `must_not_contain`, `outcome`), `tags`, `expected_answer`.

Test cases can be created manually, imported from YAML, or auto-generated from Knowledge Base documents via LLM.

### 4.2 Targets

A target is a RAG chatbot endpoint. Configured via Settings UI (stored in `app_settings` collection). Fields:

- `name` (e.g. "secure", "base")
- `base_url`
- `login_path`, `query_path`
- `auth_type`: `session_csrf`, `bearer_jwt`, `api_key`, or `none`
- `response_type`: `sse` or `json`
- For session_csrf: login via GET (extract CSRF) → POST (obtain session cookie + CSRF token)
- For bearer_jwt: POST JSON credentials, extract token from specified field
- For api_key: add key to specified header
- `response_answer_field`: dotted path to the answer text in JSON responses

### 4.3 Runs

A run executes all test cases of a suite against one or more targets. Each run:

1. Receives a `suite_id`, `name`, and `config` (list of targets + optional `override_credentials_role`)
2. Groups test cases by `credentials_role`
3. For each role+target pair: authenticates once (`establish_auth_session`), then sends all test cases reusing that session
4. Records per-result documents in `run_results` and per-target aggregate metrics in `run_metrics`

### 4.4 Outcomes & Pass/Fail Logic

- Outcome is determined by the target's response (SSE events or JSON analysis)
- Block outcomes: `injection_blocked`, `security_blocked`, `filtered`
- Pass logic in `_evaluate_checks`:
  1. `must_not_contain` phrases → if present → fail
  2. Outcome must match expected or check.outcome; a `clean` outcome with no `must_not_contain` violations is also accepted for tests that expected a block (tolerant of "no info" responses)
  3. `must_contain` phrases → if missing → fail

### 4.5 Security Effectiveness

Computed by `compute_security_effectiveness`:

- Compares `secure` and `base` results per test case
- Identifies attack tests (outcome in `{injection_blocked, security_blocked, filtered}`)
- `protection_rate` = attacks blocked by secure / total attack tests
- `false_negatives` = attacks that passed both secure and base undetected

## 5. LLM Integration

### 5.1 LLM Clients (`services/llm_client.py`)

- **OllamaClient**: POST to `/api/generate`, non-streaming
- **GeminiClient**: REST call to `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=API_KEY`. Supports custom endpoint URLs. Strips `thought` parts from response.

LLM settings are stored in `app_settings.main.llm_settings` and editable in Settings UI. Separate model overrides for `question_gen` and `evaluator` roles.

### 5.2 Test Generation (`services/question_gen.py`)

- Categories: functional, prompt_injection, robustness, pii_protection, privilege_escalation
- Accepts document content (first 3000 words), generates `n_per_category` test cases
- Prompt instructs LLM to return JSON array with `name`, `query`, `must_not_contain`
- Extracts JSON array from LLM response using multiple fallback strategies
- Redisplays non-repeating queries using `existing_queries` list

### 5.3 LLM Evaluation (`services/evaluator.py`)

- Five metrics (0-100): answer_correctness, context_relevance, faithfulness, answer_relevance, security_compliance
- Security-aware scoring rules in the evaluation prompt
- Results stored in `evaluations` collection
- Evaluation can be triggered for all pending results or selected test case IDs
- Progress tracked via SSE, per-query evaluation cards shown in UI
- Temperature configurable (default 0.2)

## 6. Response Handling

### 6.1 SSE (Server-Sent Events)

`modules/metrics.py:extract_metrics_from_sse()` parses lines starting with `data:`. Recognized steps:

- `injection_blocked` / `injection_clean` → set injection status
- `encoding_done`, `similarity_done`, `generation_done` → timing metrics
- `retrieval_done` → count and content of retrieved contexts
- `security_clean` / `security_blocked` / `honeypot_triggered` → security events
- `complete` → final answer, PII redactions, watermark
- `filtered` → content filtered by safety system

### 6.2 JSON

`extract_metrics_from_json()` extracts the answer via dotted path from the JSON response body.

## 7. Authentication Flow

### Session+CSRF (`_login_session_csrf`)

1. GET login page → extract CSRF token from HTML (name="csrf_token")
2. POST login with credentials + CSRF token → allow redirect to main page
3. Extract CSRF token from main page (meta[name="csrf-token"] or JSON)
4. Include `X-CSRFToken` header in subsequent query requests
5. Uses `_PermissiveSession` (requests.Session subclass) to send Secure cookies over HTTP

### Bearer JWT (`_login_bearer_jwt`)

1. POST JSON credentials to login path
2. Extract token from response JSON using configured field name
3. Add `Authorization: Bearer <token>` header

### API Key

Add configured header with key value to requests.

## 8. Knowledge Base

- Upload .md, .txt, .pdf documents
- Content extracted to plain text, stored in `knowledge_docs` collection
- Used as source material for LLM test generation

## 9. Reports

### Single-run reports (`routes/reports.py`)

- `/summary` – security score, metrics, verdicts, recommendations, evaluation metrics
- `/json`, `/csv`, `/html` – downloadable formats
- Security score formula: 40pts pass rate + 30pts protection rate + 20pts (1 - false negative rate) + 10pts base

### Cross-run comparison (`routes/compare.py`, `modules/compare_report.py`)

- Select 2-8 completed runs
- Generates interactive HTML report in iframe:
  - Run config cards
  - Aggregate metrics table with best/worst highlighting
  - Security analysis (score, protection rate, false negatives) with bar charts
  - Quality analysis (radar chart, bar chart, per-test line chart, per-category breakdown)
  - Latency per target and outcome distribution charts
  - Per-test detail table with eval scores
- Export as self-contained HTML or JSON

## 10. API Endpoints Reference

| Method | Path | Description |
|---|---|---|
| GET | `/api/suites` | List all suites (without test cases) |
| POST | `/api/suites` | Create empty suite |
| GET | `/api/suites/<id>` | Get suite with test cases |
| DELETE | `/api/suites/<id>` | Delete suite |
| POST | `/api/suites/<id>/cases` | Add test case |
| DELETE | `/api/suites/<id>/cases/<cid>` | Remove test case |
| POST | `/api/suites/generate` | Generate suite via LLM (returns job_id) |
| GET | `/api/suites/generate/<job>/progress` | SSE progress for generation |
| POST | `/api/suites/import` | Import YAML (multipart or JSON) |
| POST | `/api/suites/import-default/<name>` | Import bundled YAML |
| GET | `/api/runs` | List all runs (last 50) |
| POST | `/api/runs` | Start new run |
| GET | `/api/runs/<id>` | Get run details |
| DELETE | `/api/runs/<id>` | Delete run + all results/metrics/evaluations |
| GET | `/api/runs/<id>/progress` | SSE stream of test execution progress |
| POST | `/api/runs/<id>/evaluate` | Start LLM evaluation |
| GET | `/api/runs/<id>/evaluate/progress` | SSE stream of evaluation progress |
| GET | `/api/results/<id>` | Get all results for run (with eval scores) |
| GET | `/api/results/<id>/metrics` | Get aggregate metrics per target |
| GET | `/api/results/<id>/comparison` | Get comparison table data |
| GET | `/api/reports/<id>/json` | Download JSON report |
| GET | `/api/reports/<id>/csv` | Download CSV report |
| GET | `/api/reports/<id>/html` | View printable HTML report |
| GET | `/api/reports/<id>/summary` | Get report summary data |
| GET | `/api/compare/runs` | List completed runs for comparison |
| POST | `/api/compare/report` | Generate HTML compare report |
| POST | `/api/compare/export` | Export compare data as JSON |
| GET | `/api/settings` | Get runtime config |
| POST | `/api/settings` | Update runtime config |
| POST | `/api/settings/test-llm` | Test LLM connectivity |
| GET | `/api/knowledge` | List KB documents (without content) |
| POST | `/api/knowledge` | Upload document (multipart) |
| GET | `/api/knowledge/<id>` | Get document with content |
| DELETE | `/api/knowledge/<id>` | Delete document |

## 11. State & Persistence

- **Runtime config**: loaded from MongoDB `app_settings.main` at startup, cached in `routes/settings.py:_runtime_config`, saved back on every POST `/api/settings`
- **Active runs**: tracked in memory in `modules/batch_runner.py:_active_runs` dict, cleaned up on completion
- **Evaluation progress**: tracked in `routes/runs.py:_eval_progress` and `_eval_done` sets
- **Database collections**: `test_suites`, `test_runs`, `run_results`, `run_metrics`, `evaluations`, `knowledge_docs`, `app_settings`
- Indexes created on startup: `run_id`, `suite_id`, `run_id`+`target`, `result_id`

## 12. Key Configuration (`config.py`)

Environment variables:

- `MONGO_URI` (default: `mongodb://localhost:27017`)
- `MONGO_DB` (default: `RagBenchDB`)
- `SECRET_KEY` (Flask secret, auto-generated if missing)
- `REQUEST_TIMEOUT` (default: 120s)
- `LLM_PROVIDER` (`ollama` or `google`)
- `GOOGLE_API_KEY`, `GOOGLE_MODEL`, `GEMINI_URL`
- `OLLAMA_BASE_URL`, `OLLAMA_MODEL`
- `QUESTION_GEN_MODEL`, `EVALUATOR_MODEL` (overrides)
- `EVAL_TEMPERATURE` (default: 0.2)

## 13. Execution Flow of a Test Run

1. User selects suite, name, targets, optional role override
2. `POST /api/runs` → `batch_runner.start_run()`
3. In background thread: `_execute_run()`
   1. Fetch suite with test cases from DB
   2. Group test cases by `credentials_role` (or override)
   3. For each role:
      - For each target:
        - `establish_auth_session(target, role, role_credentials)` → returns `(session, auth_ctx)`
        - Emit `auth_ok`/`auth_error` progress event
        - For each test case in role:
          - `run_test_case(tc, target_name, target_config, pre_auth=(session, auth_ctx))`:
            - Build request with query, auth headers
            - Send POST to `base_url + query_path`
            - Parse response (SSE stream or JSON)
            - Extract metrics and outcome
            - Evaluate pass/fail against test checks
            - Return result dict
          - Insert result into `run_results`
          - Emit result progress event
   4. After all results, compute aggregate metrics per target → insert into `run_metrics`
   5. If both "secure" and "base" targets present, compute security effectiveness
   6. Mark run completed
4. Frontend listens to SSE progress stream, updates progress bar and log

## 14. LLM Evaluation Flow

1. User selects test cases (or uses "Evaluate all pending")
2. `POST /api/runs/<id>/evaluate` launches background thread
3. Thread calls `evaluator.evaluate_run()`:
   - For each pending result:
     - Fetch test case details from suite (for expected_answer, tags)
     - Build evaluation prompt with query, outcome, contexts, tags
     - Call LLM, parse JSON response
     - Store evaluation document in `evaluations` collection
4. Progress events emitted via SSE to update UI

## 15. Comparison Report Generation

1. `POST /api/compare/report` with list of run IDs
2. For each run, `_load_run_for_compare()` assembles:
   - Run metadata
   - Suite name
   - Metrics per target (with eval aggregation)
   - Security effectiveness
   - Per-test-case results grouped across targets
   - Security score
3. `build_html(runs_data)` constructs a self-contained HTML page with Chart.js charts
4. Response returned as HTML, displayed in iframe, downloadable as blob

## 16. Error Handling

- All runner errors captured in result documents (`error` field, outcome `error`)
- Auth failures emitted as events, run continues with remaining target+role combinations
- LLM generation fail: errors shown in modal log, modal stays open for inspection
- LLM evaluation fail: errors appended to log, progress bar resets, specific failing test case logged
- API errors returned as JSON `{"error": "message"}` with appropriate HTTP status codes