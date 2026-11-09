import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue,
)
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")
client = QdrantClient(path="./qdrant_storage")

if not client.collection_exists("armoury"):
    client.create_collection(
        "armoury",
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )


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
            chunks.append({"category": heading.lower(), "text": f"{heading}: {change}"})
    return chunks


def ingest_patch(game, patch_version, text):
    chunks = chunk_patch_notes(text)
    vectors = model.encode([c["text"]for c in chunks])
    points = []
    for i, (chunk, vector) in enumerate(zip(chunks, vectors)):
        point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{game}|{patch_version}|{i}"))
        points.append(
            PointStruct(
                id=point_id,
                vector=vector.tolist(),
                payload={"game": game,
                          "patch_version": patch_version,
                            "category": chunk["category"],
                              "text": chunk["text"]
                              },
            )
        )
    client.upsert("armoury", points=points)
    return len(points)


def retrieve(question, game, patch_version, category=None):
    query = model.encode(question).tolist()
    conditions = [
        FieldCondition(key="game", match=MatchValue(value=game)),
        FieldCondition(key="patch_version", match=MatchValue(value=patch_version)),
    ]
    if category:
        category = category.lower()
        conditions.append(FieldCondition(key="category", match=MatchValue(value=category)))

    hits = client.query_points(
        "armoury", query=query, query_filter=Filter(must=conditions), limit=3
    ).points
    return [f"[patch {hit.payload['patch_version']}] {hit.payload['text']}" for hit in hits]
if __name__ == "__main__":

    PATCH_140 = """
    ## Weapons
    - AK-47: damage reduced from 36 to 33
    - M4A4: magazine size increased from 30 to 32

    ## Maps
    - Dust2: tunnel widened
    """
  
    print("stored:", ingest_patch("cs2", "1.40", PATCH_140))

    print("--- all of 1.40 ---")
    retrieve("What changed?", "cs2", "1.40")
    print("--- only maps ---")
    retrieve("What changed?", "cs2", "1.40", category="Maps")

    client.close()