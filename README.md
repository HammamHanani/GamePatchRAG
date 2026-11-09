# Patchdock: Patch Notes & Meta RAG Engine

Ask questions about a competitive game's patches and get answers grounded in the real patch notes, with the patch version always respected.

![demo](docs/demo.png)   <!-- screenshot of the Streamlit UI -->

## Why it's version-aware
Embeddings capture topic, not recency. So "latest patch" comes from metadata (`release_date`) and Qdrant filters by game, patch and category, instead of hoping the model guesses.

## Stack
FastAPI, Pydantic V2, Qdrant (disk-persisted), sentence-transformers (all-MiniLM-L6-v2), Ollama (llama3.2), Streamlit, Docker Compose.

## Run it
    docker compose up -d
    docker exec -it patchdock-ollama-1 ollama pull llama3.2
- API docs: http://localhost:8000/docs
- UI: http://localhost:8501

## Endpoints
- `POST /patches/ingest`: chunk, embed and store a patch's notes
- `POST /meta/ask`: answer a question from the retrieved notes (defaults to the latest patch)

## Design decisions
- [your notes: deterministic ids, exact-match filters, 404/503 handling]

## Known limitations / next
- [e.g. ingest endpoint is unauthenticated, planned API key]