import uuid

from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct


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


def retrieve(client, model, collection, req, patch_version):
    conditions = [
        FieldCondition(key="game", match=MatchValue(value=req.game)),
        FieldCondition(key="patch_version", match=MatchValue(value=patch_version)),
    ]
    if req.category:
        conditions.append(FieldCondition(key="category", match=MatchValue(value=req.category.value)))

    query = model.encode(req.question).tolist()
    return client.query_points(
        collection, query=query, query_filter=Filter(must=conditions), limit=req.top_k
    ).points


def generate_answer(llm, question, hits):
    context = "\n".join(
        f"- [patch {h.payload['patch_version']}] {h.payload['text']}" for h in hits
    )
    system_prompt = (
        "You answer questions about video game patch notes. "
        "Use ONLY the notes provided. "
        "If the answer is not in the notes, say you don't know. "
        "Do not use your own knowledge."
    )
    response = llm.chat(
        model="llama3.2",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Patch notes:\n{context}\n\nQuestion: {question}"},
        ],
    )
    return response.message.content