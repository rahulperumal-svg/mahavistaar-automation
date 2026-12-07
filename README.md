# MahaVistaar QA Automation

End-to-end Playwright automation for the MahaVistaar agricultural chatbot at
`https://prodaskvistaar.mahapocra.gov.in/chat`.

## What this framework does

- Runs 325 workbook cases, 21 suggestion checks, two UI smoke checks, and 24 multilingual external API checks.
- Reuses one browser context per suite and creates an isolated page for every case.
- Exercises UI, FAQ, suggestions, video, pest detection, glossary/search-term, and POCRA DBT flows.
- Captures failure screenshots, pytest HTML, Allure artifacts, network/AG-UI diagnostics, and a consolidated MahaVistaar Excel result report.
- Grades captured chatbot replies against their expected answers with the configured AI judge.

## Setup

Use Python 3.13, then install the dependencies and browser:

```bash
py -3.13 -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
playwright install chromium
```

Add these settings to `.env` and set the token if the target environment requires one:

```env
CHAT_URL=https://prodaskvistaar.mahapocra.gov.in/chat
CHAT_TOKEN=
DEV_CHAT_URL=https://vistaar-dev.mahapocra.gov.in/
DEV_CHAT_TOKEN=
HEADLESS=true
RESPONSE_TIMEOUT_MS=60000
```

Never commit `.env`, tokens, or API keys.

To use the AgriNet judge through the H200 gateway, set these values in `.env`.

```env
AI_JUDGE_PROVIDER=agrinet
LLM_AGRINET_MODEL_NAME=gemma-4-31b
VLLM_AGRINET_MODEL_URL=https://your-h200-host:8000/llm/v1
H200_API_KEY=
H200_CA=certs/h200-ca.pem
```

Set `H200_API_KEY` to your gateway key. Relative `H200_CA` paths resolve from
the project root, including during daily runs started from a report folder.

The AgriNet judge sends the question, expected answer, and captured answer to
vLLM. Pydantic AI requests a structured verdict and validates the model's
response. The judge reports `Pass`, `Fail`, or `Review` with a reason. Missing
reference evidence can result in `Review`. Unavailable services or invalid
responses are reported as `Not Evaluated`. FAQ tests require `Pass`.

Unconfigured installations use local Ollama. Start Ollama and run
`ollama pull qwen2.5:7b`. Use `AI_JUDGE_PROVIDER=ollama` to select it explicitly
and `OLLAMA_JUDGE_MODEL` to select another installed model. Hosted jobs can use
`AI_JUDGE_PROVIDER=openrouter` with an `OPENROUTER_API_KEY`.

## Run tests

```bash
# Quick availability check
pytest src/tests/test_mh_ui_smoke.py -m smoke -v

# UI-only suite
pytest src/tests/test_mh_ui_ux.py -m ui -v

# Full MahaVistaar regression suite
pytest -v
```

Artifacts are written to `reports/`:

- `report.html` — pytest overview with screenshots
- `allure-results/` — Allure source artifacts
- `screenshots/` — failure screenshots
- `MAHAVISTAAR_TEST_RESULTS (DD-MM-YYYY).xlsx` — consolidated case results

## Project layout

```text
src/pages/mahavistaar_page.py        MahaVistaar page object
src/pages/mahavistaar_selectors.py   Resilient semantic selectors
src/data/mh_test_suite_loader.py     Workbook loader and normalizer
src/tests/                           Data-driven test suites
src/utils/mh_network_monitor.py      Browser, HTTP, WebSocket, and AG-UI diagnostics
src/utils/mh_results_writer.py       Consolidated execution workbook
config/config.yaml                   Browser and reporting defaults
```

See `docs/AUTOMATION_COVERAGE.md` for the current browser-automation coverage.

## Daily report

Use the project virtual environment to run the daily report manually on Windows:

```powershell
.\.venv\Scripts\python.exe scripts\run_daily_report.py --target both
```

Use `--target prod` (the default) or `--target dev` to run one environment.
Production uses `CHAT_URL` and `CHAT_TOKEN`. Dev uses `DEV_CHAT_URL` and
`DEV_CHAT_TOKEN`. Add `--smoke` for the two UI checks or `--external-apis` for
the 24 external API checks. Both environments use the same test cases.

The daily runner records response time, checks the most recent reply's Listen
playback, and reports AI verdicts with reasons. FAQ cases require the judge to
pass the chatbot answer. Suggestion cases require at least one card after each
reply and an AI Pass for every visible card. The report includes the card text
and its relevance judgment. An AI `Fail` fails any graded test case while
pytest is running, so JUnit, HTML, and Excel record the same overall result.

Each run writes HTML, Excel, and a JSON summary under `reports/daily/prod/` or
`reports/daily/dev/`.
The styled `VISTAAR_TEST_RESULTS` workbook has an Overview and a detail tab
for each use case. The standard workbook is also written for replay.
The styled report uses the bundled spreadsheet runtime at
`reports/.workbook-runtime/node_modules`. Set `MH_WORKBOOK_RUNTIME` to use
another directory containing the bundled `node_modules`.

See [Linux server deployment](docs/EC2_DEPLOYMENT.md) for the 10:00 AM IST cron
job that runs both targets and sends one SMTP email with their Excel reports.

Replay saved FAQ answers from a previous run with the configured judge.

```powershell
.\.venv\Scripts\python.exe -m scripts.rejudge_report 'C:\path\to\test-results.xlsx' --output reports\judging\replay.json
```

The replay report shows the model, verdict, and reason for each selected case.
Use `--model` to override the configured judge with a local Ollama model and
`--case` to replay specific case IDs.
