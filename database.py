"""
Lead Finder — Database layer (async SQLite).
Stores past searches and their results so you can revisit old lead lists.
"""

import aiosqlite
import json
import os
from datetime import datetime, timezone

DB_PATH = os.getenv("LEAD_FINDER_DB", "lead_finder.db")

CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS searches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    niche       TEXT    NOT NULL,
    city        TEXT    NOT NULL,
    max_results INTEGER NOT NULL,
    created_at  TEXT    NOT NULL,
    total       INTEGER NOT NULL DEFAULT 0,
    no_website  INTEGER NOT NULL DEFAULT 0,
    has_email   INTEGER NOT NULL DEFAULT 0,
    no_email    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS leads (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    search_id      INTEGER NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
    name           TEXT    NOT NULL DEFAULT '',
    phone          TEXT    NOT NULL DEFAULT '',
    address        TEXT    NOT NULL DEFAULT '',
    website        TEXT    NOT NULL DEFAULT '',
    email          TEXT    NOT NULL DEFAULT '',
    status         TEXT    NOT NULL DEFAULT '',
    maps_url       TEXT    NOT NULL DEFAULT '',
    saved          INTEGER NOT NULL DEFAULT 0,
    ai_audit       TEXT,
    original_index INTEGER
);
"""


async def get_db() -> aiosqlite.Connection:
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.executescript(CREATE_TABLES)
    
    # Run migrations to add columns to existing DB if necessary
    try:
        await db.execute("ALTER TABLE leads ADD COLUMN saved INTEGER NOT NULL DEFAULT 0")
        await db.commit()
    except aiosqlite.OperationalError:
        pass
        
    try:
        await db.execute("ALTER TABLE leads ADD COLUMN ai_audit TEXT")
        await db.commit()
    except aiosqlite.OperationalError:
        pass
        
    try:
        await db.execute("ALTER TABLE leads ADD COLUMN original_index INTEGER")
        await db.commit()
    except aiosqlite.OperationalError:
        pass
        
    return db


async def create_search(niche: str, city: str, max_results: int) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            "INSERT INTO searches (niche, city, max_results, created_at) VALUES (?, ?, ?, ?)",
            (niche, city, max_results, datetime.now(timezone.utc).isoformat()),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def add_lead(search_id: int, lead: dict) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            """INSERT INTO leads (search_id, name, phone, address, website, email, status, maps_url, original_index)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                search_id,
                lead.get("name", ""),
                lead.get("phone", ""),
                lead.get("address", ""),
                lead.get("website", ""),
                lead.get("email", ""),
                lead.get("status", ""),
                lead.get("maps_url", ""),
                lead.get("original_index", None),
            ),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def update_search_stats(search_id: int, total: int, no_website: int, has_email: int, no_email: int):
    db = await get_db()
    try:
        await db.execute(
            "UPDATE searches SET total=?, no_website=?, has_email=?, no_email=? WHERE id=?",
            (total, no_website, has_email, no_email, search_id),
        )
        await db.commit()
    finally:
        await db.close()


async def get_all_searches():
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM searches ORDER BY id DESC")
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def get_search_with_leads(search_id: int):
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM searches WHERE id = ?", (search_id,))
        search = await cursor.fetchone()
        if not search:
            return None
        cursor = await db.execute("SELECT * FROM leads WHERE search_id = ? ORDER BY COALESCE(original_index, id) ASC", (search_id,))
        leads = await cursor.fetchall()
        return {"search": dict(search), "leads": [dict(r) for r in leads]}
    finally:
        await db.close()


async def delete_search(search_id: int):
    db = await get_db()
    try:
        await db.execute("DELETE FROM leads WHERE search_id = ?", (search_id,))
        await db.execute("DELETE FROM searches WHERE id = ?", (search_id,))
        await db.commit()
    finally:
        await db.close()


async def toggle_lead_saved(lead_id: int, saved: int):
    db = await get_db()
    try:
        await db.execute("UPDATE leads SET saved=? WHERE id=?", (saved, lead_id))
        await db.commit()
    finally:
        await db.close()


async def update_lead_audit(lead_id: int, ai_audit: str):
    db = await get_db()
    try:
        await db.execute("UPDATE leads SET ai_audit=? WHERE id=?", (ai_audit, lead_id))
        await db.commit()
    finally:
        await db.close()


async def get_saved_leads():
    db = await get_db()
    try:
        cursor = await db.execute(
            """SELECT l.*, s.niche, s.city 
               FROM leads l 
               JOIN searches s ON l.search_id = s.id 
               WHERE l.saved = 1 
               ORDER BY l.id DESC"""
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()

