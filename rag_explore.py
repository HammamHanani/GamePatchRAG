import os
import ollama
from ingest_explore import client, retrieve

llm = ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))


def answer(question, game, patch_version, category=None):
    notes = retrieve(question, game, patch_version, category)
    if not notes:
        return "No patch notes found for that game and patch."

    context = "\n".join(f"- {note}" for note in notes)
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
            {
                "role": "user",
                "content": f"Patch notes:\n{context}\n\nQuestion: {question}",
            },
        ],
    )
    return response.message.content


print(answer("What happened to the AK-47?", "cs2", "1.40"))
client.close()