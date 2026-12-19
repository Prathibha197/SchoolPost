# School Post

School Post connects to a parent's Gmail with read-only access (`gmail.readonly`), extracts homework, tests, projects, events, and parent actions from configured school senders, sorts what matters for your child by due date, and answers questions with source citations.

## Features

- **Read-only Gmail connection:** Requests only `https://www.googleapis.com/auth/gmail.readonly`, filters strictly to configured school senders, encrypts stored OAuth tokens with Fernet, and supports one-click **Disconnect** (revoking tokens and deleting that parent's stored data).
- **Schema-validated extraction:** Cleans HTML, strips tracking links and newsletter footers, resolves relative dates (e.g. `"Thursday night"`) from the email's sent date or forwarded header date in the school's time zone (`America/Chicago` default), and preserves update history when a newer email overrides an older one.
- **Deterministic priorities & grade filtering:** Computes `Overdue`, `Due soon` (within 3 days), and `Upcoming` strictly in code. Filters to your child's grade and all-grade items, and routes ambiguous dates, unclear grades, or flyer/link-only items to **Needs review**.
- **Calendar, Done & daily reminders:** Mark items Done to remove them from active priority lists, view multi-day events on the calendar, and preview the daily reminder digest.
- **Sourced Q&A chat:** Routes date/list questions to SQLite and policy/instruction questions to vector retrieval (Chroma, with pure-Python SQLite cosine fallback if native extensions are restricted by host policy). Always cites the source email and sent date, and refuses when emails do not contain the answer.

## Tech Stack

- **Frontend:** Next.js 16, React 19, Tailwind CSS v4 (`src/app/(frontend)/`)
- **Backend:** Python 3.12, FastAPI, Pydantic (`backend/`)
- **Database & Retrieval:** SQLite + Chroma (with SQLite vector fallback)
- **LLM & Embeddings:** Gemini API behind a swappable `LLMProvider` interface (`backend/app/llm.py`), plus `MockLLMProvider` for offline testing

## Prerequisites

- **Node.js** `24+` and **pnpm** (`corepack` or `npx pnpm@10`)
- **Python** `3.12+`

## Quick Start (Local Development)

### 1. Backend (FastAPI)

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
copy backend\.env.example backend\.env
```

Edit `backend\.env` as needed:
- Set `SCHOOLPOST_ENCRYPTION_KEY` (generate via `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
- To use live Gemini extraction and Q&A, set `SCHOOLPOST_LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...` (leave `SCHOOLPOST_LLM_PROVIDER=mock` to test offline with sample emails).
- To use live Google Sign-In, set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback` with the `gmail.readonly` scope enabled in Google Cloud Console.

Start the FastAPI server:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

Health check: `http://localhost:8000/health`

### 2. Frontend & PWA (Next.js)

```powershell
npx --yes pnpm@10 install
copy .env.example .env.local
npx next dev --port 3000
```

Open `http://localhost:3000` in your browser. In **Connect Gmail** (or on **Home**), you can either connect a Google account or click **Load sample school mail** to test the full pipeline with made-up sample emails.

### 3. Using as a Phone App (PWA)

School Post includes a Web App Manifest (`/manifest.webmanifest`), app icons (`/icons/icon-192.png`, `/icons/icon-512.png`, `/icons/apple-touch-icon.png`), a service worker (`/sw.js`), and a built-in Next.js backend proxy (`/backend-api/*` → FastAPI on `127.0.0.1:8000`) so phones only need access to port `3000`.

* **On the same Wi-Fi (demo mode):** Open `http://<YOUR-PC-IP>:3000` on your phone browser.
* **For real Google OAuth + PWA install on iOS/Android:** Serve the Next.js port (`3000`) over HTTPS (for example, via a reverse proxy, Cloudflare Tunnel, or hosted deployment), then:
  * **Android Chrome:** Tap **Install School Post app** in **Settings** (or browser menu → **Install app**).
  * **iPhone Safari:** Tap **Share** → **Add to Home Screen**.

### 4. Android App (Capacitor Debug APK) & Cloud Deployment

School Post includes a Capacitor Android wrapper (`android/`, package `app.schoolpost.mobile`) configured via a single build-time variable (`CAPACITOR_SERVER_URL`). See [`DEPLOY.md`](DEPLOY.md) for click-by-click Render + Vercel setup, Cloudflare Quick Tunnel backup, and troubleshooting.

```powershell
# PowerShell (set CAPACITOR_SERVER_URL to your deployed HTTPS frontend URL)
$env:CAPACITOR_SERVER_URL = "https://<your-vercel-app>.vercel.app"
npx cap sync android
Push-Location android
.\gradlew.bat assembleDebug
Pop-Location
# Output: android/app/build/outputs/apk/debug/app-debug.apk
```

> **Reminders on free hosting:** Scheduled daily reminders (`APScheduler`) require an always-on server and **do not fire automatically on the Render free tier while it sleeps**. Use **Settings -> Send test reminder** when active, or host on an always-on plan/machine for unattended daily notifications.

## Running Tests

From the repository root:

```powershell
# Backend tests (cleaner, relative dates, forwarded mail, grade filter, merge history, OAuth, sync idempotency, reminders, chat citations & refusal, clean/error states)
backend\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend TypeScript check & deterministic rule tests
npx tsc --noEmit
node --test "src/app/(frontend)/sample-data.test.ts"
```

## MCP Server (Model Context Protocol)

School Post exposes an official Python MCP server ([backend/app/mcp_server.py](backend/app/mcp_server.py)) over `stdio`. It is permanently scoped to one household from launch args/environment (`--household-id` / `SCHOOLPOST_HOUSEHOLD_ID`) so model tool calls cannot access another household's data.

### Available MCP Tools (Read-Only for Email)

| Tool | Mutates data? | Description |
| :--- | :--- | :--- |
| `list_items(status, grade, due_before)` | No | Lists items (`open`, `done`, or `all`) filtered by grade and optional `YYYY-MM-DD` cutoff. |
| `get_item(id)` | No | Fetches a single school item by ID for the configured household. |
| `mark_done(id)` | Item status only | Marks an item `status="done"`. This is the only mutating tool. |
| `search_emails(query)` | No | Searches cleaned, ~500-token chunked emails using RAG retrieval and returns sources + topic history. |
| `sync_mailbox()` | Syncs inbox/demo | Runs read-only Gmail sync (`gmail.readonly`) if connected, or loads demo school emails when no Gmail account is connected. |

**Email safety guarantee:** There are **no** tools to send, delete, move, or edit emails.

### Connecting Claude Desktop or Antigravity

> **Note:** By default, the MCP server runs against `household-demo` and serves **demo data only** unless you set `SCHOOLPOST_HOUSEHOLD_ID` to a household ID whose Gmail account is connected in `SCHOOLPOST_DB_PATH`.

Add this entry to your MCP client configuration (`claude_desktop_config.json` on Claude Desktop, or MCP server settings in Antigravity), replacing `<PATH_TO_REPO>` with your local folder path:

```json
{
  "mcpServers": {
    "school-post": {
      "command": "<PATH_TO_REPO>\\backend\\.venv\\Scripts\\python.exe",
      "args": [
        "-m",
        "app.mcp_server",
        "--household-id",
        "household-demo"
      ],
      "env": {
        "PYTHONPATH": "<PATH_TO_REPO>\\backend",
        "PYTHONUTF8": "1",
        "SCHOOLPOST_DB_PATH": "<PATH_TO_REPO>\\backend\\data\\schoolpost.db",
        "SCHOOLPOST_CHROMA_PATH": "<PATH_TO_REPO>\\backend\\data\\chroma",
        "SCHOOLPOST_HOUSEHOLD_ID": "household-demo"
      }
    }
  }
}
```

1. Ensure dependencies are installed in `backend\.venv` (`pip install -r backend\requirements.txt`).
2. Restart Claude Desktop or reload MCP servers in Antigravity.
3. Ask e.g. *"Use school-post to check what is due this week and what the Friday dress code is."*

## Privacy & Security Notes

- Never commit `.env`, `.env.*`, OAuth credentials, token files, or SQLite/Chroma databases (all excluded in `.gitignore`).
- Email bodies are treated strictly as untrusted data during extraction and Q&A.
- All records and vector lookups are isolated by `household_id`.
