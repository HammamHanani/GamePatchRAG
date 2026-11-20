import uuid

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue, PointStruct


def chunk_patch_notes(text):
    chunks = []
    heading = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("##"):
            heading = line[2:].strip()
        elif line.startswith("-"):
            change = line[1:].strip()
            chunks.append(f"{heading}: {change}" if heading else change)
    return chunks


def ingest_patch(client, model, collection, req):
    chunks = chunk_patch_notes(req.content)
    if not chunks:
        return 0

    vectors = model.encode(chunks)
    points = []
    for i, (chunk, vector) in enumerate(zip(chunks, vectors)):
        key = f"{req.game}|{req.patch_version}|{req.category}|{i}"
        points.append(
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, key)),
                vector=vector.tolist(),
                payload={
                    "game": req.game,
                    "patch_version": req.patch_version,
                    "release_date": req.release_date.isoformat(),
                    "category": req.category,
                    "text": chunk,
                },
            )
        )
    client.upsert(collection, points=points)
    return len(points)

#                                   LAST STEP ADDED CODE:


def latest_patch(client, collection, game):
    points, _ = client.scroll(
        collection,
        scroll_filter=Filter(must=[FieldCondition(key="game", match=MatchValue(value=game))]),
        limit=10_000,
        with_payload=["patch_version", "release_date"],
    )
    if not points:
        return None
    newest = max(points, key=lambda p: p.payload["release_date"])
    return newest.payload["patch_version"]


#                                   NEW: SEARCH SCOPE (latest / last N / all)


def list_patches(client, collection, game):
    """Distinct patch versions of a game, newest first (sorted by release_date)."""
    points, _ = client.scroll(
        collection,
        scroll_filter=Filter(must=[FieldCondition(key="game", match=MatchValue(value=game))]),
        limit=10_000,
        with_payload=["patch_version", "release_date"],
    )
    dates = {p.payload["patch_version"]: p.payload["release_date"] for p in points}
    return sorted(dates, key=lambda v: dates[v], reverse=True)


def select_patches(client, collection, game, patch_version, last_n):
    """Which patches to search.

    - an exact patch_version wins
    - last_n = N  -> the N newest patches (1 = latest only)
    - last_n = None -> every patch
    Returns [] if the game has no data (or the exact patch does not exist).
    """
    patches = list_patches(client, collection, game)
    if patch_version:
        return [patch_version] if patch_version in patches else []
    if last_n is None:
        return patches
    return patches[:last_n]


def retrieve(client, model, collection, req, patch_versions):
    conditions = [
        FieldCondition(key="game", match=MatchValue(value=req.game)),
        FieldCondition(key="patch_version", match=MatchAny(any=patch_versions)),
    ]
    if req.category:
        conditions.append(FieldCondition(key="category", match=MatchValue(value=req.category.value)))

    query = model.encode(req.question).tolist()
    return client.query_points(
        collection, query=query, query_filter=Filter(must=conditions), limit=req.top_k
    ).points


def generate_answer(llm, question, hits):
    context = "\n".join(
        f"- [patch {h.payload['patch_version']}, released {h.payload['release_date']}] {h.payload['text']}"
        for h in hits
    )
    system_prompt = (
        "You answer questions about video game patch notes. "
        "Use ONLY the notes provided. "
        "If the answer is not in the notes, say you don't know. "
        "Do not use your own knowledge. "
        "Each note shows the patch it comes from. "
        "Mention the patch for each change you cite. "
        "If notes from different patches conflict, the most recently released patch is the current state."
        "Answer as a short bullet list, one bullet per change, each ending with its patch version. Add no commentary."
    )
    response = llm.chat(
        model="llama3.2",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Patch notes:\n{context}\n\nQuestion: {question}"},
        ],
        options={"temperature": 0}
    )
    return response.message.content