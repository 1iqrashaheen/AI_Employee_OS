"""Keyword search with BM25 ranking. Works on any database (chunks are scored in Python), no extension needed.
Limitation: matches words (with light stemming), not meaning. 'vacation' will not find 'leave'."""
import math
import re
from collections import Counter
from dataclasses import dataclass

STOP = set("""a an the of to in on for and or by with at from about as is are was were be been being do does did can could
should would will shall may might must have has had having it its this that these those there their they them we our you
your i my me he she his her not no nor so than then if what which who whom whose when where why how much many any some
all each every per into over under between also just very more most other such only own same too up down out off again
further once here both few get gets got often long quickly soon take takes part usually typically number""".split())
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[^\W_]+", re.UNICODE)


def stem(w: str) -> str:
    if w[0].isdigit() or len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("sses"):
        w = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    for suf in ("ations", "ation", "ments", "ment", "ings", "ing", "edly", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    if w.endswith("e") and len(w) > 3:
        w = w[:-1]
    return w


def tokens(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())          # 1,500 -> 1500
    out = []
    for t in _TOKEN.findall(text):
        if t in STOP:
            continue
        if len(t) >= 2 or t.isdigit():
            out.append(stem(t))
    return out


@dataclass
class Hit:
    chunk: object
    score: float
    coverage: float          # share of the query's (rarity-weighted) terms found in the chunk, 0..1
    matched: list


class BM25Index:
    def __init__(self, chunks, k1: float = 1.5, b: float = 0.75):
        self.chunks, self.k1, self.b = list(chunks), k1, b
        self.tf = [Counter(tokens(c.text)) for c in self.chunks]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 0.0
        self.df: Counter = Counter()
        for t in self.tf:
            self.df.update(t.keys())

    def idf(self, term: str) -> float:
        n, N = self.df.get(term, 0), len(self.chunks)
        return math.log(1 + (N - n + 0.5) / (n + 0.5))

    def search(self, query: str, k: int = 5) -> list[Hit]:
        q = list(dict.fromkeys(tokens(query)))
        if not q or not self.chunks:
            return []
        total_idf = sum(self.idf(t) for t in q)
        hits = []
        for i, tf in enumerate(self.tf):
            score, got = 0.0, []
            for t in q:
                f = tf.get(t, 0)
                if f:
                    got.append(t)
                    score += self.idf(t) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / (self.avg or 1)))
            if got:
                hits.append(Hit(self.chunks[i], score, sum(self.idf(t) for t in got) / total_idf, got))
        hits.sort(key=lambda h: (-h.score, h.chunk.index))
        return hits[:k]


def is_relevant(hit: Hit, threshold: float = 0.6) -> bool:
    """An answer needs most of the question's meaningful (rare) words to appear in the evidence."""
    return hit.coverage >= threshold


def snippet(text: str, query: str, width: int = 240) -> str:
    q = set(tokens(query))
    flat = re.sub(r"\s+", " ", text).strip()
    pos = next((m.start() for m in re.finditer(r"[^\W_]+", flat) if stem(m.group().lower()) in q), 0)
    start = max(0, pos - 60)
    if start:
        start = flat.rfind(" ", 0, start) + 1 or start
    end = min(len(flat), start + width)
    if end < len(flat):
        end = flat.rfind(" ", start, end) if flat.rfind(" ", start, end) > start else end
    return ("…" if start else "") + flat[start:end].strip() + ("…" if end < len(flat) else "")
