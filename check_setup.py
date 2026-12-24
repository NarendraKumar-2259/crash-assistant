"""Check that Ollama is running, both models are downloaded and embedding works."""
import sys

import ollama

from config import ANSWER_MODEL, EMBED_MODEL

try:
    installed = {m.model for m in ollama.list().models}
except ConnectionError:
    sys.exit("Ollama is not running. Open the Ollama app and run this again.")

missing = [m for m in (EMBED_MODEL, ANSWER_MODEL) if m not in installed]
for model in (EMBED_MODEL, ANSWER_MODEL):
    print("MISSING" if model in missing else "OK     ", model)

if missing:
    print("\nDownload with:")
    for model in missing:
        print(f"  ollama pull {model}")
    sys.exit(1)

vector = ollama.embed(model=EMBED_MODEL, input="IllegalStateException")["embeddings"][0]
print(f"OK      embedding works, {len(vector)} numbers per vector")
