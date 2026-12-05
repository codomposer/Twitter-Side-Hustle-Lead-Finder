# X Side Hustle Prospect Finder

A starter web dashboard + Python API for discovering public X posts expressing interest in side hustles, scoring relevance, and manually reviewing prospects.

## Important compliance design

This app does **not** send unsolicited DMs, automated replies, follows, likes, or mentions. A public post expressing interest in a side hustle is not consent to receive a DM. The app records evidence of a user's explicit request to be contacted before enabling a message draft. Actual sending is intentionally not implemented in this starter; use X's permitted, user-initiated conversation flow and re-check current X policies before adding any write action.

## Requirements

- Python 3.11+
- X Developer account and an app with API access to recent search
- X API app-only Bearer Token
- Docker optional

Recent Search searches the last seven days. The scheduler runs every six hours and deduplicates users in SQLite. API access, rate limits, and pricing depend on the X developer plan.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set X_BEARER_TOKEN
# Set OPENAI_API_KEY to enable prospect search with AI relevance filtering
```

Terminal 1:

```bash
uvicorn app.api:app --reload --env-file .env
```

Terminal 2:

```bash
streamlit run dashboard.py
```

Open http://localhost:8501

Terminal 3 (optional scheduled searching):

```bash
python run_scheduler.py
```

The scheduler runs once immediately and then every six hours. Do not run it alongside another scheduler instance for the same database.

## Docker

```bash
cp .env.example .env
# Edit .env
docker compose up --build
```

Dashboard: http://localhost:8501  
API docs: http://localhost:8000/docs

## Search query configuration

If X returns `403 client-not-enrolled`, check that your app has access to Recent Search in the [X Developer Console](https://console.x.com/) and is attached to a Project if required. Set `X_BEARER_TOKEN` in `.env` to that app's app-only Bearer Token. Restart the API and any running scheduler after editing `.env`. For Docker, apply the new environment with `docker compose up -d --force-recreate api scheduler`.

Edit queries in the dashboard, one query per line. Recent Search supports X operators such as exact phrases, OR, lang:en, -is:retweet, and others supported by your API access. Keep queries within X's current query limits.

Each search requests one page per non-empty query. New databases default to 10 results per query, the minimum X allows for Recent Search. To lower usage in an existing database, set **Results per query** to **10** and click **Save search settings**. For fewer requests, keep only the most useful query lines. The scheduler uses the same saved limit.

Search requests use `sort_order=relevancy` so X ranks matches within the seven-day Recent Search window before the app applies AI filtering.

The app requests expanded author profiles and uses full long-form post text when X returns it. For DM eligibility relative to your X account, optionally set `X_USER_ACCESS_TOKEN` to an OAuth 2.0 user access token with `tweet.read` and `users.read`, then restart the API and any running scheduler. This takes precedence over `X_BEARER_TOKEN`. Replace the user token when it expires. If X omits `receives_your_dm`, the dashboard shows **Availability unknown**.

To compare a terminal request with the app, request the optional fields explicitly:

```powershell
xurl '/2/tweets/search/recent?query=from%3AXDevelopers&max_results=10&sort_order=relevancy&tweet.fields=author_id,created_at,note_tweet,public_metrics&expansions=author_id&user.fields=name,username,description,location,public_metrics,receives_your_dm'
```

## Scoring

With **Use AI filtering** enabled, each non-empty page of usable search results is sent to OpenAI's `gpt-6-luna` in one request. The model receives post IDs and public text and selects posts expressing personal interest in earning supplemental income. Set `OPENAI_API_KEY` in `.env` and restart the API and any running scheduler to use filtering. Turn the toggle off before running a manual search to save matching posts without an OpenAI call. With AI filtering enabled, use **Include prospects saved without AI filtering** to see those records. Scheduled searches use AI filtering.

The dashboard displays X's public reply count when available. It counts replies rather than unique participants.

The included transparent keyword scorer is a baseline, not a claim about a person's intent. It uses only the matched public post and public bio. Review the original post and profile manually before approving. Do not infer sensitive traits or use protected/private data.

## Data

SQLite file: `data/prospects.db`. Keep it private, restrict access, set a retention period, and delete records that are no longer needed. Add authentication and HTTPS before exposing this dashboard to the internet.

## Production hardening checklist

- Add login, role-based access, CSRF protection, HTTPS, and secret management.
- Use PostgreSQL for multi-user deployment.
- Add request retries/backoff and monitor X API rate limits.
- Add a retention/deletion workflow and audit log.
- Validate API plan permissions and current X developer terms.
- Do not add automated outreach unless X policy and recipient opt-in requirements are met.
