from sentence_transformers import SentenceTransformer, util

# 1. Load the embedding model (downloads ~90 MB the first time)
model = SentenceTransformer("all-MiniLM-L6-v2")

sentences = [
    "AK-47 recoil was reduced",
    "The rifle's spray pattern is easier to control",
    "Dust2 tunnel was widened",
]

# 2. Turn each sentence into a vector (a list of 384 numbers)
vectors = model.encode(sentences)
print("Vector shape:", vectors.shape)  # expect (3, 384)

# 3. Compare pairs: closer to 1.0 means more similar meaning
print("1 vs 2:", util.cos_sim(vectors[0], vectors[1]).item())
print("1 vs 3:", util.cos_sim(vectors[0], vectors[2]).item())
print("2 vs 3:", util.cos_sim(vectors[1], vectors[2]).item())