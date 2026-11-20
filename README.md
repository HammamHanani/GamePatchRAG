# Patchdock: Patch Notes & Meta RAG Engine

Ask questions about a competitive game's patches and get answers grounded in the **real patch notes**, with the patch version always respected. Patch notes are pulled automatically from Steam's public news API.

![demo](docs/image.png)

## Why it's version-aware

Embeddings capture *topic*, not *recency*, so "what's the AK-47 like now?" can match an old patch just as well as the newest one. Patchdock handles this with metadata instead of hoping the model guesses:

- every chunk is stored with `game`, `patch_version`, `release_date` and `category`
- "latest patch" is decided by `release_date`, not by comparing version strings
- Qdrant filters the search to the patches you choose **before** ranking
- the model sees each note's patch and release date and is told that, if notes conflict, the newest patch is the current state

### Search scope

| Scope | Use it for |
| --- | --- |
| **Latest patch** (default) | "What changed recently?" |
| **Last N patches** | Recent history, e.g. the last 5 patches |
| **All patches** | Topic questions ("What changed in Rush mode?") where you don't know which patch |
| **One specific patch** | Exact lookups, e.g. `2026.09.24` |

If the answer isn't in the searched notes, the model says "I don't know" instead of making something up.

## Plain LLM vs RAG

Same model (llama3.2), same questions, with and without the patch notes.

| Question | Plain llama3.2 | Patchdock (RAG) |
| --- | --- | --- |
| What changed in the latest update? | Claims CS2 "has not been officially announced" | Lists the 4 changes of patch 2026.11.19 |
| What changed in Retakes mode (patch 2026.11.05)? | "I don't have information" | Instant defuse, shorter freeze time and restart delay, with patch and date |
| What can you do with pet chickens? | "I'm not familiar with a game called CS2" | Ping a chicken in freeze time to request a trick (2026.11.05) |
| What was fixed about silent reloads? | Deflects, asks for context | 3 fixes from 3 patches, plus when it was introduced |
| Who won the Cologne 2026 Major? | Refuses, then guesses it's a snooker tournament | "I don't know" (searched 24 patches) |

The plain model never answered correctly. The RAG answers from the notes, names the patch each change came from, combines several patches in one answer, and refuses when the notes have nothing.

## Stack

FastAPI, Pydantic V2, Qdrant (disk-persisted), sentence-transformers (`all-MiniLM-L6-v2`, 384 dims, cosine), Ollama (`llama3.2`), Streamlit, Docker Compose.

## Run it

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
# edit .env: set INGEST_API_KEY to a long random value
docker compose up -d
docker compose exec ollama ollama pull llama3.2     # first time only
docker compose run --rm app python pipeline.py --count 30
```

- UI: http://localhost:8501
- API docs: http://localhost:8000/docs

## Data pipeline

`pipeline.py` runs on demand: **fetch** (Steam news API, Valve's announcements for CS2) → **filter** (keep only "Counter-Strike 2 Update" posts) → **clean** (strip Steam BBCode, split into sections) → **ingest** (through the API's own `POST /patches/ingest`, so validation and ids are reused).

- `--dry-run` prints what would be ingested without sending anything
- re-running is safe: ids are deterministic, so the same patch and category are overwritten, not duplicated
- patch versions are the release date (CS2 notes have no version number), e.g. `2026.11.11`
- section headings are kept inside each chunk (`Rush: ...`), which is what lets a question about a mode find its lines

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `POST /patches/ingest` | Chunk, embed and store one category of a patch. **Requires the `X-API-Key` header** |
| `POST /meta/ask` | Public. Answer a question from the retrieved notes. Body: `question`, `game`, optional `last_n_patches` (default 1, `null` = all), `patch_version`, `category`, `top_k` |
| `GET /health` | Status check |

## Design decisions

- **Metadata filters, not embeddings, for versions.** Exact-match filters on `game`, `patch_version` and `category`.
- **Deterministic ids** (uuid5 of game, patch, category and index): re-ingesting never duplicates, and different patches never overwrite each other.
- **Heading-prefixed chunks.** One line per chunk, prefixed with its section heading, so a line like "Added a better description of the rules" still knows it belongs to Rush.
- **Write endpoint is protected.** Ingest needs an `X-API-Key` header, compared in constant time (`secrets.compare_digest`). The key comes from an environment variable (`.env`, never committed). If the server has no key configured, ingest returns 503 instead of running open. Asking questions stays public.
- **Clear failure modes.** `404` when there is nothing to search, `422` for invalid input, `503` when the LLM is down.

## Known limitations

- A single shared API key is enough for a demo; a real deployment would use per-user keys or OAuth, plus rate limiting on `/meta/ask`.
- The Valve feed's format is not guaranteed; the cleaner was written against the feed as of November 2026.
- Categories are coarse: Valve files most weapon changes under "Gameplay", so they land in `mechanics`.
- A small local model (llama3.2) can mix up lines when many are retrieved; the number of retrieved notes is adjustable in the UI.

## Data source

Patch notes come from Valve's public Steam news feed for Counter-Strike 2. They belong to Valve; this project is for learning and is not affiliated with Valve.