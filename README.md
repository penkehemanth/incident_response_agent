# IncidentIQ Real — Live Website, API & Log Operations Agent

This standalone project runs independently from the synthetic hackathon demo in the parent directory. It monitors **real HTTP websites/APIs** and **local log files**, diagnoses failures using **Hindsight** (`incidentiq-real` bank) + **Groq** (`openai/gpt-oss-120b`), executes **human-approved, allowlisted real remediation actions**, and verifies recovery with **live HTTP probes**.

## Ports & Isolation
- **Sample Live Target Service:** `http://127.0.0.1:9001` (`sample_target_app/app.py`, writes real logs to `logs/target_service.log`)
- **IncidentIQ Real Backend:** `http://127.0.0.1:8010` (`backend/main.py`)
- **IncidentIQ Real Dashboard:** `http://localhost:5174` (`frontend/`)
- **SQLite Database:** `data/incidentiq_real.db`
- **Hindsight Bank:** `incidentiq-real` (separate from the demo's `incidentiq-ops` bank)

## Quick Start (Three Terminals from `incidentiq-real/`)

1. **Terminal 1 — Start the Sample Live Target Service (Port 9001):**
   ```powershell
   python -m uvicorn sample_target_app.app:app --host 127.0.0.1 --port 9001
   ```
2. **Terminal 2 — Start IncidentIQ Real Backend (Port 8010):**
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8010
   ```
3. **Terminal 3 — Start React + Vite Dashboard (Port 5174):**
   ```powershell
   cd frontend
   npm run dev
   ```

Open **<http://localhost:5174>**.

## Security Guardrails
- **Human Gate:** Unapproved actions return HTTP `403` (`UNAUTHORIZED_EXECUTION_BLOCKED`).
- **Host Allowlist:** Webhook actions only reach hosts listed in `ALLOWLISTED_WEBHOOK_HOSTS` (default `127.0.0.1,localhost`).
- **Log Directory Allowlist:** Watched/rotated logs must live inside `ALLOWED_LOG_DIRS` (default `./logs`).
- **Secret & Injection Scrubbing:** Log secrets and prompt injections are sanitized before Groq or Hindsight calls.
