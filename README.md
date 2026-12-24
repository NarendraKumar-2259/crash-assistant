# Android Crash Assistant

Give it an Android crash, ANR or Logcat output, and it explains the likely cause and fix, with links to the official Android docs it used.

It is a retrieval-augmented generation (RAG) system that runs entirely on your own computer with open models. There are no API costs, and your crash logs are not sent anywhere.

## Example

```
> python answer.py samples/foreground_service.txt

Covered: yes
Cause: The crash occurred because `Context.startForegroundService()` was called but the
service failed to call `ServiceCompat.startForeground()` within the required few seconds [1].
Fix: Ensure that all newly-created foreground services call `ServiceCompat.startForeground()`
within a few seconds after starting [1].
Look at: PlaybackService

Sources (* = used in the answer)
* [1] Troubleshoot foreground services > Foreground service exceptions > Internal exception: `ForegroundServiceDidNotStartInTimeException`
      https://developer.android.com/develop/background-work/services/fgs/troubleshooting
  ...
```

If the indexed docs do not explain a crash, it says so instead of guessing.

## How it works

```
Once:        Android docs -> split by heading -> embed -> Chroma
Each crash:  crash -> key lines -> vector search + keyword search -> merge -> top 5 sections -> LLM -> cited answer
```

1. **Indexing** (`chunker.py`, `index.py`): downloads the pages listed in `config.py`, splits them by heading and keeps code blocks whole. Each chunk starts with its heading path.
2. **Retrieval** (`search.py`): searches by meaning with `qwen3-embedding:0.6b` and Chroma, and by exact words with BM25. The two lists are merged with Reciprocal Rank Fusion.
3. **Generation** (`answer.py`): `qwen3.5:9b` answers only from the retrieved sections and cites them. It must first decide whether the sections cover the crash, and generation is stopped if they do not. The file and line to look at are found with plain code, not the model.
4. **Evals** (`evals.py`, `benchmark.py`): check retrieval, invented names and numbers, citations, refusals and expected content.

## Results

Measured on 12 sample crashes. Five were used while tuning the system. Seven are test crashes that were not.

| Check | Result |
|---|---|
| Checks passed, test crashes | 26 of 27 |
| Checks passed, tuning crashes | 21 of 21 |
| Crashes outside the docs that were refused | 3 of 3 |
| Search time, median | 0.28 s |
| Answer time, median | 40 s on a laptop with 24 GB RAM and integrated graphics |

Finding the right section, on the 9 crashes that the docs cover:

| Search method | In the top 5 | MRR |
|---|---|---|
| Vector only | 8 of 9 | 0.75 |
| Keyword only | 8 of 9 | 0.89 |
| Hybrid | 8 of 9 | 0.80 |

## Known limits

- **The test set is small, and the sample crashes were written for this project.** Real crashes will be messier.
- **Hybrid search does not beat keyword search yet.** Vector and keyword search each miss a different crash, so together they find all 9, but the merge step drops one of them.
- **Details can be wrong.** All seven test results had the right cause or a correct refusal, but three answers contained a wrong or misleading detail that the checks did not catch. Read the linked source before you apply a fix.
- **It only knows the 8 pages in `config.py`.**

## Setup

You need Python 3.10 or newer and [Ollama](https://ollama.com/download). The two models are about 7 GB in total.

```
git clone https://github.com/NarendraKumar-2259/crash-assistant
cd crash-assistant
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
ollama pull qwen3-embedding:0.6b
ollama pull qwen3.5:9b
.venv\Scripts\python check_setup.py
.venv\Scripts\python index.py
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`.

## Use

Save a crash as a text file, then:

```
.venv\Scripts\python answer.py my_crash.txt
```

It reads plain stack traces, `adb logcat`, Android Studio Logcat and Play Console text.

| Command | What it does |
|---|---|
| `answer.py my_crash.txt --show-prompt` | Shows exactly what is sent to the model |
| `search.py my_crash.txt` | Shows only the sections found, with their ranks |
| `index.py --preview` | Prints the chunks without building the index |
| `evals.py` | Runs every crash in `cases.json` and scores the answers |
| `evals.py --test` | Runs only the test crashes |
| `evals.py --retrieval` | Checks only the search, which is fast |
| `benchmark.py --speed` | Compares the search methods and times the answers |
| `-m unittest` | Checks that every log format is read the same way |

## Add your own data

- **Android pages:** add them to `PAGES` in `config.py`, then run `index.py`.
- **Your past fixes:** copy `fixes/_template.md`, fill it in, then run `index.py`.
- **Eval crashes:** save the crash in `samples` and add an entry to `cases.json`:
  - `section`: part of the heading that should be found
  - `look_at`: the file and line of your own code, or the class if there is no line
  - `must_mention`: words the answer needs. `"bitmap|image"` means either one is fine
  - `not_covered`: `true` if the docs do not explain this crash
  - `test`: `true` for a crash you will not tune on. If you change the prompt or search to suit it, remove this

## Next

- Test on more crashes, taken from real apps
- Improve the merge step, for example with a reranker
- Read a crash from the clipboard

## License

[MIT](LICENSE). The Android documentation is downloaded to your computer when you build the index and is not part of this repository.
