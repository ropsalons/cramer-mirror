# Cramer Mirror — deploy & share

The dashboard is a single HTML file (`frontend/index.html`). It works **standalone** with built-in demo data, so anyone you share the Netlify URL with sees a fully-populated dashboard immediately. When the backend is wired up, it auto-switches to live paper data.

## 1. Open the dashboard locally (30 seconds, no setup)

Just open `frontend/index.html` in your browser. You'll see the full dashboard with sample data — positions, equity curve vs SPY, seatbelts, signal feed, charter pillars, the lot. This is what Pete will see.

## 2. Push to GitHub

```bash
cd "Cramer Trades"
git init
git add .
git commit -m "Cramer Mirror v0.1 — paper experiment"
git branch -M main
git remote add origin git@github.com:YOUR-USER/cramer-mirror.git
git push -u origin main
```

The repo is safe to make public — `.gitignore` excludes `.env`, and no keys ever touch the code.

## 3. Deploy the dashboard to Netlify

Easiest path:
1. Go to <https://app.netlify.com/start>.
2. "Import from Git" → pick the GitHub repo.
3. Set **publish directory** to `frontend/`.
4. Click deploy. You get a URL like `cramer-mirror.netlify.app` — that's the link to share with Pete.

The Netlify site renders the demo dashboard immediately. It only goes "live" once you wire the backend (next step).

## 4. (Optional) Wire the live backend on your Mac mini

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env       # then fill in your paper keys
set -a; source ../.env; set +a
TZ=America/New_York uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Expose port 8000 publicly with **Cloudflare Tunnel** (recommended — free, no port forwarding), **Tailscale Funnel**, or **ngrok**. You'll get a URL like `https://cramer.YOUR-CF-DOMAIN`.

Then edit `frontend/netlify.toml` and `frontend/_redirects` — replace `YOUR-MAC-MINI-TUNNEL.example` with your tunnel host. Commit, push, redeploy. The Netlify dashboard will now pull live paper data automatically (the badge flips from `DEMO DATA` to `LIVE PAPER`).

## 5. Generate the end-of-week SPY benchmark

After Friday's close:
```bash
TZ=America/New_York PYTHONPATH=. python3 -m backend.report --start 2026-05-26 --end 2026-05-30 --out report.json
```

The report writes plainly — if Cramer Mirror trailed SPY, the verdict line says so. Charter §6.

## What to send Pete

Just the Netlify URL. That's it. The dashboard is self-explanatory and renders the whole system in one view.

---

**Reminder:** the live-money gate (charter §7) is not crossable from code. Two flags must both be set (env + arg) before anything talks to Alpaca live. Until then, every order goes to paper.
