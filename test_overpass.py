import httpx
import asyncio

async def test():
    query = """
    [out:json][timeout:60];
    area["name"="Zürich"]->.searchArea;
    (
      node[~"sport|leisure"~"yoga",i](area.searchArea);
      way[~"sport|leisure"~"yoga",i](area.searchArea);
    );
    out center;
    """
    
    headers = {
        "User-Agent": "LeadFinder/1.0 (contact: info@leadfinder.local)",
        "Accept": "*/*"
    }
    
    url = "https://overpass-api.de/api/interpreter"
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, data={"data": query}, headers=headers)
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            print("SUCCESS")
            elements = resp.json().get('elements', [])
            print(f"Found {len(elements)} places")
        else:
            print(resp.text)

asyncio.run(test())
