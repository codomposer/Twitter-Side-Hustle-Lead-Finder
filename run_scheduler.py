import os
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler
from app.db import DEFAULT_MAX_RESULTS_PER_QUERY, init_db, get_setting
from app.x_client import search_and_store, XAPIError, XSearchAccessError

load_dotenv()
init_db()

def job():
    queries = [q.strip() for q in get_setting("search_queries").splitlines() if q.strip()]
    max_results = int(get_setting("max_results_per_query", str(DEFAULT_MAX_RESULTS_PER_QUERY)))
    for query in queries:
        try:
            print(f"Searching: {query} -> {search_and_store(query, max_results)} prospects")
        except XSearchAccessError as e:
            print(f"Search stopped: {e}")
            break
        except XAPIError as e:
            print(f"Search failed for {query}: {e}")

if __name__ == "__main__":
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(job, "interval", hours=6, max_instances=1, coalesce=True)
    print("Scheduler started; first run now, then every 6 hours.")
    job()
    scheduler.start()
