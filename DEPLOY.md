# Deploying School Post (Demo Build & Android APK)

This guide covers **Option B (Recommended: Render free tier + Vercel)** as the main always-reachable public demo setup, plus **Option A (Cloudflare Quick Tunnel)** as a zero-account backup, and the exact commands to build the **Capacitor Android debug APK**.

> **Public Demo Safety Notice:** When hosted publicly, run the backend with `SCHOOLPOST_PUBLIC_DEMO_MODE=true`. Real Google OAuth / Gmail sync and custom email/token storage are disabled on public deployments so visitors explore only the 16 made-up sample emails and cannot store personal data or consume unlimited API quota (`/chat` is rate-limited per IP).

---

## Architecture Overview (Option B)

```text
+--------------------------+        HTTPS        +------------------------------+
| Android APK (Capacitor)  | ------------------> | Frontend (Vercel Next.js)    |
| Loads CAPACITOR_SERVER_URL                     | Proxies /backend-api/* ----> |
+--------------------------+                     +------------------------------+
                                                              |
                                                              | BACKEND_INTERNAL_URL
                                                              v
                                                 +------------------------------+
                                                 | Backend (Render Free Tier)   |
                                                 | FastAPI + SQLite + Chroma    |
                                                 | MCP Chat + Gemini + RateLimit|
                                                 +------------------------------+
```

- **Backend (Render Free Web Service):** Serves the Python FastAPI API, MCP stdio chat agent, RAG vector index, `/health` probe, and IP rate-limited `/chat`.
- **Frontend (Vercel):** Serves the Next.js React UI and proxies `/backend-api/*` server-side to Render using `BACKEND_INTERNAL_URL`.
- **Android APK (Capacitor):** Wraps the hosted HTTPS Vercel URL set at build time from `CAPACITOR_SERVER_URL`.

---

## Part 1: Deploy Backend to Render (Free Tier)

### Click-by-Click Setup

