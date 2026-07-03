# Lead Finder

Discover local business leads via Google Maps — search by niche + city, scrape contact emails from business websites, and export CSV lead lists.

![Python](https://img.shields.io/badge/python-3.11+-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## Features

- **Google Places search** — Text Search + Place Details to find businesses by niche and city
- **Email scraping** — Scans homepage + common contact pages (`/contact`, `/kontakt`, `/impressum`, `/about`) for email addresses
- **Real-time progress** — SSE streaming shows `12/30 checked` while processing
- **Lead categorization** — Color-coded: 🟢 email found / 🟡 no email / 🔴 no website
- **CSV export** — One-click download of any lead list
- **Search history** — Past searches stored in SQLite for instant revisiting
- **Dark-mode UI** — Glassmorphism single-page app, no build step needed

## Quick Start (local dev)

```bash
# 1. Clone / copy the project
cd lead-finder

# 2. Create a virtualenv and install dependencies
python -m venv venv
source venv/bin/activate        # Linux/macOS
# venv\Scripts\activate         # Windows
pip install -r requirements.txt

# 3. Set your Google Places API key
cp .env.example .env
# Edit .env and paste your key

# 4. Run
python main.py
# → http://localhost:8000
```

## Google Places API Key

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project (or use an existing one)
3. Enable **Places API** (under APIs & Services → Library)
4. Create credentials → **API key**
5. Copy the key into your `.env` file

> Google gives a $200/month free credit; a search of 30 businesses uses ~31 Text Search + Details calls. Check current pricing in your console.

## Deploy to Ubuntu VPS (systemd + Nginx)

### 1. Set up the app

```bash
# On the VPS
sudo mkdir -p /opt/lead-finder
cd /opt/lead-finder

# Copy project files, then:
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Set your API key
cp .env.example .env
nano .env
```

### 2. Create a systemd service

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

### 3. Nginx reverse proxy

Add to your Nginx config (or create a new server block):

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

## Project Structure

```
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

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `GOOGLE_PLACES_API_KEY` | ✅ | Your Google Places API key |
| `LEAD_FINDER_DB` | ❌ | SQLite database path (default: `lead_finder.db`) |
