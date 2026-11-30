#!/usr/bin/env python3
"""Adds the Documents page to Saud's Next.js frontend (safe to run twice).
    python frontend-integration/install.py ../ai-employee-os-frontend
Copies src/lib/documents.ts and src/app/dashboard/documents/*, and makes 2 small additions to src/lib/api.ts:
  1. uploads (FormData) must not be sent with a JSON Content-Type header
  2. apiDownload(): authenticated file download (the token is private to api.ts)"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = "if (options.body && !headers.has('Content-Type')) headers.set('Content-Type','application/json');"
NEW = "if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type','application/json');"
DOWNLOAD = """
export async function apiDownload(path:string, retry = true): Promise<Blob> {
  const headers = new Headers();
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);
  const response = await fetch(`${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`, { headers, cache:'no-store' });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    if (response.status === 401 && body.code === 'TOKEN_EXPIRED' && retry && await refreshSession()) return apiDownload(path, false);
    throw new Error(body.message || `Download failed (${response.status})`);
  }
  return response.blob();
}
"""


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    root = Path(sys.argv[1]).resolve()
    api = root / "src/lib/api.ts"
    if not api.exists():
        print(f"{root} does not look like the frontend folder (no src/lib/api.ts)")
        return 1
    for src in (HERE / "src").rglob("*"):
        if src.is_file():
            dest = root / "src" / src.relative_to(HERE / "src")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            print("copy:", dest.relative_to(root))
    s = api.read_text(encoding="utf-8")
    changed = False
    if OLD in s:
        s, changed = s.replace(OLD, NEW), True
    elif NEW not in s:
        print("Could not find the Content-Type line in api.ts; apply change 1 by hand (see this file's header).")
        return 2
    if "export async function apiDownload" not in s:
        s, changed = s.rstrip("\n") + "\n" + DOWNLOAD, True
    if changed:
        api.write_text(s, encoding="utf-8")
        print("patch: src/lib/api.ts")
    print("Done. The /dashboard/documents route now replaces the placeholder page.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
