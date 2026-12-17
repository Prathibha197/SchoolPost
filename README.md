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

## Running Tests

From the repository root:

```powershell
# Backend tests (cleaner, relative dates, forwarded mail, grade filter, merge history, OAuth, sync idempotency, reminders, chat citations & refusal, clean/error states)
backend\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend TypeScript check & deterministic rule tests
npx tsc --noEmit
node --test "src/app/(frontend)/sample-data.test.ts"
```

## Privacy & Security Notes

- Never commit `.env`, `.env.*`, OAuth credentials, token files, or SQLite/Chroma databases (all excluded in `.gitignore`).
- Email bodies are treated strictly as untrusted data during extraction and Q&A.
- All records and vector lookups are isolated by `household_id`.
