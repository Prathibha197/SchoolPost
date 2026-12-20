# School Post — Final Submission Checklist

This document summarizes what has been built and verified, what was tested only with mocks or built without device runtime verification, and the final steps to deploy and demonstrate the live hosted build and Android APK.

---

## 1. What Works & How It Was Verified

| Capability | Status | Verification Evidence |
|---|---|---|
| **Email cleaning, forwarded date parsing & item extraction** | Verified | `pytest` (`test_phase3.py`): strips tracking links/footers, resolves relative dates in `America/Chicago` from sent/forwarded dates, preserves update history on date changes. |
| **Deterministic priorities, grade filter & Needs review** | Verified | `pytest` (`test_phase3.py`, `test_phase_b_demo.py`) + `node --test "src/app/(frontend)/sample-data.test.ts"` (4/4 pass) + Chrome CDP screenshots (`home.png`, `needs-review.png`). |
| **Demo mode (16+ emails, no Google login required)** | Verified | Auto-seeds on startup (`1404.3ms` local cold seed + Chroma indexing in empty temp dir), verified in `test_phase_b_demo.py`, `test_phase_f_deploy.py`, and Chrome browser (`Demo data` / `Demo build`). |
| **RAG chunking, metadata, history overrides & refusal** | Verified | `pytest` (`test_phase_c_rag.py`): ~500-token chunks with overlap, `chromadb` backend active on this machine (with identical `VectorStoreBackend` SQLite fallback), topic history preserved, unanswerable queries refused. |
| **MCP stdio server, hybrid tool choice & prompt-injection defence** | Verified | `pytest` (`test_phase_d_mcp.py`): persistent stdio session reuse, household scoping via launch args/env (not tool args), 3 injection tests blocked, combined query calls both `list_items` + `search_emails`, `chat.png` confirms `Tools used:` badge. |
| **Reminders scheduler, VAPID keys & expired sign-in banner** | Verified | `pytest` (`test_phase_e_reminders.py`): fake-clock daily scheduler runs once/day across restarts & skips when empty; outbox falls back cleanly with `"saved locally, not sent"`; `Simulate 401` keeps synced items visible behind `"Reconnect Gmail"` banner in Chrome CDP. |
| **Public demo lockdown, trusted proxy rate limit & Next.js build** | Verified | `pytest` (`test_phase_f_deploy.py`): HTTP `403` blocks OAuth/personal ingest/push storage in `public_demo_mode`; per-IP `429` rate limit reads `X-Forwarded-For` right-to-left (`trusted_proxy_hops=2`) and isolates separate IPs against header spoofing; Chrome CDP verified `"Waking up the server, this can take up to a minute"` on simulated `503`; `npm run build:web` exited `0`. |
| **Git history & repo cleanliness scan** | Verified | Scanned all git history commits (`git rev-list --all`) for API keys, tokens, VAPID private keys, `.env`/`.db` files, Windows username, and local paths -> zero leaks found. |

---

## 2. Built or Configured Only (Not Live-Tested Against Real Devices/External Accounts)

- **Android Debug APK runtime execution:** `android/app/build/outputs/apk/debug/app-debug.apk` built cleanly (`BUILD SUCCESSFUL`, Java 21 + Android SDK + Gradle `9.8.2`), with School Post launcher icon, status bar/inset setup in `MainActivity.java`, and hardware Back navigation in `SchoolPostApp.tsx`. However, both local Windows AVDs stayed `offline` in the emulator, so the APK has **not yet been launched on an Android phone or emulator**.
- **Live Google OAuth & real Gmail inbox sync:** Verified via `MockGmailProvider`, token encryption/corruption `401` tests, and `gmail.readonly` scope guards; not tested against a real personal Google account.
- **Live Gemini API calls:** Verified provider selection (`Live AI` vs `Mock AI`), `gemini-embedding-001` config, and error fallback in tests; live Gemini API responses were not run against a billing/live quota in CI.
- **Live SMTP email & non-localhost HTTPS Web Push:** Tested `localhost` Web Push capability check and local `"saved locally, not sent"` outbox fallback; real SMTP delivery and HTTPS tunnel / phone Web Push were not run.

---

## 3. What You Must Do Yourself Before Submission / Live Mobile Demo

1. **Deploy backend on Render (Free Tier)** following Part 1 of [`DEPLOY.md`](DEPLOY.md) (`Root Directory: backend`, `SCHOOLPOST_PUBLIC_DEMO_MODE=true`, `SCHOOLPOST_CHAT_RATE_LIMIT_PER_HOUR=20`, `SCHOOLPOST_TRUSTED_PROXY_HOPS=2`, generated `SCHOOLPOST_ENCRYPTION_KEY`, optional `GEMINI_API_KEY` only in Render's UI).
2. **Deploy frontend on Vercel** following Part 2 of [`DEPLOY.md`](DEPLOY.md) (Build Command `npm run build:web`, `BACKEND_INTERNAL_URL=https://<your-render>.onrender.com`, `NEXT_PUBLIC_PUBLIC_DEMO_MODE=true`), then set Render's `FRONTEND_URL` to your Vercel URL.
3. **Rebuild the Android APK with your live Vercel URL** and install on an Android phone:
   ```powershell
   $env:CAPACITOR_SERVER_URL = "https://<your-vercel-app>.vercel.app"
   npx cap sync android
   Push-Location android; .\gradlew.bat assembleDebug; Pop-Location
   adb install -r android/app/build/outputs/apk/debug/app-debug.apk
   ```
4. **Smoke-test the APK on your phone:** Check the School Post app icon, status bar/notch spacing, `"Waking up the server..."` screen after Render sleeps, hardware Back button navigation, **Demo build** badge, and the 5 prompts from [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md).

---

## 4. Known Limitations

- **APK requires internet access:** The Capacitor APK wraps the hosted HTTPS Vercel frontend (`CAPACITOR_SERVER_URL`) and does not work completely offline from a cold start.
- **Scheduled daily reminders pause when Render free tier sleeps:** Background `APScheduler` ticks only run while the backend container is awake. Use **Settings -> Send test reminder** during demos, or run on an always-on host for unattended daily push/email summaries.
- **Ephemeral Render disk resets state on redeploy/sleep:** Demo emails and vectors automatically re-seed on startup (~1.4s locally with Mock AI), while temporary interactive changes (like Done toggles) reset when Render cycles its disk.
