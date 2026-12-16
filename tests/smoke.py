"""Exercise UI, API validation and durable records through Compose."""
import json
from pathlib import Path
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from test_register import fixture, decision

BASE = "http://127.0.0.1:8080"


def fetch(path, body=None):
    raw = json.dumps(body).encode() if body is not None else None
    req = Request(BASE + path, data=raw, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


assert b'id="root"' in fetch("/")[1]
assert fetch("/app.js")[0] == 200
assert fetch("/api/health")[0] == 200
assert fetch("/api/records", {"invalid": "fixture"})[0] == 422
status, raw = fetch("/api/records", fixture())
assert status == 201, (status, raw)
ident = json.loads(raw)["id"]
assert fetch(f"/api/records/{ident}/review", decision())[0] == 200
assert fetch(f"/api/records/{ident}/review", decision())[0] == 409
subprocess.run(["docker", "compose", "restart", "store"], check=True)
subprocess.run(["docker", "compose", "up", "-d", "--wait"], check=True)
rows = json.loads(fetch("/api/records")[1])
assert any(row["id"] == ident and row["state"] == decision()["decision"] for row in rows), rows
print("Three-tier smoke and persistence checks passed")
