"""Phase 3, augmented generation: explain a crash using the chunks that search.py finds.

    python answer.py samples/foreground_service.txt
    python answer.py samples/foreground_service.txt --show-prompt
"""
import re
import sys
from pathlib import Path

import ollama

from config import ANSWER_MODEL
from search import Searcher, clean

MAX_CRASH = 4000                # characters of the crash to include
CONTEXT = 16384                 # tokens the model can read at once

RULES = """You help an Android developer understand a crash, using only the numbered sources.

First decide whether the sources cover this crash.
- Covered: yes, only if a source is about this exact kind of exception or ANR.
- Covered: no, if the sources only give general advice, such as how to read a stack trace, or are about a different problem. This holds even if you know the answer yourself.

If it is not covered, write only this line and stop:
Covered: no

If it is covered, answer in this format, with nothing before it:
Covered: yes
Cause: what went wrong, in one or two sentences [source number]
Fix: the steps to fix it [source number]

Rules:
- End every sentence in Cause and Fix with the number of the source it came from, like [1] or [1, 3].
- The first fix must directly remove the cause you named. Put alternatives after it.
- Suggest only fixes, classes and libraries that a source mentions.
- Copy names and numbers exactly as they appear in the crash. Do not convert or estimate numbers."""

REMINDER = "Start with the Covered line. End every sentence in Cause and Fix with a source number."


# Frames from these packages are not the app's own code.
SYSTEM_CODE = ("android.", "androidx.", "java.", "javax.", "kotlin.", "kotlinx.", "dalvik.",
               "com.android.", "com.google.", "libcore.", "sun.", "jdk.", "okhttp3.", "okio.",
               "retrofit2.", "com.squareup.", "io.reactivex.", "io.ktor.", "dagger.", "org.koin.",
               "com.bumptech.glide.", "coil.", "coil3.", "org.json.")


def look_at(crash):
    """Find the app's own code in the crash. No model needed, the crash already says it."""
    text = clean(crash)
    process = re.search(r"^(?:Process:|ANR in)\s+([\w.]+)", text, flags=re.M)
    package = process[1] if process else None

    root_cause = re.split(r"Caused by:?\s", text)[-1]    # the last one is where it began
    for part in (root_cause, text):
        frames = re.findall(r"^\s*at ([\w.$<>]+)\s?\(([\w$]+\.(?:kt|java):\d+)\)", part, flags=re.M)
        own = [f for f in frames if package and f[0].startswith(package + ".")]
        other = [f for f in frames if not f[0].startswith(SYSTEM_CODE)]
        for method, place in own[:1] or other[:1]:
            return f"{place} in {'.'.join(method.split('.')[-2:])}()"

    component = re.search(r"\b[\w.]+/([\w.$]+)", text)   # com.example.player/.PlaybackService
    return component[1].split(".")[-1] if component else None


def build_prompt(crash, hits):
    """Augmented: put the crash and the chunks we found into one message."""
    sources = "\n\n".join(f"[{n}] {hit['text']}" for n, hit in enumerate(hits, start=1))
    return f"Crash:\n{clean(crash).strip()[:MAX_CRASH]}\n\nSources:\n{sources}\n\n{REMINDER}"


def not_covered(answer):
    """Did the model say that the sources do not explain this crash?"""
    return re.match(r"\W*covered\W+no\b", answer, flags=re.I) is not None


def generate(prompt, show=True):
    """Generation: send the prompt to the model and print the answer as it arrives."""
    answer = ""
    stream = ollama.chat(
        model=ANSWER_MODEL,
        messages=[
            {"role": "system", "content": RULES},
            {"role": "user", "content": prompt},
        ],
        think=False,
        stream=True,
        options={"num_ctx": CONTEXT, "temperature": 0.2, "seed": 7},
    )
    for part in stream:
        text = part["message"]["content"] or ""
        if show:
            print(text, end="", flush=True)
        answer += text
        if not_covered(answer):
            break                                       # stop here, so it cannot guess
    if show:
        print()
    return answer


def cited_numbers(answer):
    """Return the source numbers used in the answer, from [1] or [1, 3]."""
    groups = re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer)
    return {int(n) for group in groups for n in group.split(",")}


def main():
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(files) != 1:
        sys.exit("Usage: python answer.py samples/foreground_service.txt")
    crash = Path(files[0]).read_text(encoding="utf-8")

    try:
        hits = Searcher().search(crash)                 # Retrieval
        prompt = build_prompt(crash, hits)              # Augmented
        if "--show-prompt" in sys.argv:
            print(RULES + "\n\n" + "-" * 70 + "\n\n" + prompt)
            return
        print("Reading the sources, this can take a while...\n")
        answer = generate(prompt)                       # Generation
    except (ConnectionError, ollama.ResponseError) as error:
        sys.exit(f"Ollama problem: {error}\nRun check_setup.py to see what is missing.")

    if not_covered(answer):
        print("\nThe sources do not cover this crash. Add a page about it to PAGES in config.py.")
        return

    place = look_at(crash)
    if place:
        print(f"Look at: {place}")

    cited = cited_numbers(answer)
    print("\nSources (* = used in the answer)")
    for n, hit in enumerate(hits, start=1):
        print(f"{'*' if n in cited else ' '} [{n}] {hit['text'].splitlines()[0]}\n      {hit['source']}")
    if not cited & set(range(1, len(hits) + 1)):
        print("\nWarning: the answer cites no source, so check it carefully.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
