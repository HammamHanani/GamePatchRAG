from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
from sentence_transformers import SentenceTransformer
from fastapi import FastAPI, HTTPException, Request, status


from rag import ingest_patch 
from schemas import IngestRequest, IngestResponse
import logging
import os
import secrets
from fastapi import Depends, Security
from fastapi.security import APIKeyHeader

import ollama

from rag import generate_answer, ingest_patch, latest_patch, retrieve, select_patches
from schemas import AskRequest, IngestRequest, IngestResponse, QueryResponse, Source

logger = logging.getLogger(__name__)

COLLECTION = "armoury"
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(key: str | None = Security(api_key_header)):
    expected = os.environ.get("INGEST_API_KEY")
    if not expected:
        raise HTTPException(status_code=503, detail="Ingest is disabled: no API key configured on the server.")
    if key is None or not secrets.compare_digest(key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup: runs once ---
    app.state.model = SentenceTransformer("all-MiniLM-L6-v2")
    app.state.client = QdrantClient(path="./qdrant_storage")
    app.state.llm = ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
    if not app.state.client.collection_exists(COLLECTION):
        app.state.client.create_collection(
            COLLECTION,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE),
        )
    yield
    # --- shutdown: runs once ---
    app.state.client.close()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health(request: Request):
    count = request.app.state.client.count(COLLECTION, exact=True).count
    return {"status": "ok", "points": count}

@app.post("/patches/ingest", response_model=IngestResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_key)])
def ingest(payload: IngestRequest, request: Request):
    state = request.app.state
    count = ingest_patch(state.client, state.model, COLLECTION, payload)
    if count == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Content has no ingestible lines (use '- ' bullet lines).",
        )
    return IngestResponse(
        game=payload.game,
        patch_version=payload.patch_version,
        category=payload.category,
        chunks_ingested=count,
    )
@app.get("/whoami")
def mew(request : Request):
    return {
         "method": request.method,
        "path": request.url.path,
        "user_agent": request.headers.get("user-agent"),
    } 

##           LAST STEP NEW ENDPOINT

@app.post("/meta/ask", response_model=QueryResponse)
def ask(payload: AskRequest, request: Request):
    state = request.app.state

    patches = select_patches(
        state.client, COLLECTION, payload.game, payload.patch_version, payload.last_n_patches
    )
    if not patches:
        detail = f"No patches ingested for game '{payload.game}'."
        if payload.patch_version:
            detail = f"Patch {payload.patch_version} not found for game '{payload.game}'."
        raise HTTPException(status_code=404, detail=detail)

    hits = retrieve(state.client, state.model, COLLECTION, payload, patches)
    if not hits:
        raise HTTPException(
            status_code=404,
            detail=f"No notes found for {payload.game} in the searched patches.",
        )

    try:
        answer = generate_answer(state.llm, payload.question, hits)
    except Exception:
        logger.exception("LLM call failed")
        raise HTTPException(status_code=503, detail="The language model is unavailable. Is Ollama running?")

    return QueryResponse(
        answer=answer,
        game=payload.game,
        searched_patches=patches,
        sources=[
            Source(
                text=h.payload["text"],
                category=h.payload["category"],
                patch_version=h.payload["patch_version"],
                score=h.score,
            )
            for h in hits
        ],
    )