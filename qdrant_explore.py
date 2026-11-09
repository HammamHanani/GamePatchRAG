from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue,
)
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")

# Database saved in a folder on disk (it appears in your project folder)
client = QdrantClient(path="./qdrant_storage")

# A collection = a table of vectors. Size must match the model (384).
if not client.collection_exists("playground"):
    client.create_collection(
        "playground",
        vectors_config=VectorParams(size=384, distance=Distance.COSINE),
    )

notes = [
    {"text": "AK-47 recoil was reduced", "patch": "1.40"},
    {"text": "AK-47 recoil was increased", "patch": "1.41"},
    {"text": "Dust2 tunnel was widened", "patch": "1.40"},
]

# Store: vector + payload (the original text and patch number)
vectors = model.encode([n["text"] for n in notes])
client.upsert(
    "playground",
    points=[
        PointStruct(id=i, vector=v.tolist(), payload=n)
        for i, (v, n) in enumerate(zip(vectors, notes))
    ],
)

query = model.encode("What happened to the AK recoil?").tolist()

print("--- Search ALL patches ---")
for hit in client.query_points("playground", query=query, limit=3).points:
    print(round(hit.score, 3), hit.payload)

print("--- Search ONLY patch 1.41 ---")
only_141 = Filter(must=[FieldCondition(key="patch", match=MatchValue(value="1.41"))])
for hit in client.query_points("playground", query=query, query_filter=only_141, limit=3).points:
    print(round(hit.score, 3), hit.payload)