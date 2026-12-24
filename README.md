# Crash assistant

Paste an Android crash, ANR or logcat and get the likely cause and fix, using a local RAG system.

## Setup (Windows)

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
ollama pull qwen3-embedding:0.6b
ollama pull qwen3.5:9b
.venv\Scripts\python check_setup.py
```

## Phase 1: indexing

```
.venv\Scripts\python index.py --preview
.venv\Scripts\python index.py
```

`--preview` prints the chunks so you can check them before embedding.

To add your own past fixes, copy `fixes/_template.md` to a new file in `fixes`, fill it in, and run `index.py` again.
To add Android pages, edit `PAGES` in `config.py`.
To download a page again, delete its file in `docs`.

## Phase 2: retrieval

```
.venv\Scripts\python search.py samples\foreground_service.txt
```

Searches by meaning (Chroma) and by exact words (BM25), then merges the two lists.
To try your own crash, save it as a text file in `samples`.

## Phase 3: answer

```
.venv\Scripts\python answer.py samples\foreground_service.txt
```

Add `--show-prompt` to see exactly what is sent to the model.

## Phase 4: evals

```
.venv\Scripts\python evals.py --retrieval
.venv\Scripts\python evals.py
```

`--retrieval` only checks the search, so it is fast. The full run also checks the answers.

`--test` runs only the crashes marked `"test": true`. Never change the prompt or search to suit one of these: once you do, it is a practice crash.

To add a crash, save it in `samples` and add an entry to `cases.json`:

- `section`: part of the heading that should be found
- `look_at`: the file and line of your own code, or the class if there is no line
- `must_mention`: words the answer needs. `"bitmap|image"` means either one is fine
- `not_covered`: `true` if the docs do not explain this crash

## Phases

- [x] 1. Indexing
- [x] 2. Retrieval (Chroma plus BM25)
- [x] 3. Generation
- [x] 4. Evals with known crashes
