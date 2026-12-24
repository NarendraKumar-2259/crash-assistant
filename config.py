"""Settings used by every script in this project."""
from pathlib import Path

ROOT = Path(__file__).parent
DOCS_DIR = ROOT / "docs"        # downloaded Android pages, saved as Markdown
FIXES_DIR = ROOT / "fixes"      # your own past fixes, one file each
DB_DIR = ROOT / "crash_db"      # the Chroma database
COLLECTION = "android_docs"

EMBED_MODEL = "qwen3-embedding:0.6b"
ANSWER_MODEL = "qwen3.5:9b"

MAX_CHARS = 1800                # longest chunk before it is split

# Start small. Add pages for the crashes you see most.
BASE = "https://developer.android.com"
PAGES = {
    "crashes": f"{BASE}/topic/performance/issues/crash",
    "anr-diagnose": f"{BASE}/topic/performance/anrs/diagnose-and-fix-anrs",
    "anr-responsive": f"{BASE}/topic/performance/anrs/keep-your-app-responsive",
    "anr-thread": f"{BASE}/topic/performance/anrs/find-unresponsive-thread",
    "foreground-services": f"{BASE}/develop/background-work/services/fgs/troubleshooting",
    "memory-manage": f"{BASE}/topic/performance/memory/manage-app-memory",
    "memory-overview": f"{BASE}/topic/performance/memory-overview",
    "bitmaps": f"{BASE}/topic/performance/memory/bitmaps",
}

TOP_K = 5                       # how many chunks to give the answering model
