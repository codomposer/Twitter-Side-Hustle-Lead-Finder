import os
import re
from functools import partial
import requests
import pandas as pd
import streamlit as st
from app.db import init_db, list_prospects, stats, recent_searches, get_setting, set_setting, update_status, mark_post_viewed, save_post_note

API = os.getenv("API_BASE_URL", "http://localhost:8000")
st.set_page_config(page_title="Side Hustle Lead Finder", page_icon="🔎", layout="wide")
init_db()

open_post_link = st.components.v2.component(
    "open_original_post",
    html='<a target="_blank" rel="noopener noreferrer">Open original post</a>',
    css="""
        a {
            color: var(--st-link-color);
            text-decoration: underline;
        }
    """,
    js="""
        export default function ({ data, parentElement, setTriggerValue }) {
            const link = parentElement.querySelector("a");
            const url = new URL(data.url);
            if (url.origin !== "https://x.com") return;
            link.href = url.href;
            link.onclick = () => setTriggerValue("opened", true);
            link.onauxclick = (event) => {
                if (event.button === 1) setTriggerValue("opened", true);
            };
        }
    """,
)

st.html("""
<style>
.st-key-search-actions button,
[class*="st-key-prospect-card-"] button {
    min-height: 1.75rem;
    padding-block: 0.125rem;
}
[class*="st-key-matching-post-"] {
    max-height: 12rem;
    overflow-y: auto;
}
</style>
""")

with st.container(gap="xxsmall"):
    st.title("Side Hustle Lead Finder")
    st.caption("Discover public X posts and review prospects.")

s = stats()
cols = st.columns(4, gap="xsmall")
for col, label, key in zip(cols, ["Prospects", "New", "Approved", "Opted in"], ["prospects", "new", "approved", "opted_in"]):
    col.metric(label, s[key])

with st.sidebar, st.container(gap="xsmall"):
    st.header("Search settings")
    queries = st.text_area("One X search query per line", value=get_setting("search_queries"), height=150)
    min_score = st.slider("Minimum interest score", 0, 100, int(get_setting("min_score", "55")))
    max_results = st.selectbox("Results per query", [10, 20, 50, 100], index=[10,20,50,100].index(int(get_setting("max_results_per_query", "50"))))

with st.sidebar, st.container(key="search-actions", horizontal=True, vertical_alignment="center", gap="xsmall"):
    save_settings = st.button("Save search settings", width="content")
    use_ai = st.toggle(
        "Use AI filtering",
        value=False,
        key="search_use_ai",
        help="Send matching posts to GPT-6 Luna for relevance screening.",
    )
    run_search = st.button("Run search now", type="primary", width="content")

if save_settings:
    set_setting("search_queries", queries)
    set_setting("min_score", str(min_score))
    set_setting("max_results_per_query", str(max_results))
    st.sidebar.success("Settings saved.")
if run_search:
    try:
        r = requests.post(f"{API}/search", params={"use_ai": use_ai}, timeout=180)
        payload = r.json()
        if payload.get("error"):
            st.sidebar.error(payload["error"])
        if payload.get("results") or not payload.get("error"):
            st.sidebar.json(payload)
    except Exception as e:
        st.sidebar.error(f"Could not reach API: {e}")

with st.container(gap="xxsmall"):
    st.subheader("Prospect review")
    st.caption("Filter by status")
    statuses = {
        "new": "New",
        "approved": "Approved",
        "rejected": "Rejected",
        "opted_in": "Opted in",
        "contacted": "Contacted",
    }
    with st.container(horizontal=True, gap="xsmall"):
        selected_statuses = {
            status for status, label in statuses.items()
            if st.checkbox(label, value=True, key=f"filter_status_{status}")
        }
        viewed_only = st.checkbox("Viewed", help="Show only posts you have opened.")
    show_unfiltered = st.checkbox("Include prospects saved without AI filtering") if use_ai else True
rows = [
    p for p in list_prospects()
    if p["status"] in selected_statuses
    and (show_unfiltered or p["ai_reviewed"])
    and (not viewed_only or p["viewed_at"])
]
if not rows:
    st.info("No matching prospects. Run a search or change the review filters.")
else:
    for p in rows:
        post_id = p["post_id"]
        with st.container(key=f"prospect-card-{p['id']}", border=True, gap="xxsmall"):
            with st.container(gap="xxsmall"):
                viewed_label = " · :green[**Viewed**]" if p["viewed_at"] else ""
                st.markdown(f"**[{p['name'] or p['username']} (@{p['username']})](https://x.com/{p['username']})** · Score: **{p['score']}/100** · Status: `{p['status']}`{viewed_label}")
                st.write(p["bio"] or "_No public bio returned_")
                dm_status = {0: "Closed to the connected account", 1: "Open to the connected account"}
                availability = dm_status.get(p["receives_your_dm"], "Availability unknown")
                st.caption(
                    f"Followers: {p['followers'] or 0} · Location: {p['location'] or 'Not listed'} · "
                    f"DMs: {availability}"
                )
                with st.container(key=f"matching-post-{p['id']}", gap=None):
                    post_text = (p["post_text"] or "").strip()
                    # Preserve line breaks without creating Markdown paragraph gaps.
                    post_text = re.sub(r"[^\S\r\n]*(?:\r?\n[^\S\r\n]*)+", "  \n", post_text)
                    st.markdown("**Matching post:** " + post_text)
                if post_id and p["post_url"]:
                    open_post_link(
                        key=f"original-post-{post_id}",
                        data={"url": p["post_url"]},
                        on_opened_change=partial(mark_post_viewed, post_id),
                    )
                reply_count = p["reply_count"]
                st.caption(f"Replies: {reply_count}" if reply_count is not None else "Replies: Unavailable")
                st.caption("Why matched: " + (p["reason"] or ""))
            with st.container(horizontal=True, gap="xxsmall"):
                if st.button("Approve", key=f"a{p['id']}"):
                    update_status(p["id"], "approved")
                    st.rerun()
                if st.button("Reject", key=f"r{p['id']}"):
                    update_status(p["id"], "rejected")
                    st.rerun()
                if post_id:
                    with st.popover("Note"):
                        with st.form(key=f"post-note-{post_id}"):
                            note = st.text_area("Post note", value=p["note"], max_chars=2000, key=f"note-text-{post_id}")
                            if st.form_submit_button("Save note"):
                                save_post_note(post_id, note.strip())
                                st.rerun()
                    if p["note"]:
                        st.text(p["note"])

st.subheader("Recent search runs")
history = recent_searches()
if history:
    st.dataframe(pd.DataFrame(history), width="stretch", hide_index=True)
else:
    st.caption("No search runs recorded.")
