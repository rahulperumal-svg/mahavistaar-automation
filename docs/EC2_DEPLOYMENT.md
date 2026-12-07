# MahaVistaar EC2 Deployment

Run the same MahaVistaar test suite against Dev and Prod from a Linux server.

## Install

```bash
git clone <repository-url> ~/mahavistaar-automation
cd ~/mahavistaar-automation
python3.13 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
playwright install --with-deps chromium
mkdir -p reports logs
cp -n .env.ec2.example .env
chmod 600 .env
```

Configure the two targets, the H200 judge, and the server's SMTP sender in `.env`.

```env
CHAT_URL=https://prodaskvistaar.mahapocra.gov.in/chat
CHAT_TOKEN=
DEV_CHAT_URL=https://vistaar-dev.mahapocra.gov.in/
DEV_CHAT_TOKEN=
AI_JUDGE_PROVIDER=agrinet
LLM_AGRINET_MODEL_NAME=gemma-4-31b
VLLM_AGRINET_MODEL_URL=https://your-h200-host:8000/llm/v1
H200_API_KEY=
H200_CA=certs/h200-ca.pem
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASS=
EMAIL_FROM=
EMAIL_TO=
```

Set `EMAIL_TO` to a comma-separated list or a team distribution address.
`EMAIL_FROM` defaults to `SMTP_USER`. The server needs access to both chatbot
URLs, the H200 gateway, and the SMTP relay. Keep credentials in the server's
secret store or local `.env`. Set `MH_WORKBOOK_RUNTIME` to a Linux workbook
runtime for the styled dashboard. The standard Excel report includes
per-case results, AI verdicts, TTS, and service or video evidence.

## Run manually

```bash
cd ~/mahavistaar-automation
bash scripts/cron-daily-report.sh
```

The wrapper runs both targets, writes separate reports under
`reports/daily/dev/` and `reports/daily/prod/`, and sends one email with the
two current Excel workbooks and pass/fail totals. Failed tests still produce
reports and email. If an environment's workbook is unavailable, the email
identifies it and the runner returns a nonzero status.

## Schedule with cron

Use the account that owns the project checkout and its Python installation.
Run at **10:00 AM IST**. On a UTC server, add this entry with `crontab -e`.

```cron
30 4 * * * /bin/bash /home/ubuntu/mahavistaar-automation/scripts/cron-daily-report.sh >> /home/ubuntu/mahavistaar-automation/logs/cron-daily-report.log 2>&1
```

On a server whose cron timezone is already Asia/Kolkata, use
`0 10 * * *` with the same command. Set the path to the server's checkout and
replace any older MahaVistaar cron entry for the same daily run. The wrapper
uses `flock` to prevent overlapping scheduled runs.
