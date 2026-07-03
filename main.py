"""
Lead Finder — FastAPI backend.
Serves the single-page frontend and exposes API endpoints for searching,
streaming progress via SSE, fetching past searches, and exporting CSV.
"""

import asyncio
import csv
import io
import json
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from database import (
    add_lead,
    create_search,
    delete_search,
    get_all_searches,
    get_search_with_leads,
    update_search_stats,
    toggle_lead_saved,
    update_lead_audit,
    get_saved_leads,
)
import httpx
from scraper import process_single_place, search_places, search_places_overpass
from ai_auditor import scrape_homepage_snippet, generate_audit_with_gemini

load_dotenv()

API_KEY = os.getenv("GOOGLE_PLACES_API_KEY", "")

app = FastAPI(title="Lead Finder", version="1.0.0")

# Serve static assets (the single-page frontend)
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Cache for city autocomplete queries
CITY_AUTOCOMPLETE_CACHE = {}


# ── Request / response models ───────────────────────────────────────────────

class SearchRequest(BaseModel):
    niche: str
    city: str
    max_results: int = 30
    provider: str = "google"


class SaveLeadRequest(BaseModel):
    saved: bool



# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the single-page app."""
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/api/config")
async def get_config():
    """Return configured status of APIs."""
    return {
        "google_api_key_configured": bool(API_KEY)
    }


@app.get("/api/autocomplete/cities")
async def autocomplete_cities(q: str):
    """Proxy city autocomplete queries to Nominatim with caching."""
    q_clean = q.strip().lower()
    if not q_clean or len(q_clean) < 2:
        return []
        
    if q_clean in CITY_AUTOCOMPLETE_CACHE:
        return CITY_AUTOCOMPLETE_CACHE[q_clean]
        
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": q,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": 5,
        "featuretype": "settlement"
    }
    headers = {
        "User-Agent": "LeadFinderApp/1.0 (contact: info@leadfinder.local)"
    }
    
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 200:
                results = []
                data = resp.json()
                for item in data:
                    display_name = item.get("display_name", "")
                    address = item.get("address", {})
                    city_name = (
                        address.get("city") or 
                        address.get("town") or 
                        address.get("village") or 
                        address.get("municipality") or 
                        item.get("name") or 
                        display_name.split(",")[0]
                    )
                    results.append({
                        "display_name": display_name,
                        "city_name": city_name,
                        "country": address.get("country", "")
                    })
                CITY_AUTOCOMPLETE_CACHE[q_clean] = results
                return results
        except Exception:
            pass
            
    return []


@app.post("/api/search")
async def start_search(req: SearchRequest):
    """
    Kick off a search: find places via Google or OpenStreetMap, then stream per-lead progress
    as Server-Sent Events so the frontend can show real-time updates.
    """
    places = []
    
    if req.provider == "google":
        if not API_KEY:
            raise HTTPException(status_code=400, detail="GOOGLE_PLACES_API_KEY is not set in .env")
        query = f"{req.niche} in {req.city}"
        try:
            places = await search_places(query, API_KEY, req.max_results)
        except RuntimeError as e:
            raise HTTPException(status_code=502, detail=str(e))
    elif req.provider == "openstreetmap":
        try:
            places = await search_places_overpass(req.niche, req.city, req.max_results)
        except RuntimeError as e:
            raise HTTPException(status_code=502, detail=str(e))
    else:
        raise HTTPException(status_code=400, detail=f"Invalid provider: {req.provider}")

    if not places:
        raise HTTPException(status_code=404, detail="No places found for that query.")


    # 2. Persist the search header
    search_id = await create_search(req.niche, req.city, req.max_results)

    # 3. Stream results via SSE
    async def event_stream():
        total = len(places)
        stats = {"no_website": 0, "has_website_with_email": 0, "has_website_no_email_found": 0}

        # Send initial count
        yield f"data: {json.dumps({'type': 'init', 'total': total, 'search_id': search_id})}\n\n"

        # Process leads concurrently with a limit of 5 at a time
        sem = asyncio.Semaphore(5)

        async def process_with_sem(p, idx):
            async with sem:
                try:
                    res = await process_single_place(p, API_KEY)
                    return (idx, res)
                except Exception as exc:
                    return (idx, {
                        "name": p.get("displayName", {}).get("text", "Unknown"),
                        "phone": "",
                        "address": "",
                        "website": "",
                        "email": "",
                        "status": "error",
                        "maps_url": "",
                    })

        tasks = [process_with_sem(place, i) for i, place in enumerate(places, 1)]

        for coro in asyncio.as_completed(tasks):
            i, lead = await coro
            
            lead["original_index"] = i
            lead_id = await add_lead(search_id, lead)
            lead["id"] = lead_id
            stats[lead["status"]] = stats.get(lead["status"], 0) + 1

            payload = {
                "type": "lead",
                "index": i,  # note: index will be out of order, which is fine
                "total": total,
                "lead": lead,
            }
            yield f"data: {json.dumps(payload)}\n\n"

            # Small delay to be gentle
            await asyncio.sleep(0.05)

        # Update aggregate stats
        await update_search_stats(
            search_id,
            total=total,
            no_website=stats.get("no_website", 0),
            has_email=stats.get("has_website_with_email", 0),
            no_email=stats.get("has_website_no_email_found", 0),
        )

        yield f"data: {json.dumps({'type': 'done', 'search_id': search_id, 'stats': stats})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/searches")
