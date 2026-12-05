#!/usr/bin/env python3
"""Adds the Document Intelligence module to the shared AI Employee OS backend.

    python backend-integration/install.py ../ai-employee-os-backend          # install (safe to run twice)
    python backend-integration/install.py ../ai-employee-os-backend --check  # only report what would change

What it does:  copies the core into app/docint, copies the model / service / router / migration / tests,
adds 2 lines to app/main.py and 1 line to app/models/__init__.py, appends requirements and .env.example entries.
It never overwrites any other module's file."""
import argparse
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "docint"
FILES = HERE / "files"
REQS = ["pymupdf>=1.24", "python-docx>=1.1", "pillow>=10.0", "pytesseract>=0.3.10", "python-multipart>=0.0.9", "google-genai>=1.0"]
ENV = """
# --- Document Intelligence ---
DOC_STORAGE_DIR=./storage/documents
DOC_MAX_UPLOAD_MB=15
DOC_OCR_ENABLED=true
DOC_OCR_LANG=eng
# GEMINI_API_KEY=            # leave empty to use the rules-based fallback
# GEMINI_MODEL=gemini-3.8-flash
# DOC_LLM=off                # force the rules-based fallback even when a key exists
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("backend", help="path to the ai-employee-os-backend folder")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = Path(a.backend).resolve()
    if not (root / "app" / "main.py").exists():
        print(f"{root} does not look like the backend folder (no app/main.py)")
        return 1
    log = []

    def write(path: Path, text: str, why: str):
        log.append(f"{why}: {path.relative_to(root)}")
        if not a.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    # 1. copy files (core + pack); never touch files that are not ours
    for src in [*CORE.rglob("*"), *FILES.rglob("*")]:
        if src.is_dir() or "__pycache__" in src.parts or src.suffix == ".pyc":
            continue
        dest = root / ("app/docint" / src.relative_to(CORE)) if CORE in src.parents else root / src.relative_to(FILES)
        if not dest.exists() or dest.read_bytes() != src.read_bytes():
            log.append(f"copy: {dest.relative_to(root)}")
            if not a.check:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
    (root / "app/docint/__init__.py").touch() if not a.check else None

    # 2. register the router in main.py
    main = root / "app/main.py"
    s = main.read_text(encoding="utf-8")
    if "documents as documents_router" not in s:
        s, n1 = re.subn(r"(from app\.routers import records as records_router\n)", r"\1from app.routers import documents as documents_router\n", s, 1)
        s, n2 = re.subn(r"(app\.include_router\(records_router\.router, prefix=API_PREFIX\)\n?)",
                        lambda m: m.group(1).rstrip("\n") + "\napp.include_router(documents_router.router, prefix=API_PREFIX)\n", s, 1)
        if not (n1 and n2):
            print("Could not find the records router lines in app/main.py. Add these by hand:\n"
                  "  from app.routers import documents as documents_router\n"
                  "  app.include_router(documents_router.router, prefix=API_PREFIX)")
            return 2
        write(main, s, "patch")

    # 3. register the models (so Alembic and the tests see the tables)
    init = root / "app/models/__init__.py"
    s = init.read_text(encoding="utf-8")
    if "app.models.document" not in s:
        s = s.replace("from app.models.customer import Customer\n", "from app.models.customer import Customer\nfrom app.models.document import Document, DocumentChunk\n", 1)
        s = re.sub(r'__all__ = \[(.*?)\]', lambda m: '__all__ = [' + m.group(1) + ', "Document", "DocumentChunk"]', s, 1, flags=re.S)
        write(init, s, "patch")

    # 4. requirements, env example, gitignore
    for name, add in [("requirements.txt", "\n".join(r for r in REQS)), (".env.example", ENV), (".gitignore", "storage/")]:
        f = root / name
        cur = f.read_text(encoding="utf-8") if f.exists() else ""
        if name == "requirements.txt":
            missing = [r for r in REQS if r.split(">=")[0] not in cur]
            if missing:
                write(f, cur.rstrip("\n") + "\n" + "\n".join(missing) + "\n", "append")
        elif add.strip().splitlines()[0] not in cur:
            write(f, cur.rstrip("\n") + "\n" + add + "\n", "append")

    print("\n".join(log) or "Nothing to do: the module is already installed and up to date.")
    print("\n(check only - nothing was written)" if a.check else "\nDone. Next: pip install -r requirements.txt, then run: alembic upgrade head")
    return 0


if __name__ == "__main__":
    sys.exit(main())
