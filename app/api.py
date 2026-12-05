import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from app.db import DEFAULT_MAX_RESULTS_PER_QUERY, init_db, list_prospects, stats, update_status, record_opt_in, get_setting, set_setting
from app.x_client import search_and_store, XAPIError, XSearchAccessError

app = FastAPI(title="Side Hustle Prospect Finder API", version="1.0.0")

@app.on_event("startup")
def startup():
    init_db()

class StatusUpdate(BaseModel):
    status: str

class OptInUpdate(BaseModel):
    evidence: str

class SearchConfig(BaseModel):
    queries: str
    min_score: int = 55
    max_results_per_query: int = DEFAULT_MAX_RESULTS_PER_QUERY

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/prospects")
def prospects(status: str = "All"):
    return list_prospects(status)

@app.get("/stats")
def get_stats():
    return stats()

@app.post("/prospects/{prospect_id}/status")
def set_prospect_status(prospect_id: int, body: StatusUpdate):
    allowed = {"new", "approved", "rejected", "opted_in", "contacted"}
    if body.status not in allowed:
        raise HTTPException(400, "Invalid status")
    update_status(prospect_id, body.status)
    return {"ok": True}

@app.post("/prospects/{prospect_id}/opt-in")
def opt_in(prospect_id: int, body: OptInUpdate):
    if len(body.evidence.strip()) < 8:
        raise HTTPException(400, "Record specific evidence of the user's request to be contacted.")
    record_opt_in(prospect_id, body.evidence.strip())
    return {"ok": True}

@app.get("/config")
def config():
    return {
        "queries": get_setting("search_queries"),
        "min_score": int(get_setting("min_score", "55")),
        "max_results_per_query": int(get_setting("max_results_per_query", str(DEFAULT_MAX_RESULTS_PER_QUERY)))
    }

@app.put("/config")
def save_config(body: SearchConfig):
    set_setting("search_queries", body.queries)
    set_setting("min_score", str(body.min_score))
    set_setting("max_results_per_query", str(body.max_results_per_query))
    return {"ok": True}

@app.post("/search")
def run_search(use_ai: bool = True):
    queries = [q.strip() for q in get_setting("search_queries").splitlines() if q.strip()]
    max_results = int(get_setting("max_results_per_query", str(DEFAULT_MAX_RESULTS_PER_QUERY)))
    results = []
    for query in queries:
        try:
            count = search_and_store(query, max_results, use_ai=use_ai)
            results.append({"query": query, "saved": count})
        except XSearchAccessError as e:
            return {"results": results, "error": str(e)}
        except XAPIError as e:
            results.append({"query": query, "error": str(e)})
    return {"results": results}

@app.post("/prospects/{prospect_id}/message-draft")
def message_draft(prospect_id: int):
    rows = [p for p in list_prospects() if p["id"] == prospect_id]
    if not rows:
        raise HTTPException(404, "Prospect not found")
    p = rows[0]
    if not p["opted_in"]:
        raise HTTPException(403, "No documented opt-in. Drafting a direct outreach message is disabled.")
    name = (p.get("name") or "").split(" ")[0] or "there"
    return {"draft": f"Hi {name}! Thanks for reaching out about side hustle opportunities. I'd be happy to share a little about the opportunity and answer your questions. What would you like to know?"}
