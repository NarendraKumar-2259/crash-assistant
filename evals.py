"""Phase 4, evals: run every crash in cases.json and check the results.

    python evals.py --retrieval    only check the search, fast
    python evals.py                check the search and the answers
    python evals.py --test         only the test crashes, never used for tuning
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import ollama

from answer import RULES, build_prompt, cited_numbers, generate, look_at, not_covered
from config import ANSWER_MODEL, EMBED_MODEL, ROOT
from search import Searcher

RESULTS_DIR = ROOT / "eval_results"


def check_retrieval(case, hits):
    """Is the right section in the results? Returns its position, or None."""
    options = case["section"].lower().split("|")
    for position, hit in enumerate(hits, start=1):
        heading = hit["text"].splitlines()[0].lower()
        if any(option in heading for option in options):
            return position
    return None


def code_names(answer):
    """Find class and method names: anything in backticks, or written LikeThis or likeThis."""
    quoted = re.findall(r"`([^`]+)`", answer)
    camel = re.findall(r"\b[A-Za-z]+[a-z0-9][A-Z]\w*", answer)
    names = set()
    for text in quoted + camel:
        names.update(w for w in re.findall(r"[A-Za-z_]\w*", text) if len(w) > 2)
    return names


def check_grounding(answer, prompt):
    """Return names and numbers in the answer that are in neither the crash nor the sources."""
    known = {w.lower() for w in re.findall(r"[A-Za-z_]\w*", prompt)}
    names = {n for n in code_names(answer) if n.lower() not in known}
    names = {n for n in names if not re.match(r"my[A-Z]", n)}    # example names like myString

    known_numbers = set(re.findall(r"\d+", prompt))
    for n in [int(n) for n in known_numbers if len(n) > 6]:      # 48771084 bytes is 48 or 49 MB
        for size in (n / 1_000_000, n / 1_048_576):
            known_numbers |= {str(int(size)), str(round(size))}
    numbers = {n for n in re.findall(r"\d+", answer) if len(n) > 1 and n not in known_numbers}
    return sorted(names) + sorted(numbers)


def check_correctness(case, answer):
    """Return the expected words that are missing. "a|b" means either one is fine."""
    text = answer.lower()
    return [
        wanted for wanted in case["must_mention"]
        if not any(option.lower() in text for option in wanted.split("|"))
    ]


def run_case(case, searcher, retrieval_only):
    crash = (ROOT / case["file"]).read_text(encoding="utf-8")
    hits = searcher.search(crash)
    checks, notes, answer = {}, [], None

    if not case.get("not_covered"):
        position = check_retrieval(case, hits)
        checks["retrieval"] = position is not None
        notes.append(f"right section at position {position}" if position
                     else f"section not found: {case['section']}")
    if retrieval_only:
        return checks, notes, answer

    if "look_at" in case:
        found = look_at(crash)
        checks["look_at"] = case["look_at"] in (found or "")
        if not checks["look_at"]:
            notes.append(f"look_at found {found}, expected {case['look_at']}")

    prompt = build_prompt(crash, hits)
    answer = generate(prompt, show=False)

    if case.get("not_covered"):
        checks["correct"] = not_covered(answer)
        if not checks["correct"]:
            notes.append("should have said the sources do not cover this crash")
        return checks, notes, answer

    if not_covered(answer):                             # refused a crash it should explain
        checks.update(grounding=False, citations=False, correct=False)
        notes.append("wrongly said the sources do not cover this crash")
        return checks, notes, answer

    invented = check_grounding(answer, prompt)
    checks["grounding"] = not invented
    if invented:
        notes.append("not in the crash or sources: " + ", ".join(invented))

    cited = cited_numbers(answer)
    checks["citations"] = bool(cited) and cited <= set(range(1, len(hits) + 1))
    if not checks["citations"]:
        notes.append(f"bad or missing citations: {sorted(cited)}")

    missing = check_correctness(case, answer)
    checks["correct"] = not missing
    if missing:
        notes.append("does not mention: " + ", ".join(missing))
    return checks, notes, answer


def count(results):
    return f"{sum(sum(r['checks'].values()) for r in results)}/{sum(len(r['checks']) for r in results)}"


def last_score(results):
    """Score of the last run with the same crashes and the same number of checks."""
    names, total = [r["case"] for r in results], count(results).split("/")[1]
    for path in sorted(RESULTS_DIR.glob("*.json"), reverse=True):
        report = json.loads(path.read_text(encoding="utf-8"))
        same_cases = [r["case"] for r in report["results"]] == names
        if same_cases and report["score"].split("/")[1] == total:
            return report["score"]
    return None


def main():
    retrieval_only = "--retrieval" in sys.argv
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    if "--test" in sys.argv:
        cases = [c for c in cases if c.get("test")]
    if retrieval_only:
        cases = [c for c in cases if not c.get("not_covered")]
    searcher, results = Searcher(), []

    for number, case in enumerate(cases, start=1):
        name = Path(case["file"]).stem
        print(f"[{number}/{len(cases)}] {name}", flush=True)
        try:
            checks, notes, answer = run_case(case, searcher, retrieval_only)
        except (ConnectionError, ollama.ResponseError) as error:
            sys.exit(f"Ollama problem: {error}\nRun check_setup.py to see what is missing.")
        print("   " + "   ".join(f"{check} {'PASS' if ok else 'FAIL'}" for check, ok in checks.items()))
        for note in notes:
            print(f"   - {note}")
        results.append({"case": name, "test": case.get("test", False), "checks": checks, "notes": notes, "answer": answer})

    practice, test = [r for r in results if not r["test"]], [r for r in results if r["test"]]
    score = count(results)
    print(f"\nScore: {score} checks passed")
    if practice and test:
        print(f"  practice crashes (used for tuning): {count(practice)}")
        print(f"  test crashes (new):                 {count(test)}")
    if retrieval_only:
        return

    previous = last_score(results)
    if previous:
        print(f"Last run: {previous}")
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H-%M-%S}.json"
    report = {"score": score, "answer_model": ANSWER_MODEL,
              "embed_model": EMBED_MODEL, "rules": RULES, "results": results}
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Answers saved in {RESULTS_DIR.name}/{path.name}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
