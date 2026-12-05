import os
import sqlite3
from pathlib import Path

DB_PATH = os.getenv("DATABASE_PATH", "data/prospects.db")
DEFAULT_MAX_RESULTS_PER_QUERY = 10

def connect():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS prospects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            x_user_id TEXT UNIQUE,
            username TEXT NOT NULL,
            name TEXT,
            bio TEXT,
            location TEXT,
            followers INTEGER,
            receives_your_dm INTEGER,
            post_text TEXT,
            reply_count INTEGER,
            ai_reviewed INTEGER NOT NULL DEFAULT 0,
            post_id TEXT UNIQUE,
            post_created_at TEXT,
            post_url TEXT,
            score INTEGER DEFAULT 0,
            reason TEXT,
            status TEXT DEFAULT 'new',
            opted_in INTEGER DEFAULT 0,
            opt_in_evidence TEXT,
            contacted_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL,
            result_count INTEGER DEFAULT 0,
            ran_at TEXT DEFAULT CURRENT_TIMESTAMP,
            outcome TEXT
        );
        CREATE TABLE IF NOT EXISTS post_reviews (
            post_id TEXT PRIMARY KEY NOT NULL,
            viewed_at TEXT,
            note TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)
        # Serialize the schema check across API, dashboard, and scheduler startup.
        c.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in c.execute("PRAGMA table_info(prospects)")}
        if "receives_your_dm" not in columns:
            c.execute("ALTER TABLE prospects ADD COLUMN receives_your_dm INTEGER")
        if "reply_count" not in columns:
            c.execute("ALTER TABLE prospects ADD COLUMN reply_count INTEGER")
        if "ai_reviewed" not in columns:
            c.execute("ALTER TABLE prospects ADD COLUMN ai_reviewed INTEGER NOT NULL DEFAULT 0")
        defaults = {
            "search_queries": '"looking for a side hustle" OR "extra income" OR "second income"\n"looking for additional income"\n"side hustle ideas" OR "side business"\n"flexible income opportunity"',
            "min_score": "55",
            "max_results_per_query": str(DEFAULT_MAX_RESULTS_PER_QUERY)
        }
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))

def get_setting(key, default=""):
    with connect() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

def set_setting(key, value):
    with connect() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

def upsert_prospect(p):
    with connect() as c:
        c.execute("""
        INSERT INTO prospects
        (x_user_id,username,name,bio,location,followers,receives_your_dm,post_text,post_id,
         post_created_at,post_url,score,reason,reply_count,ai_reviewed)
        VALUES (:x_user_id,:username,:name,:bio,:location,:followers,:receives_your_dm,:post_text,
                :post_id,:post_created_at,:post_url,:score,:reason,:reply_count,:ai_reviewed)
        ON CONFLICT(x_user_id) DO UPDATE SET
          username=excluded.username, name=excluded.name, bio=excluded.bio,
          location=excluded.location, followers=excluded.followers,
          receives_your_dm=excluded.receives_your_dm,
          post_text=excluded.post_text, post_id=excluded.post_id,
          post_created_at=excluded.post_created_at, post_url=excluded.post_url,
          reply_count=excluded.reply_count, ai_reviewed=excluded.ai_reviewed,
          score=MAX(prospects.score,excluded.score), reason=excluded.reason,
          updated_at=CURRENT_TIMESTAMP
        """, {"receives_your_dm": None, "reply_count": None, "ai_reviewed": 0, **p})

def list_prospects(status=None):
    query = """
        SELECT prospects.*, post_reviews.viewed_at, COALESCE(post_reviews.note, '') AS note
        FROM prospects
        LEFT JOIN post_reviews ON post_reviews.post_id = prospects.post_id
    """
    params = ()
    if status and status != "All":
        query += " WHERE prospects.status = ?"
        params = (status,)
    with connect() as c:
        rows = c.execute(query + " ORDER BY prospects.score DESC, prospects.created_at DESC", params)
        return [dict(r) for r in rows]

def mark_post_viewed(post_id):
    with connect() as c:
        c.execute("""
            INSERT INTO post_reviews (post_id, viewed_at) VALUES (?, CURRENT_TIMESTAMP)
            ON CONFLICT(post_id) DO UPDATE SET viewed_at = COALESCE(
                post_reviews.viewed_at, excluded.viewed_at
            )
        """, (post_id,))

def save_post_note(post_id, note):
    with connect() as c:
        c.execute("""
            INSERT INTO post_reviews (post_id, note) VALUES (?, ?)
            ON CONFLICT(post_id) DO UPDATE SET note = excluded.note
        """, (post_id, note))

def update_status(pid, status):
    with connect() as c:
        c.execute("UPDATE prospects SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, pid))

def record_opt_in(pid, evidence):
    with connect() as c:
        c.execute("""UPDATE prospects SET opted_in=1, opt_in_evidence=?, status='opted_in',
                   updated_at=CURRENT_TIMESTAMP WHERE id=?""", (evidence, pid))

def log_search(query, count, outcome="ok"):
    with connect() as c:
        c.execute("INSERT INTO searches(query,result_count,outcome) VALUES(?,?,?)", (query, count, outcome))

def recent_searches(limit=30):
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM searches ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

def stats():
    with connect() as c:
        return {
            "prospects": c.execute("SELECT COUNT(*) FROM prospects").fetchone()[0],
            "new": c.execute("SELECT COUNT(*) FROM prospects WHERE status='new'").fetchone()[0],
            "approved": c.execute("SELECT COUNT(*) FROM prospects WHERE status='approved'").fetchone()[0],
            "opted_in": c.execute("SELECT COUNT(*) FROM prospects WHERE opted_in=1").fetchone()[0],
        }
