"""Split a Markdown page into chunks, one per section."""
import re

from config import MAX_CHARS

# Android pages label their code tabs with headings. These are not real sections.
CODE_TABS = {"kotlin", "java", "groovy"}


def split_blocks(text):
    """Split text into headings, paragraphs and whole code blocks."""
    blocks = []
    for part in re.split(r"(```.*?```)", text, flags=re.S):
        if part.startswith("```"):
            blocks.append(part)
        else:
            part = re.sub(r"^(#{1,6} .+)$", r"\n\n\1\n\n", part, flags=re.M)
            blocks += [b.strip() for b in part.split("\n\n") if b.strip()]
    return blocks


def chunk_markdown(text, source, max_chars=MAX_CHARS):
    """Return a list of {"text", "source"}. Each text starts with its heading path."""
    chunks, path, current = [], [], []

    def save():
        if current:
            names = " > ".join(name for _, name in path)
            text = "\n\n".join([names] + current if names else current)
            chunks.append({"text": text, "source": source})

    for block in split_blocks(text):
        heading = re.match(r"(#{1,6}) (.+)", block)
        if heading and heading[2].strip().lower() in CODE_TABS:
            current.append(heading[2].strip() + ":")
            continue
        if heading:                                 # new section, new chunk
            save()
            current = []
            level = len(heading[1])                 # drop headings at this level or deeper
            path = [h for h in path if h[0] < level] + [(level, heading[2].strip())]
            continue
        if current and sum(map(len, current)) + len(block) > max_chars:
            save()
            last = current[-1]                      # repeat a short last paragraph
            current = [last] if len(last) < 400 else []
        current.append(block)
    save()
    return chunks
