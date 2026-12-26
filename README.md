# Smart QR Reviews

Self-hosted service that turns a printed stand (QR code + optional NFC tag) into a one-tap Google Maps review flow for small businesses.
A customer scans the stand, sees a ready-made 5-star review for the shop, edits it if they like, and is sent straight to the Google review dialog with the text copied.

Stack: FastAPI, SQLite (single file), Tailwind via CDN (RTL Arabic UI), ReportLab for print files. No external services are required.

## Features

- **Customer page** `/v/<slug>`: shop name and logo, 30 cached reviews in four styles (Egyptian Arabic, English, Modern Standard Arabic, Franco-Arabic), one-tap copy (iOS and Android) and redirect to Google Maps.
- **Direct review link**: any Google Maps link (including `maps.app.goo.gl` short links) is resolved to `https://search.google.com/local/writereview?placeid=<PLACE_ID>`.
- **Demo page** `/demo`: a fixed URL for a sample stand; re-point it to any shop from the admin panel in about a second, then promote it to a permanent client.
- **Admin panel** `/admin`: password protected; manage shops (restaurant, cafe, barber, general shop), view scan/copy/click stats, pause or resume a subscription.
- **Print generator**: A6 (105 x 148 mm) PDF per shop with a vector QR code, ready to send to a print shop.
- **Review generation**: local templates by default (zero cost). Optional AI with automatic fallback: Gemini, then Groq, then OpenRouter. Generated once per shop and cached.

## Project layout

```
app/
  main.py     routes, auth, admin actions
  ai.py       template bank, AI providers and fallback, quality filter
  maps.py     Google Maps link resolver (SSRF-safe redirect following)
  pdfgen.py   A6 print PDF
  pages.py    HTML pages
  db.py       SQLite schema and helpers
  config.py   environment configuration
deploy/       example nginx config
start.sh      bootstrap and run script
```

## Run

Requirements: Python 3.10+.

```bash
./start.sh            # foreground; creates .venv and .env on first run
./start.sh pm2        # run under PM2
./start.sh systemd    # print systemd install commands
```

On first run `start.sh` generates `SECRET_KEY` and an admin password (printed once, stored in `.env`). Set `BASE_URL` in `.env` to your public HTTPS domain before printing any QR code, because the QR encodes it.

## Configuration

See `.env.example`. Main variables:

| Variable | Purpose |
|---|---|
| `BASE_URL` | Public URL encoded into QR codes |
| `ADMIN_PASSWORD` | Admin panel password (min 8 chars) |
| `SECRET_KEY` | Session signing key (min 16 chars) |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | Optional; tried in this order, empty keys are skipped |
| `*_MODEL` | Model name per provider |
| `ARABIC_FONT_PATH`, `ARABIC_FONT_BOLD_PATH` | Optional font for the print PDF (default: DejaVu) |

## Deployment

Put nginx with HTTPS in front of `127.0.0.1:8000` (HTTPS is required for automatic clipboard copy on phones). An example is in `deploy/nginx-qr-review.conf`.

Data lives in `data/` (`app.db` and `logos/`); back it up with `cp -r data data.bak`.

## Security notes

- Admin sessions are HMAC-signed cookies (HttpOnly, SameSite=Lax); POSTs from foreign origins are rejected; failed logins are rate limited.
- Map links must resolve to Google hosts; redirects are followed manually and only through Google hosts.
- Uploaded logos are re-encoded to PNG and stored under random names.
