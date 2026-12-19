"""Start the SQLite demo on this computer only."""

import json
import os
import secrets
import shutil
import subprocess
import sys
from http.client import HTTPConnection, HTTPException
from pathlib import Path

import uvicorn

port = 8090
url = f"http://localhost:{port}"


def already_running():
    """Only reuse a listener that identifies itself as the SQLite demo."""
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.connect()
        for path in ("/health/ready", "/openapi.json"):
            conn.request("GET", path)
            response = conn.getresponse()
            body = json.loads(response.read(1024 * 1024))
            if response.status != 200 or not isinstance(body, dict):
                return False
            if path == "/health/ready" and body.get("instance") != "sqlite":
                return False
        return body.get("info", {}).get("title") == "Slate Mesh"
    except ConnectionRefusedError:
        return None
    except (HTTPException, OSError, ValueError, AttributeError):
        return False
    finally:
        conn.close()


running = already_running()
if running:
    print(f"Slate Mesh is already running. Open {url} in each browser.")
    if "--build" in sys.argv:
        raise SystemExit("Stop the running server before rebuilding.")
    sys.exit(0)
if running is False:
    raise SystemExit(
        f"Port {port} is busy. Could not verify a healthy Slate Mesh server. "
        "Check the existing server or application and try again."
    )

root = Path(__file__).resolve().parents[1]
data = root / "local-data"
data.mkdir(exist_ok=True)
key = data / "signing.key"
if not key.exists():
    with key.open("x") as f:
        f.write(secrets.token_hex(32))
os.environ.update(
    JWT_SECRET=key.read_text().strip(),
    INSTANCE="sqlite",
    ORIGINS=f"http://localhost:{port},http://127.0.0.1:{port}",
    DATABASE_URL="sqlite+aiosqlite:///" + (data / "slate.sqlite3").as_posix(),
)
dist = root / "frontend" / "dist"
if not (dist / "index.html").exists() or "--build" in sys.argv:
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("Install Node.js to build the frontend.")
    for args in [["ci"], ["run", "build"]]:
        subprocess.run([npm, *args], cwd=root / "frontend", check=True)

sys.path.insert(0, str(root / "backend"))
from app.main import app  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

app.mount("/", StaticFiles(directory=dist, html=True))
print(f"Slate Mesh at http://localhost:{port} | {data / 'slate.sqlite3'}", flush=True)
uvicorn.run(
    app,
    host="127.0.0.1",
    port=port,
    ws="websockets-sansio",
    ws_max_size=65536,
    access_log=False,
)
