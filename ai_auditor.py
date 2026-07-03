import io
import os
import asyncio
import httpx
from markitdown import MarkItDown

async def scrape_homepage_snippet(website: str) -> dict:
    """
    Scrape the homepage of a website and convert it to markdown using MarkItDown.
    """
    if not website:
        return {"error": "No website URL provided."}
    
    # Ensure scheme is present
    url = website.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "https://" + url

    try:
        md = MarkItDown()
        # MarkItDown.convert can perform a blocking GET request internally,
        # so we run it in a separate thread to keep the event loop responsive.
        result = await asyncio.to_thread(md.convert, url)
        return {
            "title": result.title or "",
            "markdown_content": result.text_content or ""
        }
    except Exception as e:
        return {"error": str(e)}

async def generate_audit_with_gemini(business_info: dict, site_info: dict, api_key: str) -> str:
    """
    Generate a website audit and personalized outreach email using Gemini API.
    """
    if not api_key:
        return "### AI Audit Error\n\nFailed to generate audit: GEMINI_API_KEY is not configured."

    # Construct the prompt
    prompt = f"""You are an expert digital marketing consultant and web auditor. Your task is to perform an audit of a business's online presence and draft a personalized outreach email pitching web design/SEO improvements.

Here is the business information:
Name: {business_info.get('name', 'N/A')}
Niche: {business_info.get('niche', 'N/A')}
City: {business_info.get('city', 'N/A')}
Phone: {business_info.get('phone', 'N/A')}
Address: {business_info.get('address', 'N/A')}
Website: {business_info.get('website', 'N/A')}

Here is the scraped homepage content of their website (in Markdown format):
---
Title: {site_info.get('title', 'N/A')}
Content:
{site_info.get('markdown_content', 'No content scraped or no website available.')}
---

If the business does not have a website, evaluate based on the fact they have no website.

Generate a comprehensive audit. You MUST follow this exact structure and formatting:

### 🌟 Online Presence Rating
[X]/10. [Provide a 3-4 sentence detailed justification of the rating. If they have a website, rate it out of 10 and critique the design, speed, and usability based on the content. If they have no website, the rating should be 1/10 to 3/10 and justify why a website is critical for their niche.]

### 🔍 Key Areas for Improvement
* **[Area 1 name]:** [Detailed explanation of what is lacking or can be improved (e.g. mobile responsiveness, calls to action, SEO, social links, contact forms, or lack of online presence entirely)]
* **[Area 2 name]:** [Detailed explanation]
* **[Area 3 name]:** [Detailed explanation]
* **[Area 4 name]:** [Detailed explanation]

### 💡 Suggested Action Items
* **[Action Item 1 name]:** [Concrete action step to resolve improvement area 1]
* **[Action Item 2 name]:** [Concrete action step to resolve improvement area 2]
* **[Action Item 3 name]:** [Concrete action step to resolve improvement area 3]
* **[Action Item 4 name]:** [Concrete action step to resolve improvement area 4]

### 📧 Personalized Outreach Email
Subject: [Engaging, relevant, and short subject line. No clickbait or corporate jargon. Mention the business name or a key opportunity.]

Dear [Business Name] Team / Sehr geehrte(s) [Business Name] Team (or appropriate local greeting),

[Draft a highly personalized, direct, and warm outreach email adhering to these instructions:
1. LANGUAGE & COUNTRY SPELLING: Determine the business location (e.g., from City: {business_info.get('city', 'N/A')}, Address, or Phone). If the business is in a German-speaking country (Germany, Switzerland, Austria), the email MUST be written in natural, fluent, professional German using the polite "Sie" form (e.g., "Ihre Webseite").
   - CRITICAL SWISS SPELLING: If the business is in Switzerland, never use the letter "ß" anywhere in the email (e.g., write "Grüssen", "gross", "schön" instead of using "ß" - replace all "ß" with "ss"). However, you MUST still use standard German umlauts (ä, ö, ü) correctly (e.g., write "umständlich", "Menü", "regelmässig").
2. STRUCTURE & LENGTH: Keep the email strictly to 2 short paragraphs (maximum 3-4 sentences total, excluding greeting/signature):
   - Paragraph 1: A brief, genuine personalized observation/compliment, immediately followed by pointing out exactly ONE single, concrete problem (e.g., "I noticed your menus are currently PDFs which is tricky to read on mobile"). Do NOT mention any secondary ideas like Google SEO, search rankings, or loading speeds, as they dilute the main point.
   - Paragraph 2: One low-friction offer to send a free visual mockup or draft of the solution to that specific problem, asking if they'd be open to seeing it (e.g., "Soll ich Ihnen einen kurzen Entwurf zuschicken, wie das aussehen könnte?").
3. PERSONA & TONE: Write as a helpful local professional or freelance web designer. Do NOT call yourself a "digital marketing consultant", "web auditor", or sound corporate. Use a warm, natural, and helpful tone.
4. DISCOVERY PHRASING: Always phrase how you found their website naturally (e.g., "ich bin kürzlich auf Ihre Webseite gestossen" / "I recently came across your website"). Never write that you visit their website regularly or know them well, which can sound insincere or creepy.
5. NO FAKE FLATTERY: Avoid excessive compliments or insincere flattery. Get straight to the point.
6. NO CALL/MEETING REQUESTS: Do NOT ask for a phone call, meeting, or a 15-minute chat. The first email only sells the mockup/draft, not a meeting.]

Best regards, / Mit freundlichen Grüssen,

[Your Name] | Web Design
"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ]
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(url, json=payload, headers={"Content-Type": "application/json"})
            if resp.status_code == 200:
                data = resp.json()
                try:
                    return data["candidates"][0]["content"]["parts"][0]["text"]
                except (KeyError, IndexError):
                    return f"### AI Audit Error\n\nFailed to parse Gemini response: {resp.text}"
            else:
                return f"### AI Audit Error\n\nGemini API returned status {resp.status_code}: {resp.text}"
        except Exception as e:
            return f"### AI Audit Error\n\nFailed to contact Gemini API: {str(e)}"
