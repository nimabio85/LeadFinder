"""
Lead Finder — Core scraping/search logic (adapted from the CLI script).
All Google Places + website-email-scraping logic lives here, decoupled from
the CLI so the FastAPI backend can call it and stream progress.
"""

import re
import time
import urllib.parse
import httpx
from bs4 import BeautifulSoup

OVERPASS_API_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter"
]

PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
CONTACT_PATHS = ["", "/contact", "/contact-us", "/kontakt", "/impressum", "/about"]

# Exclude common false-positive email patterns (image filenames, example domains, etc.)
EMAIL_BLACKLIST_PATTERNS = re.compile(
    r"(\.png|\.jpg|\.jpeg|\.gif|\.svg|\.webp|@example\.|@sentry\.|wixpress\.com|@2x)",
    re.IGNORECASE,
)

NICHE_TAG_MAPPING = {
    "dentist": '[~"amenity|healthcare"~"dentist",i]',
    "plumber": '[~"craft|office"~"plumber",i]',
    "bakery": '["shop"="bakery"]',
    "restaurant": '["amenity"="restaurant"]',
    "cafe": '["amenity"="cafe"]',
    "hotel": '["tourism"="hotel"]',
    "hair salon": '["shop"="hairdresser"]',
    "gym": '[~"leisure|sport"~"fitness|gym",i]',
    "doctor": '[~"amenity|healthcare"~"doctor|clinic",i]',
    "lawyer": '["office"="lawyer"]',
    "real estate": '[~"office|shop"~"estate_agent|real_estate",i]',
    "electrician": '["craft"="electrician"]',
    "car repair": '["shop"="car_repair"]',
    "mechanic": '["shop"="car_repair"]',
    "barber": '["shop"="hairdresser"]',
    "pharmacy": '["amenity"="pharmacy"]',
    "supermarket": '["shop"="supermarket"]',
    "school": '["amenity"="school"]',
    "marketing agency": '[~"office"~"marketing|advertising_agency",i]',
    "accounting firm": '["office"="accountant"]',
    "web design": '["office"="it"]',
    "cleaning service": '[~"office|craft"~"cleaning",i]',
    "landscaping": '["craft"="gardener"]',
    "roofing": '["craft"="roofer"]',
    "hvac": '["craft"="hvac"]',
    "pest control": '["office"="pest_control"]',
    "painter": '["craft"="painter"]',
    "photographer": '["craft"="photographer"]',
    "yoga studio": '[~"sport|leisure"~"yoga",i]',
    "chiropractor": '[~"healthcare"~"chiropractor|alternative",i]',
    "veterinarian": '["amenity"="veterinary"]',
    "auto detailing": '[~"shop|service"~"car_wash|car_repair",i]',
    "moving company": '["office"="moving_company"]',
    "locksmith": '["shop"="locksmith"]',
    "event planner": '["office"="event_management"]',
    "personal trainer": '["leisure"="fitness_centre"]',
}


async def search_places_overpass(niche: str, city: str, max_results: int = 60) -> list[dict]:
    """Search OpenStreetMap via Overpass API for businesses matching the niche in a city."""
    # Clean city name (e.g. "Karlsruhe, Germany" -> "Karlsruhe")
    city_clean = city.split(",")[0].strip()
    niche_lower = niche.lower().strip()
    
    tag_filter = NICHE_TAG_MAPPING.get(niche_lower)
    
    if tag_filter:
        query_body = f"""
        (
          node{tag_filter}(area.searchArea);
          way{tag_filter}(area.searchArea);
        );
        """
    else:
        # Fallback to name search
        query_body = f"""
        (
          node["name"~"{niche}",i](area.searchArea);
          way["name"~"{niche}",i](area.searchArea);
        );
        """
        
    query = f"""
    [out:json][timeout:60];
    area["name"="{city_clean}"]->.searchArea;
    {query_body}
    out center;
    """
    
    headers = {
        "User-Agent": "LeadFinder/1.0 (contact: info@leadfinder.local)"
    }
    
    results = []
    last_error = None
    
    for url in OVERPASS_API_URLS:
        async with httpx.AsyncClient(timeout=90.0) as client:
            try:
                resp = await client.post(url, data={"data": query}, headers=headers)
                if resp.status_code != 200:
                    last_error = f"Status {resp.status_code} — {resp.text}"
                    continue
                    
                data = resp.json()
                elements = data.get("elements", [])
                
                for el in elements:
                    tags = el.get("tags", {})
                    name = tags.get("name")
                    if not name:
                        continue
                        
                    phone = tags.get("phone") or tags.get("contact:phone") or ""
                    website = tags.get("website") or tags.get("contact:website") or ""
                    
                    # Format address
                    street = tags.get("addr:street", "")
                    housenumber = tags.get("addr:housenumber", "")
                    postcode = tags.get("addr:postcode", "")
                    city_tag = tags.get("addr:city", "")
                    
                    address_parts = []
                    if street:
                        if housenumber:
                            address_parts.append(f"{street} {housenumber}")
                        else:
                            address_parts.append(street)
                    if postcode or city_tag:
                        address_parts.append(f"{postcode} {city_tag}".strip())
                        
                    address = ", ".join(address_parts) if address_parts else city_clean
                    
                    lat = el.get("lat") or el.get("center", {}).get("lat")
                    lon = el.get("lon") or el.get("center", {}).get("lon")
                    
                    search_query = f"{name}, {address}"
                    google_maps_uri = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(search_query)}"
                        
                    results.append({
                        "displayName": {"text": name},
                        "nationalPhoneNumber": phone,
                        "formattedAddress": address,
                        "websiteUri": website,
                        "googleMapsUri": google_maps_uri,
                    })
                
                # If we successfully parsed results, break the server loop!
                break
                
            except Exception as e:
                last_error = str(e)
                continue
                
    if not results and last_error:
        raise RuntimeError(f"All Overpass servers failed. Last error: {last_error}")
        
    return results[:max_results]



