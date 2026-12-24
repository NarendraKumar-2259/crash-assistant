"""Measure the system. Use only these numbers when you describe the project.

    python benchmark.py            compare vector, keyword and hybrid search
    python benchmark.py --speed    also time full answers
"""
import json
import statistics
import sys
import time

import ollama

from answer import build_prompt, generate
from config import ROOT, TOP_K
from evals import check_retrieval
from search import Searcher, key_lines


def positions(searcher, case, crash):
    """Position of the right section in the top results of each method, or None."""
    lines = key_lines(crash)
    hits = {
        "vector only": [searcher.chunks[i] for i in searcher.by_meaning(lines, TOP_K)],
        "keyword only": [searcher.chunks[i] for i in searcher.by_keyword(lines, TOP_K)],
        "hybrid": searcher.search(crash),
    }
    return {method: check_retrieval(case, found) for method, found in hits.items()}


def report(title, rows):
    print(f"\n{title}: {len(rows)} crashes")
    for method in rows[0]:
        found = [row[method] for row in rows]
        hits = sum(p is not None for p in found)
        mrr = sum(1 / p for p in found if p) / len(found)
        print(f"  {method:13} Hit@{TOP_K} {hits}/{len(found)} ({hits / len(found):.0%})   MRR {mrr:.2f}")


def main():
    searcher = Searcher()
    cases = [c for c in json.loads((ROOT / "cases.json").read_text(encoding="utf-8")) if "section" in c]
    crashes = [(ROOT / c["file"]).read_text(encoding="utf-8") for c in cases]
    sources = {chunk["source"] for chunk in searcher.chunks.values()}
    print(f"Index: {len(searcher.chunks)} chunks from {len(sources)} sources\n")

    rows, times = [], []
    searcher.search(crashes[0])                         # load the model before timing
    for case, crash in zip(cases, crashes):
        start = time.perf_counter()
        searcher.search(crash)
        times.append(time.perf_counter() - start)
        rows.append(positions(searcher, case, crash))
        print(f"{case['file'][8:-4]:22}" + "  ".join(f"{m}: {p or '-'}" for m, p in rows[-1].items()))

    report("All", rows)
    report("Test only (never tuned on)", [r for r, c in zip(rows, cases) if c.get("test")])
    print(f"\nSearch time: median {statistics.median(times):.2f} s")

    if "--speed" in sys.argv:
        prompts = [build_prompt(crash, searcher.search(crash)) for crash in crashes]
        generate(prompts[0], show=False)                # load the model before timing
        times = []
        for prompt in prompts[1:]:
            start = time.perf_counter()
            generate(prompt, show=False)
            times.append(time.perf_counter() - start)
            print(f"  answer {len(times)}/{len(prompts) - 1}: {times[-1]:.0f} s", flush=True)
        print(f"Answer time: median {statistics.median(times):.0f} s")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ConnectionError, ollama.ResponseError) as error:
        sys.exit(f"Ollama problem: {error}\nRun check_setup.py to see what is missing.")
