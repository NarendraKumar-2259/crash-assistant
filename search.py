"""Phase 2, retrieval: find the chunks that best match a crash.

    python search.py samples/foreground_service.txt
"""
import re
import sys
from pathlib import Path

import chromadb
import ollama
from rank_bm25 import BM25Okapi

from config import COLLECTION, DB_DIR, EMBED_MODEL, TOP_K

# Qwen3 embedding works best when the search text says what we are looking for.
TASK = "Given an Android crash, retrieve documentation that explains its cause and fix"

LOGCAT_PREFIX = re.compile(
    r"^(?:\d{4}-)?\d\d-\d\d \d\d:\d\d:\d\d\.\d+\s+(?:"   # date and time, then one of:
    r"\d+\s+\d+\s+[VDIWEFA]\s+[^:]*:\s?"                 # adb logcat:            9120  9120 E Tag:
    r"|\d+-\d+/\S+\s+[VDIWEFA]/[^:]*:\s?"                 # older Android Studio:  9120-9120/com.app E/Tag:
    r"|\d+-\d+\s.{1,150}?\s[VDIWEFA]\s{1,2}"              # Android Studio:        9120-9120  Tag  com.app  E
    r")"
    r"|^[VDIWEFA]/[^(]+\(\s*\d+\):\s?"                    # adb logcat -v brief:   E/Tag( 9120):
    r"|^ {20,}"                                            # Android Studio indents the lines that follow
)
PROBLEM = re.compile(r"(Exception|Error)\b|^ANR in|^Reason:|signal \d+ \(SIG|waiting to lock")
FRAMES = 3

# Words that match everywhere and say nothing about the problem.
FILLER = set("""a an and at be by did for from in into is it java lang mb not object of on or out
that the then this to until was when with your""".split())
# These classes are in almost every stack trace.
COMMON_CLASSES = {"Activity", "ActivityThread", "Binder", "Handler", "Instrumentation", "Looper",
                  "Method", "RuntimeInit", "ZygoteInit"}
# Lower favours a chunk that is first in one list. 60 is common, but too high for a small index.
MERGE_K = 10


def clean(crash):
    """Remove the date, process id and tag that Logcat puts before each line."""
    return "\n".join(LOGCAT_PREFIX.sub("", line).rstrip() for line in crash.splitlines())


def key_lines(crash):
    """Keep the exception lines and the first few stack frames after each one."""
    kept, frames_left = [], 0
    for line in clean(crash).splitlines():
        line = line.strip()
        if line.startswith("at "):
            if frames_left > 0:
                kept.append(line)
                frames_left -= 1
        elif PROBLEM.search(line):
            kept.append(line)
            frames_left = FRAMES
    return "\n".join(kept) or crash.strip()[:1000]


def words(text):
    """Split text into lowercase words, plus the parts of names like DeadObjectException."""
    out = []
    for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
        out.append(w.lower())
        parts = re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", w)
        if len(parts) > 1:
            out += [p.lower() for p in parts]
    return out


def api_names(crash_lines):
    """Android calls in the stack frames, such as BitmapFactory decodeResource."""
    names = []
    for frame in re.findall(r"^at ((?:android|androidx|kotlin|kotlinx|java)\.[\w.$]+)\s?\(", crash_lines, flags=re.M):
        cls, method = frame.split(".")[-2:]
        if cls.split("$")[0] not in COMMON_CLASSES:
            names += [cls, method]
    return " ".join(names)


def keyword_query(crash_lines):
    """For BM25: words from the problem lines, plus the Android calls that led to it."""
    lines = [l for l in crash_lines.splitlines() if not l.startswith("at ")]
    found = words("\n".join(lines) + " " + api_names(crash_lines))
    return sorted(set(found) - FILLER)


class Searcher:
    def __init__(self):
        db = chromadb.PersistentClient(path=str(DB_DIR))
        self.collection = db.get_collection(COLLECTION)
        saved = self.collection.get(include=["documents", "metadatas"])
        self.ids = saved["ids"]
        self.chunks = {
            i: {"text": text, "source": meta["source"]}
            for i, text, meta in zip(saved["ids"], saved["documents"], saved["metadatas"])
        }
        self.bm25 = BM25Okapi([words(text) for text in saved["documents"]])

    def by_meaning(self, crash_lines, n):
        query = f"Instruct: {TASK}\nQuery: {crash_lines}"
        vector = ollama.embed(model=EMBED_MODEL, input=query)["embeddings"]
        return self.collection.query(query_embeddings=vector, n_results=n)["ids"][0]

    def by_keyword(self, crash_lines, n):
        scores = self.bm25.get_scores(keyword_query(crash_lines))
        ranked = sorted(zip(self.ids, scores), key=lambda pair: -pair[1])
        return [i for i, score in ranked[:n] if score > 0]

    def search(self, crash, k=TOP_K, n=20):
        """Merge both lists. The first result of each list is always kept."""
        lines = key_lines(crash)
        meaning, keyword = self.by_meaning(lines, n), self.by_keyword(lines, n)
        scores = {}
        for ranking in (meaning, keyword):
            for rank, i in enumerate(ranking, start=1):
                scores[i] = scores.get(i, 0) + 1 / (MERGE_K + rank)
        ranked = sorted(scores, key=scores.get, reverse=True)
        first = set(meaning[:1] + keyword[:1])
        others = [i for i in ranked if i not in first][: k - len(first)]
        best = [i for i in ranked if i in first or i in others]
        return [
            {
                **self.chunks[i],
                "meaning_rank": meaning.index(i) + 1 if i in meaning else None,
                "keyword_rank": keyword.index(i) + 1 if i in keyword else None,
            }
            for i in best
        ]


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python search.py samples/foreground_service.txt")
    crash = Path(sys.argv[1]).read_text(encoding="utf-8")
    print("Searching for:\n" + key_lines(crash) + "\n")
    for number, hit in enumerate(Searcher().search(crash), start=1):
        heading = hit["text"].split("\n", 1)[0]
        print(f"{number}. {heading}")
        print(f"   meaning rank {hit['meaning_rank'] or '-'}, keyword rank {hit['keyword_rank'] or '-'}")
        print(f"   {hit['source']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