async def search_places(query: str, api_key: str, max_results: int = 60) -> list[dict]:
    """Search Google Places Text Search (New), handling pagination."""
    results = []
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.nationalPhoneNumber,places.websiteUri,places.googleMapsUri,nextPageToken",
    }
    
    async with httpx.AsyncClient(timeout=15) as client:
        page_token = None
        while len(results) < max_results:
            remaining = max_results - len(results)
            # pageSize must be between 1 and 20
            page_size = min(20, remaining)
            if page_size < 1:
                break
                
            body = {
                "textQuery": query,
                "pageSize": page_size,
            }
            if page_token:
                body["pageToken"] = page_token
                
            resp = await client.post(PLACES_TEXT_SEARCH_URL, headers=headers, json=body)
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Places API error: Status {resp.status_code} — {resp.text}"
                )
                
            data = resp.json()
            places = data.get("places", [])
            results.extend(places)
            
            page_token = data.get("nextPageToken")
            if not page_token or len(places) == 0:
                break
                
            # Short sleep to be polite before requesting next page
            import asyncio
            await asyncio.sleep(0.5)
            
    return results[:max_results]


async def find_email_on_site(website: str) -> str | None:
    """Try the homepage and a few common contact paths for an email address."""
    if not website:
        return None
    base = website.rstrip("/")
    async with httpx.AsyncClient(
        timeout=8,
        headers={"User-Agent": "Mozilla/5.0 (compatible; LeadFinder/1.0)"},
        follow_redirects=True,
    ) as client:
        for path in CONTACT_PATHS:
            url = base + path
            try:
                resp = await client.get(url)
                if resp.status_code != 200:
                    continue
                text = resp.text

                # mailto links are the most reliable source
                soup = BeautifulSoup(text, "html.parser")
                for link in soup.select('a[href^="mailto:"]'):
                    email = link["href"].replace("mailto:", "").split("?")[0].strip()
                    if EMAIL_REGEX.match(email) and not EMAIL_BLACKLIST_PATTERNS.search(email):
                        return email

                # fall back to a plain-text scan of the page
                for match in EMAIL_REGEX.finditer(text):
                    candidate = match.group(0)
                    if not EMAIL_BLACKLIST_PATTERNS.search(candidate):
                        return candidate

            except (httpx.HTTPError, Exception):
                continue
    return None


async def enrich_place_with_google(place: dict, api_key: str) -> None:
    """Use Google Places API to find missing website or phone number."""
    name = place.get("displayName", {}).get("text", "")
    address = place.get("formattedAddress", "")
    if not name or not api_key:
        return
        
    query = f"{name} {address}".strip()
    
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "places.websiteUri,places.nationalPhoneNumber",
    }
    
    body = {
        "textQuery": query,
        "pageSize": 1,
    }
    
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.post(PLACES_TEXT_SEARCH_URL, headers=headers, json=body)
            if resp.status_code == 200:
                data = resp.json()
                places_result = data.get("places", [])
                if places_result:
                    first_match = places_result[0]
                    if "websiteUri" in first_match and not place.get("websiteUri"):
                        place["websiteUri"] = first_match["websiteUri"]
                    if "nationalPhoneNumber" in first_match and not place.get("nationalPhoneNumber"):
                        place["nationalPhoneNumber"] = first_match["nationalPhoneNumber"]
        except Exception:
            pass

async def process_single_place(place: dict, api_key: str = "") -> dict:
    """Scrape email for a place. Details are already retrieved from Search (New)."""
    # Attempt enrichment if data is missing
    if api_key and (not place.get("websiteUri") or not place.get("nationalPhoneNumber")):
        await enrich_place_with_google(place, api_key)
        
    website = place.get("websiteUri")
    email = None
    if website:
        email = await find_email_on_site(website)

    if not website:
        status = "no_website"
    elif email:
        status = "has_website_with_email"
    else:
        status = "has_website_no_email_found"

    name = place.get("displayName", {}).get("text", "Unknown")
    place_id = place.get("id")
    if place_id:
        maps_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name)}&query_place_id={place_id}"
    else:
        maps_url = place.get("googleMapsUri", "")

    return {
        "name": name,
        "phone": place.get("nationalPhoneNumber", ""),
        "address": place.get("formattedAddress", ""),
        "website": website or "",
        "email": email or "",
        "status": status,
        "maps_url": maps_url,
    }
