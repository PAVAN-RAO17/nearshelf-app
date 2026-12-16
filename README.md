# NearShelf — Vercel-ready Python project

NearShelf is a mobile-friendly Kirana and pharmacy expiry-management web app. The existing HTML interface and Python business logic are retained. The backend now exposes individual Vercel serverless endpoints while the original local Python server remains available.

## Features retained

- Store-manager demo login (`admin123` / `123`)
- Stock batches, expiry-risk analysis, projected unsold stock and cost loss
- AI-style pricing suggestions and smart combo/WhatsApp messages
- ₹99 Mystery Rescue Bags
- NGO donation workflow, pickup PIN verification and CO₂ impact estimates
- Product label scan flow: demo scan rotation and optional Gemini image extraction
- Browser-side state persistence and reset controls
- In-app ZIP/source download

## Deploy to Vercel

1. Extract this folder and push its contents to a GitHub repository.
2. In Vercel, choose **Add New → Project**, import the repository, and deploy.
3. Keep the project root as the folder containing `index.html`, `app.py`, `api/`, and `vercel.json`. No build command or output directory is needed for this plain HTML + Python Functions project.
4. To enable live Gemini label extraction, open **Project Settings → Environment Variables**, add `GEMINI_API_KEY`, and redeploy. Without the key, the scan screen continues to use the built-in simulated scans.

The Python API routes are `/api/seed`, `/api/login`, `/api/analyze`, and `/api/scan`. `index.html` is served as the static homepage.

## Run locally in VS Code

Requires Python 3.10 or newer.

```bash
python run_local.py
```

Then open `http://localhost:8000`.

## Dependencies

The backend uses only Python's standard library, so `requirements.txt` intentionally contains no third-party package pins.

## Important deployment behavior

- Shop data is saved in the browser's `localStorage`. It stays in the same browser/device and is not a shared cloud database or automatic cross-device sync.
- The supplied login is a demonstration gate, not production-grade authentication. The existing demo credentials and browser-side login flow are retained from the source project.
- Add `GEMINI_API_KEY` as a Vercel environment variable (not in source control) to enable live image extraction. The scan endpoint falls back to simulated scan data when the key is absent or the live request fails.
- Vercel Functions are stateless. The demo-scan counter is therefore sent by the browser so the four sample scans continue rotating predictably.

## Project structure

```text
nearshelf-python/
├── api/
│   ├── analyze.py
│   ├── login.py
│   ├── scan.py
│   └── seed.py
├── nearshelf_core.py      # shared business logic
├── run_local.py           # local development server launcher
├── index.html             # existing mobile-friendly UI
├── requirements.txt
├── vercel.json
├── .python-version
└── .env.example
```
