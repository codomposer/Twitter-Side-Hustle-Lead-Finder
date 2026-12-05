import os
import requests
from app.relevance import RelevanceError, relevant_post_ids

BASE = "https://api.x.com/2"

class XAPIError(Exception):
    pass

class XSearchAccessError(XAPIError):
    pass

def recent_search(query, max_results=50):
    user_token = os.getenv("X_USER_ACCESS_TOKEN")
    token = user_token or os.getenv("X_BEARER_TOKEN")
    if not token:
        raise XSearchAccessError("Set X_BEARER_TOKEN in .env and restart the API service.")
    params = {
        "query": f"({query}) -is:retweet",
        "max_results": max(10, min(int(max_results), 100)),
        "sort_order": "relevancy",
        "tweet.fields": "author_id,created_at,note_tweet,public_metrics",
        "expansions": "author_id",
        "user.fields": "name,username,description,location,public_metrics,receives_your_dm",
    }
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE}/tweets/search/recent", params=params, headers=headers, timeout=30)
    if response.status_code == 401:
        if user_token:
            raise XSearchAccessError(
                "X rejected X_USER_ACCESS_TOKEN for Recent Search. Renew the user access token "
                "or unset it to use X_BEARER_TOKEN, then restart the search services."
            )
        raise XSearchAccessError(
            "X rejected the API's bearer token for Recent Search (401 Unauthorized). "
            "Set X_BEARER_TOKEN to the current app-only bearer token, restart the API, "
            "and verify access with GET /2/tweets/search/recent."
        )
    if response.status_code == 403:
        try:
            problem = response.json()
        except ValueError:
            problem = None
        if isinstance(problem, dict) and problem.get("reason") == "client-not-enrolled":
            raise XSearchAccessError(
                "X denied Recent Search access for this app (403 client-not-enrolled). "
                "In the [X Developer Console](https://console.x.com/), use an app with "
                "Recent Search access and attach it to a Project if your console requires one. "
                "Set X_BEARER_TOKEN in .env to that app's bearer token and restart the API service."
            )
    if response.status_code >= 400:
        raise XAPIError(f"X API returned {response.status_code}: {response.text[:600]}")
    return response.json()

def search_and_store(query, max_results=50, *, use_ai=True):
    from app.db import upsert_prospect, log_search
    from app.scoring import score_prospect
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if use_ai and not api_key:
        raise XSearchAccessError(
            "Set OPENAI_API_KEY in .env and restart the API to use AI filtering, "
            "or turn off Use AI filtering before running a manual search."
        )
    payload = recent_search(query, max_results)
    users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
    posts = payload.get("data", [])
    candidates = []
    for post in posts:
        user = users.get(post.get("author_id"), {})
        if not user.get("username") or not post.get("id"):
            continue
        long_post = post.get("note_tweet") or post.get("note_post") or {}
        post_text = long_post.get("text") or post.get("text", "")
        candidates.append((post, user, post_text))
    if posts and not candidates:
        raise XAPIError(
            "X returned posts without usable author profiles. Expected data[].author_id "
            "and matching includes.users from expansions=author_id."
        )
    relevant_ids = None
    if use_ai:
        try:
            relevant_ids = relevant_post_ids(
                [{"id": post["id"], "text": post_text} for post, _, post_text in candidates], api_key
            )
        except RelevanceError as exc:
            raise XSearchAccessError(str(exc)) from exc
    saved = 0
    for post, user, post_text in candidates:
        post_id = post["id"]
        if relevant_ids is not None and post_id not in relevant_ids:
            continue
        username = user["username"]
        bio = user.get("description", "")
        score, reason = score_prospect(post_text, bio)
        metrics = user.get("public_metrics") or {}
        receives_dm = user.get("receives_your_dm")
        upsert_prospect({
            "x_user_id": user.get("id"),
            "username": username,
            "name": user.get("name", ""),
            "bio": bio,
            "location": user.get("location", ""),
            "followers": metrics.get("followers_count", 0),
            "receives_your_dm": receives_dm if isinstance(receives_dm, bool) else None,
            "post_text": post_text,
            "reply_count": (post.get("public_metrics") or {}).get("reply_count"),
            "ai_reviewed": int(use_ai),
            "post_id": post_id,
            "post_created_at": post.get("created_at", ""),
            "post_url": f"https://x.com/{username}/status/{post_id}",
            "score": score,
            "reason": reason
        })
        saved += 1
    log_search(query, saved)
    return saved
