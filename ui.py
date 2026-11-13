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

    scope = st.radio(
        "Search in",
        ["Latest patch", "Last N patches", "All patches", "One specific patch"],
        horizontal=True,
    )
    body_scope = {}
    if scope == "Latest patch":
        body_scope = {"last_n_patches": 1}
    elif scope == "Last N patches":
        n = st.number_input("N", min_value=2, max_value=100, value=5, step=1)
        body_scope = {"last_n_patches": int(n)}
    elif scope == "All patches":
        body_scope = {"last_n_patches": None}  # null = every patch
    else:
        version = st.text_input("Patch version (e.g. 2026.09.24)", key="ask_version")
        if version:
            body_scope = {"patch_version": version}

    top_k = st.slider("Notes to retrieve", 1, 10, 5)
    question = st.text_area("Your question")

    if st.button("Ask") and question:
        body = {"game": game, "question": question, "top_k": top_k, **body_scope}

        with st.spinner("Searching the notes and generating..."):
            try:
                r = requests.post(f"{API}/meta/ask", json=body, timeout=120)
            except requests.RequestException:
                st.error("Can't reach the API.")
                st.stop()

        if r.status_code == 200:
            data = r.json()
            searched = data["searched_patches"]
            if len(searched) == 1:
                st.caption(f"Searched patch {searched[0]}")
            else:
                st.caption(f"Searched {len(searched)} patches, from {searched[-1]} to {searched[0]}")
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
    key_i = st.text_input("API key", type="password")

    if st.button("Ingest") and content_i:
        body = {
            "game": game_i,
            "patch_version": patch_i,
            "release_date": str(date_i),
            "category": cat_i,
            "content": content_i,
        }
        r = requests.post(
            f"{API}/patches/ingest",
            json=body,
            headers={"X-API-Key": key_i},
            timeout=120,
        )
        if r.status_code == 201:
            st.success(f'Ingested {r.json()["chunks_ingested"]} chunks')
        else:
            st.error(r.text)