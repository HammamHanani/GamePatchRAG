import os

import requests
import streamlit as st

# Inside Docker, "localhost" would be the UI container itself, so this comes from an env var.
API = os.environ.get("API_URL", "http://localhost:8000")

st.set_page_config(page_title="Patch Meta Assistant", page_icon="🎮")
st.title("🎮 Patch Notes & Meta Assistant")
st.caption("Version-aware RAG: answers come only from the patch notes you ingested.")

ask_tab, ingest_tab = st.tabs(["Ask", "Ingest"])

with ask_tab:
    game = st.text_input("Game", "cs2", key="ask_game")
    version = st.text_input("Patch version (empty = latest)", key="ask_version")
    question = st.text_area("Your question")

    if st.button("Ask") and question:
        body = {"game": game, "question": question}
        if version:
            body["patch_version"] = version

        with st.spinner("Searching the notes and generating..."):
            try:
                r = requests.post(f"{API}/meta/ask", json=body, timeout=120)
            except requests.RequestException:
                st.error("Can't reach the API.")
                st.stop()

        if r.status_code == 200:
            data = r.json()
            st.subheader("Answer")
            st.write(data["answer"])
            st.subheader("Sources")
            for s in data["sources"]:
                label = f'{s["category"]} · patch {s["patch_version"]} · score {s["score"]:.2f}'
                with st.expander(label):
                    st.write(s["text"])
        else:
            st.error(r.json().get("detail", r.text))

with ingest_tab:
    game_i = st.text_input("Game", "cs2", key="ing_game")
    patch_i = st.text_input("Patch version", "1.41.0")
    date_i = st.date_input("Release date")
    cat_i = st.text_input("Category", "weapons")
    content_i = st.text_area("Patch notes", height=200)

    if st.button("Ingest") and content_i:
        body = {
            "game": game_i,
            "patch_version": patch_i,
            "release_date": str(date_i),
            "category": cat_i,
            "content": content_i,
        }
        r = requests.post(f"{API}/patches/ingest", json=body, timeout=120)
        if r.status_code == 201:
            st.success(f'Ingested {r.json()["chunks_ingested"]} chunks')
        else:
            st.error(r.text)