"""Splits text into overlapping chunks (about `size` characters), page by page so every chunk has one page number.
Split points: paragraph first, then sentence, then word."""
import re
from dataclasses import dataclass
from typing import Optional

_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
MIN_TAIL = 80


@dataclass
class ChunkOut:
    index: int
    page: Optional[int]
    text: str


def _units(text: str, size: int) -> list[str]:
    units = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= size:
            units.append(para)
            continue
        for sent in _SENT.split(para):
            if len(sent) <= size:
                units.append(sent)
            else:                                           # very long sentence: split on words
                cur = ""
                for w in sent.split():
                    if cur and len(cur) + 1 + len(w) > size:
                        units.append(cur); cur = w
                    else:
                        cur = f"{cur} {w}".strip()
                if cur:
                    units.append(cur)
    return units


def _overlap_tail(chunk: str, n: int) -> str:
    if n <= 0 or len(chunk) <= n:
        return ""
    tail = chunk[-n:]
    m = _SENT.search(tail)                                  # prefer starting at a sentence
    if m:
        return tail[m.end():]
    cut = tail.find(" ")                                    # otherwise a word boundary
    return tail[cut + 1:] if cut != -1 else ""


def chunk_page(text: str, size: int, overlap: float) -> list[str]:
    units = _units(text, size)
    chunks, cur = [], ""
    n_overlap = int(size * overlap)
    for u in units:
        if cur and len(cur) + 2 + len(u) > size:
            chunks.append(cur)
            tail = _overlap_tail(cur, n_overlap)
            cur = f"{tail} {u}".strip() if tail else u
        else:
            cur = f"{cur}\n\n{u}" if cur else u
    if cur:
        if chunks and len(cur) < MIN_TAIL:
            chunks[-1] = f"{chunks[-1]}\n\n{cur}"
        else:
            chunks.append(cur)
    return chunks


def chunk_pages(pages: list[tuple[Optional[int], str]], size: int = 1000, overlap: float = 0.12) -> list[ChunkOut]:
    out: list[ChunkOut] = []
    for page, text in pages:
        for c in chunk_page(text, size, overlap):
            if c.strip():
                out.append(ChunkOut(len(out), page, c))
    return out
