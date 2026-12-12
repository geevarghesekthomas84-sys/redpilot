# RedPilot — website

Static marketing site for RedPilot, ready to deploy on **Vercel**. No build step,
no server — just static files.

## Deploy

### Option A — Vercel CLI (fastest)
```bash
npm i -g vercel        # once
cd website
vercel                 # preview deploy  → follow the prompts
vercel --prod          # production deploy
```

### Option B — Import the Git repo in the Vercel dashboard
1. Vercel → **Add New… → Project** → import `geevarghesekthomas84-sys/redpilot`.
2. **Root Directory**: set to `website`.
3. **Framework Preset**: `Other` (static). Leave build & output empty.
4. **Deploy**. Then add your custom domain (e.g. `redpilot.itgg.space`) under
   Project → Settings → Domains.

## Files
- `index.html`  — the page (pure HTML + inline CSS, no JS)
- `vercel.json` — clean URLs + security headers (CSP, HSTS, etc.)
- `hero.svg`    — social / Open Graph preview image
- `favicon.svg` — site icon
- `robots.txt`  — crawler policy

Fonts (Inter + JetBrains Mono) load from Google Fonts; the CSP in `vercel.json`
is already set to allow them.
