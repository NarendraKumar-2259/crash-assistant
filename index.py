"""Phase 1, indexing: download, chunk, embed and store.

    python index.py --preview    show the chunks, no models needed
    python index.py              build the full index
"""
import html
import re
import sys

import chromadb
import ollama
import trafilatura

from chunker import chunk_markdown
from config import COLLECTION, DB_DIR, DOCS_DIR, EMBED_MODEL, FIXES_DIR, PAGES

BATCH = 16


def to_markdown(page, name):
    """Convert one web page to Markdown, with a clean page title as its first line."""
    text = trafilatura.extract(
        page, output_format="markdown", include_formatting=True, include_tables=True
    )
    if not text:
        return None
    found = re.search(r"<title[^>]*>(.*?)</title>", page, flags=re.S | re.I)
    title = html.unescape(found[1]).split("|")[0].strip() if found else name
    text = re.sub(r"\A# .*\n*", "", text)          # the page's own title can have button text in it
    return f"# {title}\n\n{text}"


def download_pages():
    """Save each page as Markdown. Pages already saved are not downloaded again."""
    DOCS_DIR.mkdir(exist_ok=True)
    for name, url in PAGES.items():
        path = DOCS_DIR / f"{name}.md"
        if path.exists():
            continue
        page = trafilatura.fetch_url(url)
        text = page and to_markdown(page, name)
        if text:
            path.write_text(text, encoding="utf-8")
            print(f"  saved {name}")
        else:
            print(f"  SKIPPED {name}, could not read {url}")


def load_chunks():
    chunks = []
    for name, url in PAGES.items():
        path = DOCS_DIR / f"{name}.md"
        if path.exists():
            chunks += chunk_markdown(path.read_text(encoding="utf-8"), url)
    for path in sorted(FIXES_DIR.glob("*.md")):
        if not path.name.startswith("_"):           # a past fix is always one chunk
            text = path.read_text(encoding="utf-8").strip()
            chunks.append({"text": text, "source": f"fixes/{path.name}"})
    unique = {c["text"]: c for c in chunks}         # two links can lead to the same page
    return list(unique.values())


def embed(texts):
    """Turn each text into one vector."""
    return ollama.embed(model=EMBED_MODEL, input=texts)["embeddings"]


def build_index(chunks):
    vectors = []
    for i in range(0, len(chunks), BATCH):
        vectors += embed([c["text"] for c in chunks[i : i + BATCH]])
        print(f"  embedded {len(vectors)}/{len(chunks)}")

    db = chromadb.PersistentClient(path=str(DB_DIR))
    if COLLECTION in [c.name for c in db.list_collections()]:
        db.delete_collection(COLLECTION)            # rebuild, so no old chunks stay behind
    collection = db.create_collection(
        COLLECTION, configuration={"hnsw": {"space": "cosine"}}
    )
    collection.add(
        ids=[str(i) for i in range(len(chunks))],
        embeddings=vectors,
        documents=[c["text"] for c in chunks],
        metadatas=[{"source": c["source"]} for c in chunks],
    )
    return collection.count()


def main():
    print("Downloading pages")
    download_pages()
    chunks = load_chunks()
    if not chunks:
        sys.exit("No chunks found. Check your internet connection and try again.")
    print(f"{len(chunks)} chunks")

    if "--preview" in sys.argv:
        for c in chunks:
            print("\n" + "=" * 70 + f"\n{c['source']}  ({len(c['text'])} characters)\n")
            print(c["text"])
        return

    print("Embedding")
    try:
        count = build_index(chunks)
    except (ConnectionError, ollama.ResponseError) as error:
        sys.exit(f"Ollama problem: {error}\nRun check_setup.py to see what is missing.")
    print(f"Done. {count} chunks stored in {DB_DIR.name}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
