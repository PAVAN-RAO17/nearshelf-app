"""Run NearShelf locally without using Vercel's reserved app.py entrypoint name."""
import os
from http.server import ThreadingHTTPServer
from nearshelf_core import NearShelfHandler

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"NearShelf (Python) running at http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), NearShelfHandler).serve_forever()
