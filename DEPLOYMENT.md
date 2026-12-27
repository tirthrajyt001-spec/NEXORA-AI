# NEXORA AI — Free Hosting & GitHub Deployment Guide

> **Budget:** ₹0 / $0 — zero credit card required for Hugging Face Docker Spaces (free CPU tier).  
> **Single-App Mode:** FastAPI serves **both** `/api/v1/*` and the compiled React Vite bundle (`FRONTEND_DIST_DIR=/app/static`) on port **`7860`**, so CORS is same-origin and only one container is needed.

---

## 1. Critical Persistence & Free-Tier Limitations (Read Before Deploying!)

| Limitation | What Happens on Free Hugging Face Docker Spaces | Recommendation |
|---|---|---|
| **Ephemeral SQLite Database** | The container filesystem resets whenever the Space rebuilds, restarts, or upgrades. **All user accounts, tasks, feedback, revoked tokens, and analytics history will be wiped.** | Treat the public Space as a **live demo** (not permanent personal storage). For persistent data, upgrade `DATABASE_URL` to a free external PostgreSQL database (e.g., Neon/Supabase free tier) with Alembic migrations. |
| **Ephemeral Uploaded PDFs** | PDFs saved under `/app/backend/data/documents/user_{id}/` are also lost on container restart/rebuild. | Document this clearly to demo visitors; use S3-compatible object storage (e.g., Cloudflare R2 free tier) for durable production storage. |
| **In-Memory Undo Stack & Rate Limiter** | `DSARegistry` (Heap, Trie, HashMap, Undo Stack) and auth rate limiters live in RAM inside **one process** (`--workers 1`). Undo history resets on restart; Heap/Trie rebuild lazily from SQLite if rows remain. | Keep `--workers 1` in `Dockerfile`. Replace with Redis before scaling horizontally. |
| **Space Sleep / Cold Start** | Free CPU Spaces sleep after inactivity; first visit takes ~15–60 seconds to wake. | Mention cold-start delay in your README/portfolio link. |
| **JWT in `localStorage`** | Simple for SPA demo; mitigated with 60-min expiry + SQLite `revoked_tokens`. | Upgrade to `HttpOnly; SameSite=Lax; Secure` cookies before hosting real user data. |
| **ML Model & Document Search** | `task_classifier.joblib` is trained inside `docker build` from synthetic demo data (`432` rows). Document search is **extractive only** (no OCR, no generative AI). | Do not present synthetic metrics or extractive search as production LLM benchmarks. |

---

## 2. Pre-Deployment Security Checklist

- [ ] Confirm `.env`, `*.db*`, `backend/data/`, and `*.joblib` are NOT tracked in Git (`git ls-files`).
- [ ] Generate a brand-new random `JWT_SECRET_KEY` (never reuse a dev or example secret):
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- [ ] Confirm `DEBUG=false` and `APP_ENV=production` in container runtime.
- [ ] Confirm `Dockerfile` runs as non-root **UID `1000`** (`USER user`) and `--workers 1`.
- [ ] Verify GitHub Actions CI (`.github/workflows/ci.yml`) is green after pushing.

---

## 3. Option A — Deploy to Hugging Face Docker Spaces (Free CPU, Recommended)

> **Do NOT deploy or push until you review and approve!**

1. **Create a Space on Hugging Face:**
   - Go to [huggingface.co/new-space](https://huggingface.co/new-space).
   - Space name: e.g. `nexora-ai`
   - License: `mit` (or your choice)
   - SDK: **Docker** → **Blank**
   - Hardware: **CPU basic · 2 vCPU · 16 GB RAM · Free**
   - Visibility: Public (or Private while testing)

2. **Add the Required Secret (`JWT_SECRET_KEY`):**
   - Open your Space → **Settings** → **Variables and secrets** → **New secret**
   - Name: `JWT_SECRET_KEY`
   - Value: *(paste your freshly generated 48-byte URL-safe random string)*
   - *(Optional variable)* `CORS_ORIGINS`: `https://<your-hf-username>-nexora-ai.hf.space`

3. **Add Space YAML Frontmatter (only in the Hugging Face Space's `README.md`):**
   Hugging Face Docker Spaces looks for this block at the top of `README.md`:
   ```yaml
   ---
   title: NEXORA AI
   emoji: ✨
   colorFrom: blue
   colorTo: purple
   sdk: docker
   app_port: 7860
   pinned: false
   ---
   ```
   *(We intentionally kept this out of the GitHub root `README.md` unless you want it there too.)*

4. **Push to the Space Remote (after your approval):**
   ```powershell
   git remote add space https://huggingface.co/spaces/<your-hf-username>/nexora-ai
   git push space master:main
   ```
   Hugging Face will build the multi-stage `Dockerfile` (compiling React, installing pinned Python wheels, training the ML classifier cleanly inside the container, and serving both UI and API on port `7860`).

5. **Post-Deploy Smoke Check:**
   - Visit `https://<your-hf-username>-nexora-ai.hf.space/api/v1/health` → expect `{"status":"ok","database_connected":true}`.
   - Visit `/` → Landing page loads cleanly.
   - Register a demo account, create a task, test ML predict, Trie search, PDF upload/search/delete, and logout.

---

## 4. Option B — Local Docker Test (Requires Docker Desktop)

> **Honest Status Note:** Docker CLI is **not installed** on this development machine (`DOCKER_NOT_INSTALLED`), so `docker build` / `docker run` were **not** executed locally here. The `Dockerfile` and `.dockerignore` were carefully inspected, and the exact single-app serving mode (`FRONTEND_DIST_DIR`) **was** tested live via Uvicorn directly.

When Docker is available:
```powershell
docker build -t nexora-ai:latest .
docker run --rm -p 7860:7860 `
  -e JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" `
  -e CORS_ORIGINS="http://127.0.0.1:7860,http://localhost:7860" `
  nexora-ai:latest
```
Open `http://127.0.0.1:7860` (API docs at `http://127.0.0.1:7860/docs`).

---

## 5. GitHub Repository Setup & Free CI

```powershell
# Only after your approval:
git remote add origin https://github.com/<your-username>/nexora-ai.git
git branch -M main
git push -u origin main
```

GitHub Actions (`.github/workflows/ci.yml`) automatically runs on every push/PR:
- **Backend job (Python 3.13):** installs pinned `backend/requirements.txt`, trains the ML classifier cleanly, runs `pytest --cov=app --cov-report=term-missing`.
- **Frontend job (Node 22):** runs `npm ci`, `npm run lint`, and `npm run build`.

---

## 6. Other Free Alternatives (If Needed)
- **Render (Free Web Service, Docker):** Same `Dockerfile`, set `PORT=10000` (Render injects `PORT` automatically; `CMD` honors `${PORT:-7860}`). Also has ephemeral disk on the free tier and sleeps after 15 min idle.
- **Koyeb (Free Nano/Hobby, Docker):** Same `Dockerfile` and single-worker caveat.