async def list_searches():
    """Return all past searches (most recent first)."""
    return await get_all_searches()


@app.get("/api/searches/{search_id}")
async def get_search(search_id: int):
    """Return a single search with its leads."""
    result = await get_search_with_leads(search_id)
    if not result:
        raise HTTPException(status_code=404, detail="Search not found")
    return result


@app.delete("/api/searches/{search_id}")
async def remove_search(search_id: int):
    await delete_search(search_id)
    return {"ok": True}


@app.get("/api/searches/{search_id}/csv")
async def export_csv(search_id: int):
    """Export a search's leads as a downloadable CSV file."""
    result = await get_search_with_leads(search_id)
    if not result:
        raise HTTPException(status_code=404, detail="Search not found")

    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=["name", "phone", "address", "website", "email", "status", "maps_url"],
    )
    writer.writeheader()
    for lead in result["leads"]:
        writer.writerow({
            "name": lead["name"],
            "phone": lead["phone"],
            "address": lead["address"],
            "website": lead["website"],
            "email": lead["email"],
            "status": lead["status"],
            "maps_url": lead["maps_url"],
        })

    csv_bytes = output.getvalue().encode("utf-8")
    search = result["search"]
    filename = f"leads_{search['niche']}_{search['city']}_{search_id}.csv".replace(" ", "_")

    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/leads/saved")
async def list_saved_leads():
    """Get all leads that have been saved by the user."""
    return await get_saved_leads()


@app.post("/api/leads/{lead_id}/save")
async def save_lead(lead_id: int, req: SaveLeadRequest):
    """Toggle a lead's saved status."""
    await toggle_lead_saved(lead_id, 1 if req.saved else 0)
    return {"ok": True, "saved": req.saved}


@app.post("/api/leads/{lead_id}/audit")
async def audit_lead(lead_id: int, force: bool = False):
    """
    Generate or retrieve an AI website audit for a lead.
    If an audit is already cached in database, it returns the cached version.
    Otherwise, it scrapes the website and requests the Gemini API.
    """
    from database import get_db
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
        lead = await cursor.fetchone()
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        lead = dict(lead)
    finally:
        await db.close()

    # If already audited and not forced, return the cached audit
    if lead.get("ai_audit") and not force:
        return {"audit": lead["ai_audit"]}

    # Fetch the search's niche/city to feed context to the AI
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM searches WHERE id = ?", (lead["search_id"],))
        search = await cursor.fetchone()
        niche = search["niche"] if search else "Unknown"
        city = search["city"] if search else "Unknown"
    finally:
        await db.close()

    # Scrape website if present
    website = lead.get("website")
    site_info = {}
    if website:
        site_info = await scrape_homepage_snippet(website)
    else:
        site_info = {"info": "No website listed on Google Maps for this business"}

    # Call Gemini API
    business_info = {
        "name": lead["name"],
        "niche": niche,
        "city": city,
        "phone": lead["phone"],
        "address": lead["address"],
        "website": website
    }

    gemini_key = os.getenv("GEMINI_API_KEY", API_KEY)
    
    audit_text = await generate_audit_with_gemini(business_info, site_info, gemini_key)

    # Only cache successful audits, not error messages
    if not audit_text.startswith("### AI Audit Error"):
        await update_lead_audit(lead_id, audit_text)

    return {"audit": audit_text}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
