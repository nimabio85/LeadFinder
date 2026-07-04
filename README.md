# Lead Finder

_Discover local business leads via Google Maps — search by niche + city, scrape contact emails, and export CSV lead lists._

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![FastAPI: 0.115](https://img.shields.io/badge/FastAPI-0.115-009688.svg)](https://fastapi.tiangolo.com/)

---

## ✨ Overview

Lead Finder searches Google Maps by niche and city, scrapes business websites for contact emails, and exports the results as a CSV lead list — all through a single-page dark-mode UI with live progress streaming.

- **No manual API pagination** — Text Search + Place Details are handled internally per search.
- **No build step** — the frontend is a single static page using Tailwind via CDN.
- **No lost searches** — every search is saved to SQLite for instant revisiting.

## 🚀 Features

- **Google Places search** — Text Search + Place Details to find businesses by niche and city
- **Email scraping** — Scans homepage + common contact pages (`/contact`, `/kontakt`, `/impressum`, `/about`) for email addresses
- **Real-time progress** — SSE streaming shows `12/30 checked` while processing
- **Lead categorization** — Color-coded: 🟢 email found / 🟡 no email / 🔴 no website
- **CSV export** — One-click download of any lead list
- **Search history** — Past searches stored in SQLite for instant revisiting
- **Dark-mode UI** — Glassmorphism single-page app, no build step needed

## 📋 Requirements

- [Python 3.11+](https://www.python.org/)
- A [Google Places API](https://console.cloud.google.com/) key

## 📦 Installation

### Option A — Local development

```bash
git clone <repository-url>
cd lead-finder

python -m venv venv
source venv/bin/activate        # Linux/macOS
# venv\Scripts\activate         # Windows

pip install -r requirements.txt

cp .env.example .env
# Edit .env and paste your Google Places API key

python main.py
```

> Open your browser at [http://localhost:8000](http://localhost:8000).

### Option B — Ubuntu VPS (systemd + Nginx)

```bash
sudo mkdir -p /opt/lead-finder
cd /opt/lead-finder

# Copy project files, then:
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
nano .env   # Set GOOGLE_PLACES_API_KEY
```

Create the systemd service:

```bash
sudo nano /etc/systemd/system/lead-finder.service
```

```ini
[Unit]
Description=Lead Finder
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/lead-finder
Environment=PATH=/opt/lead-finder/venv/bin:/usr/bin
ExecStart=/opt/lead-finder/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8001
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now lead-finder
sudo systemctl status lead-finder
```

Add the Nginx reverse proxy config:

```nginx
server {
    listen 80;
    server_name leads.yourdomain.com;  # adjust

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE support — disable buffering
        proxy_buffering off;
        proxy_cache off;
        proxy_set_header Connection '';
        proxy_http_version 1.1;
        chunked_transfer_encoding off;
    }
}
```

```bash
sudo nginx -t && sudo systemctl reload nginx
```

> **Tip:** Add HTTPS with `sudo certbot --nginx -d leads.yourdomain.com`

## 🎛 Configuration

All settings live in `.env`. Copy `.env.example` to get started.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `GOOGLE_PLACES_API_KEY` | string | — (required) | Your Google Places API key |
| `LEAD_FINDER_DB` | string | `lead_finder.db` | SQLite database path |

## 🔑 Getting a Google Places API Key

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project (or use an existing one).
3. Enable **Places API** (under APIs & Services → Library).
4. Create credentials → **API key**.
5. Copy the key into your `.env` file.

> Google gives a $200/month free credit; a search of 30 businesses uses ~31 Text Search + Details calls. Check current pricing in your console.

## 🖼 Preview

<!-- Add a screenshot or GIF here, e.g. -->
<!-- ![Lead Finder dashboard](docs/preview.png) -->

_Feel free to add a screenshot of the dark-mode dashboard and live progress streaming._

## 🛠 Troubleshooting

| Problem | Solution |
| --- | --- |
| No leads returned | Verify `GOOGLE_PLACES_API_KEY` is set and the Places API is enabled in your Google Cloud project |
| Progress stream doesn't update | Confirm `proxy_buffering off` and related SSE settings are present in your Nginx config |
| All leads show 🔴 no website | Some Google Places listings simply don't include a website field — this is expected for those businesses |
| Emails not found for known contact pages | The scraper only checks `/contact`, `/kontakt`, `/impressum`, `/about`, and the homepage — sites with contact forms instead of listed emails won't yield results |
| API costs higher than expected | Each search uses ~1 Text Search call plus 1 Place Details call per result; check usage against the $200/month free credit in Google Cloud Console |

## 💻 Development

### Project structure

```text
lead-finder/
├── main.py              # FastAPI app — routes, SSE streaming
├── scraper.py           # Google Places search + email scraping logic
├── database.py          # Async SQLite persistence layer
├── static/
│   └── index.html       # Single-page frontend (Tailwind via CDN)
├── requirements.txt
├── .env.example
└── README.md
```

### How it works

- `main.py` exposes the FastAPI routes and streams search progress to the frontend over SSE.
- `scraper.py` queries the Google Places Text Search and Place Details APIs, then scrapes each business's homepage and common contact pages for emails.
- `database.py` persists searches and results asynchronously to SQLite, powering search history and CSV export.
- `static/index.html` is a single-page, build-free frontend styled with Tailwind via CDN, showing live progress and color-coded lead status.

## 📄 License

Licensed under the [MIT License](LICENSE).

## 🙏 Acknowledgements

- [Google Places API](https://developers.google.com/maps/documentation/places/web-service)
- [FastAPI](https://fastapi.tiangolo.com/)
- [Tailwind CSS](https://tailwindcss.com/)
