"""
Quick script to run the built-in AI auditor against aberen.ch
and save the result to a file for comparison.
"""
import asyncio
import os
import sys
from dotenv import load_dotenv
from ai_auditor import scrape_homepage_snippet, generate_audit_with_gemini

load_dotenv()

# Fix Windows console encoding for emoji
sys.stdout.reconfigure(encoding='utf-8')

async def main():
    url = "https://aberen.ch/"
    
    print("=" * 60)
    print("STEP 1: Scraping homepage with MarkItDown...")
    print("=" * 60)
    site_info = await scrape_homepage_snippet(url)
    
    if "error" in site_info:
        print(f"Scrape error: {site_info['error']}")
        return
    
    print(f"Title: {site_info.get('title', 'N/A')}")
    print(f"Markdown length: {len(site_info.get('markdown_content', ''))} chars")
    
    print("\n" + "=" * 60)
    print("STEP 2: Calling Gemini API for audit...")
    print("=" * 60)
    
    business_info = {
        "name": "Spiisbeiz Aberen",
        "niche": "Restaurant",
        "city": "Stäfa, Zürich",
        "phone": "+41 44 926 11 31",
        "address": "Aberenstrasse 36, 8712 Stäfa ZH",
        "website": url,
    }
    
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    audit = await generate_audit_with_gemini(business_info, site_info, gemini_key)
    
    # Save to file to avoid encoding issues
    output_file = "audit_result.md"
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(audit)
    
    print(f"\nAudit saved to {output_file}")
    print("\n" + "=" * 60)
    print("BUILT-IN AI AUDIT RESULT:")
    print("=" * 60)
    print(audit)

if __name__ == "__main__":
    asyncio.run(main())
