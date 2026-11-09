from qdrant_client import QdrantClient
from qdrant_client.models import (Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue,)
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")

qclient = QdrantClient(path="./qdrant_storage")

if not qclient.collection_exists("armoury"):
     qclient.create_collection(
          "armoury",
            VectorParams(size=384, distance= Distance.COSINE))

SAMPLE = """
## Weapons
- AK-47: damage reduced from 36 to 33
- M4A4: magazine size increased from 30 to 32

## Maps
- Dust2: tunnel widened
"""

def chunk_patch_notes(text):
    chunks = []
    heading = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("##"):
            heading = line[2:].strip()  # save the heading text (without the "##") in `heading`
        elif line.startswith("-"):
             rmdash = line[2:].strip() # remove the "- " and add f"{heading}: ..." to `chunks`
             chunks.append(f"{heading}: {rmdash}")

    return chunks

print(chunk_patch_notes(SAMPLE))
qclient.close()