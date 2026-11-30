import re
import unicodedata

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LIST_START = re.compile(r"^\s*(?:[-*\u2022\u25cf\u25aa]|\(?\d{1,3}[.)]|\(?[a-z][.)])\s+")


def clean_text(text: str, reflow: bool = False) -> str:
    """Normalises text. With reflow=True (PDF / OCR text, where lines are hard-wrapped) single line breaks inside
    a paragraph become spaces, hyphenated line-end words are rejoined, and list items keep their own lines."""
    t = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    t = t.replace("\u00a0", " ").replace("\u00ad", "").replace("\u200b", "")
    t = _CTRL.sub("", t)
    if reflow:
        t = re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", t)
        out = []
        for para in re.split(r"\n\s*\n", t):
            lines, buf = [l.strip() for l in para.split("\n") if l.strip()], []
            for line in lines:
                if buf and _LIST_START.match(line):
                    out.append(" ".join(buf)); buf = []
                buf.append(line)
            if buf:
                out.append(" ".join(buf))
        t = "\n\n".join(out)
    else:
        t = "\n".join(l.rstrip() for l in t.split("\n"))
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()