1. Go to [Render Dashboard](https://dashboard.render.com/) and sign in with GitHub.
2. Click **New +** -> **Web Service**.
3. Connect the `SchoolPost` GitHub repository.
4. Configure the service settings:
   - **Name:** `schoolpost-api` (or any unique name)
   - **Region:** Closest region (matching Vercel if possible)
   - **Branch:** `main`
   - **Root Directory:** `backend`
   - **Runtime:** `Python 3`
   - **Build Command:**
     ```bash
     pip install -r requirements.txt
     ```
   - **Start Command:**
     ```bash
     uvicorn app.main:app --host 0.0.0.0 --port $PORT
     ```
   - **Instance Type:** `Free`
   - **Health Check Path:** `/health`
5. Open **Environment Variables** and add these keys (**names only — supply your own generated values in Render's UI, never commit them to git**):
   - `SCHOOLPOST_PUBLIC_DEMO_MODE` -> set to `true`
   - `SCHOOLPOST_CHAT_RATE_LIMIT_PER_HOUR` -> set to `20`
   - `SCHOOLPOST_TRUSTED_PROXY_HOPS` -> `2` (reads client IP cleanly behind Vercel + Render proxies)
   - `SCHOOLPOST_ENCRYPTION_KEY` -> generated Fernet key
   - `GEMINI_API_KEY` -> *(optional)* your Gemini API key if you want Live AI chat/RAG; leave unset to use Mock AI
   - `GEMINI_MODEL` -> *(optional)* `gemini-2.5-flash`
   - `GEMINI_EMBEDDING_MODEL` -> *(optional)* `gemini-embedding-001`
   - `VAPID_PUBLIC_KEY` -> *(optional)* generated EC P-256 public key
   - `VAPID_PRIVATE_KEY` -> *(optional)* generated EC P-256 private key
   - `VAPID_SUBJECT` -> *(optional)* `mailto:...` contact URI
   - `FRONTEND_URL` -> your Vercel HTTPS URL once deployed (e.g. `https://your-app.vercel.app`)
   - `CORS_ORIGINS` -> *(optional)* comma-separated extra allowed origins if needed
6. Click **Create Web Service** and wait for the build to finish.
7. Test `https://<your-render-service>.onrender.com/health` (`"status": "ok"`) and `https://<your-render-service>.onrender.com/api/status` (`"seeded_emails": 16` or higher).

### Render Free-Tier Behavior (Persistence & Reminders)

- **Ephemeral Disk & Cold Starts:** Render's free tier sleeps after ~15 minutes of inactivity and wipes local disk files (`schoolpost.db` and `chroma/`) on restarts/redeploys. On startup, the backend automatically re-seeds the 16 demo emails and rebuilds the vector index into `/data`. While booting after sleep, the frontend calls `/health` and shows **"Waking up the server, this can take up to a minute"** with automatic retries instead of an error card.
- **Scheduled Reminders:** Scheduled daily reminders rely on an in-process scheduler (`APScheduler`) and **require an always-on server** — they **do not fire automatically on the Render free tier while the backend is sleeping**. Use **Settings -> Send test reminder** while active to test the digest.

---

## Part 2: Deploy Frontend to Vercel

### Click-by-Click Setup

1. Go to [Vercel Dashboard](https://vercel.com/) and click **Add New... -> Project**.
2. Import the `SchoolPost` GitHub repository.
3. Configure **Build and Output Settings** (expand the accordion):
   - **Framework Preset:** `Next.js`
   - **Root Directory:** `./` (repo root)
   - **Install Command:** `pnpm install`
   - **Build Command:** Override to:
     ```bash
     npm run build:web
     ```
     *(Important: Do not use the default `payload build` script on Vercel — see Troubleshooting below.)*
4. Add **Environment Variables** (names only):
   - `BACKEND_INTERNAL_URL` -> your Render HTTPS base URL (for example, `https://<your-render-service>.onrender.com`, with no trailing slash). Next.js rewrites `/backend-api/*` to this URL server-side.
   - `NEXT_PUBLIC_PUBLIC_DEMO_MODE` -> `true`
5. Click **Deploy**.
6. Once live, copy your Vercel URL (`https://<your-project>.vercel.app`) back into Render's `FRONTEND_URL` variable so OAuth/CORS headers stay aligned.

---

## Part 3: Build the Android Debug APK (Capacitor)

> **What the APK is:** The Capacitor APK is a native Android wrapper (`app.schoolpost.mobile`) around the hosted HTTPS web app (`CAPACITOR_SERVER_URL`). Because it loads pages from that live HTTPS URL at runtime, an active internet connection is required to open the app, sync demo data, or use MCP chat (unless previously cached pages stay open in the WebView).

### Exact Build Commands

Requires Java 21 (`JAVA_HOME` / `java` on PATH) and Android SDK (`ANDROID_HOME`).

#### Windows (PowerShell)

```powershell
pnpm install
$env:CAPACITOR_SERVER_URL = "https://<your-vercel-app>.vercel.app"
npx cap sync android
Push-Location android
.\gradlew.bat assembleDebug
Pop-Location
```

#### macOS / Linux (Bash)

```bash
pnpm install
export CAPACITOR_SERVER_URL="https://<your-vercel-app>.vercel.app"
npx cap sync android
cd android && ./gradlew assembleDebug
```

The debug APK is written to:

```text
android/app/build/outputs/apk/debug/app-debug.apk
```

Install onto an attached USB phone or running Android Emulator:

```bash
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
```

---

## Option A (Backup): Free Cloudflare Quick Tunnel (No Render/Vercel Needed)

If you want to demo directly from your laptop to a phone on cellular data / different Wi-Fi without cloud hosting:

1. Start the backend and frontend locally:
   ```bash
   backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --port 8000
   npm run build:web && npm run start
   ```
2. Install `cloudflared` (`winget install --id Cloudflare.cloudflared` on Windows or `brew install cloudflared` on macOS) and open a quick HTTPS tunnel to port `3000`:
   ```bash
   cloudflared tunnel --url http://localhost:3000
   ```
   Because Next.js already proxies `/backend-api/*` to `http://127.0.0.1:8000`, tunneling port `3000` exposes **both** frontend and backend over one temporary `https://*.trycloudflare.com` URL.
3. Build the APK pointing `CAPACITOR_SERVER_URL` to the printed `https://*.trycloudflare.com` URL (your laptop must stay awake while the phone uses the tunnel).

---

## Troubleshooting Build & Runtime Failures

| Problem | Cause | Fix |
|---|---|---|
| **Vercel build fails mentioning missing `@payloadcms/figma` / database env vars** | Default `"build"` script runs `payload build`, which expects Figma Make Cloud runtime variables. | Set Vercel's **Build Command** override to `npm run build:web` (`next build`) instead of `npm run build`. If you see a non-fatal `FigmaEnvironmentError` printed while collecting `/admin` metadata during `npm run build:web`, you can ignore it as long as `next build` exits `0` (`/` and `/manifest.webmanifest` still build statically). |
| **Vercel `/backend-api/*` returns `504 Gateway Timeout` on first open** | Render free tier is waking from sleep (~30–50s), longer than a single Vercel rewrite timeout. | Wait on the **"Waking up the server, this can take up to a minute"** screen — the frontend automatically retries `/health` every 3s until Render finishes booting. |
| **Render build fails installing `chromadb` (`hnswlib` / C++ toolchain error)** | Rare platform wheel mismatch on constrained builders. | `backend/app/vectorstore.py` already falls back automatically at runtime if Chroma cannot import, or pin a prebuilt `chromadb` wheel matching Render's Python version (`3.12`). |
| **`/chat` returns HTTP `429`** | Per-IP hourly quota reached (`SCHOOLPOST_CHAT_RATE_LIMIT_PER_HOUR`, default `20`). | Wait for the `Retry-After` window or raise `SCHOOLPOST_CHAT_RATE_LIMIT_PER_HOUR` in Render env settings. |
| **Gradle `assembleDebug` fails looking for Android SDK** | `ANDROID_HOME` is not set in the shell session. | Set `ANDROID_HOME` (for example `$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"` on Windows PowerShell) or create gitignored `android/local.properties` with `sdk.dir=...`. |
| **APK shows "This Android shell is built to load your hosted School Post HTTPS web app"** | `npx cap sync android` ran without `CAPACITOR_SERVER_URL` set. | Re-run with `CAPACITOR_SERVER_URL=https://<your-vercel-app>.vercel.app` before `npx cap sync android` and `./gradlew assembleDebug`. |
