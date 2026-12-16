"""Synthetic-only HTTP services for the assurance lab."""
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import BoundedSemaphore
import psycopg

HERE = Path(__file__).parent
LAB = json.loads((HERE / "lab.json").read_text())
DB = os.getenv("LAB_DATABASE_URL")
LIMIT = 4096
ROW_LIMIT = 500
DB_SLOTS = BoundedSemaphore(2)


class Invalid(ValueError):
    pass


def clean(data, fields):
    if type(data) is not dict or set(data) != set(fields):
        raise Invalid("unexpected or missing fields")
    out = {}
    for field in fields:
        value = data[field]
        if type(value) is not str or not 1 <= len(value.strip()) <= 100:
            raise Invalid(field + " must be text (1 to 100 chars)")
        value = value.strip()
        if not value.isprintable():
            raise Invalid(field + " contains control characters")
        out[field] = value
    return out


def token(value):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,48}", value):
        raise Invalid("use a synthetic identifier: letters, digits, _, ., or -")
    return value


def record(data):
    values = clean(data, [f["name"] for f in LAB["fields"]])
    kind = LAB["kind"]
    token(values[LAB["fields"][0]["name"]])
    if kind == "expiry":
        token(values["sku"])
        try:
            received = date.fromisoformat(values["received"])
            expires = date.fromisoformat(values["expires"])
        except ValueError as exc:
            raise Invalid("use YYYY-MM-DD dates") from exc
        if received.isoformat() != values["received"] or expires.isoformat() != values["expires"] or received > datetime.now(timezone.utc).date() or received >= expires:
            raise Invalid("receipt must be today or earlier and must precede expiry")
    elif kind == "cold":
        token(values["reference"])
        if values["observation"] not in {"within-window", "excursion", "missing"}:
            raise Invalid("choose within-window, excursion, or missing")
    else:
        for f in ("expected", "observed"):
            if not re.fullmatch(r"0|[1-9][0-9]{0,7}", values[f]):
                raise Invalid("amount must be whole nonnegative cents")
        for f in ("expected_status", "observed_status"):
            if values[f] not in {"captured", "refunded", "not-captured"}:
                raise Invalid("invalid settlement state")
    return values


def review(data, existing):
    values = clean(data, ["decision", "reviewer", "evidence"])
    token(values["reviewer"])
    if values["decision"] not in LAB["decisions"]:
        raise Invalid("invalid decision")
    fields = existing["fields"]
    if LAB["kind"] == "expiry" and values["decision"] == "released" and fields["expires"] <= datetime.now(timezone.utc).date().isoformat():
        raise Invalid("expired sample lots cannot be released")
    if LAB["kind"] == "cold" and values["decision"] == "accepted" and fields["observation"] != "within-window":
        raise Invalid("excursions and missing records must be held")
    if LAB["kind"] == "retail" and values["decision"] == "matched" and (fields["expected"] != fields["observed"] or fields["expected_status"] != fields["observed_status"]):
        raise Invalid("both amount and state must match")
    return values


def decode_row(row):
    data = json.loads(row[1])
    detail = json.loads(row[3]) if row[3] else None
    state = row[2]
    return {"id": row[0], "fields": data, "state": state, "review": detail}


def db():
    return psycopg.connect(DB, connect_timeout=3, options="-c statement_timeout=3500")


def init():
    with db() as c:
        c.execute((HERE / "schema.sql").read_text())


def persist(method, path, data=None):
    with db() as c:
        if path == "/health" and method == "GET":
            c.execute("SELECT 1 FROM records LIMIT 1")
            return 200, {"ready": True}
        if path == "/records" and method == "GET":
            if LAB["kind"] == "expiry":
                rows = c.execute("SELECT id, fields, state, review FROM records ORDER BY fields::jsonb->>'expires', fields::jsonb->>'received', id LIMIT 100")
            else:
                rows = c.execute("SELECT id, fields, state, review FROM records ORDER BY id DESC LIMIT 100")
            return 200, [decode_row(row) for row in rows]
        if path == "/records" and method == "POST":
            c.execute("SELECT pg_advisory_xact_lock(903521)")
            if c.execute("SELECT COUNT(*) FROM records").fetchone()[0] >= ROW_LIMIT:
                return 409, {"error": "lab register full"}
            val = record(data)
            row_id = c.execute("INSERT INTO records(fields) VALUES (%s) RETURNING id", (json.dumps(val),)).fetchone()[0]
            return 201, {"id": row_id}
        match = re.fullmatch(r"/records/([1-9][0-9]{0,8})/review", path)
        if match and method == "POST":
            ident = int(match[1])
            row = c.execute("SELECT id, fields, state, review FROM records WHERE id=%s FOR UPDATE", (ident,)).fetchone()
            if row is None:
                return 404, {"error": "record not found"}
            if row[2] != "pending":
                return 409, {"error": "record has already been reviewed"}
            decision = review(data, decode_row(row))
            decision["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            c.execute("UPDATE records SET state=%s, review=%s WHERE id=%s", (decision["decision"], json.dumps(decision), ident))
            return 200, {"id": ident, "state": decision["decision"]}
    return 404, {"error": "route not found"}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def reply(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def route(self, verb):
        data = None
        if verb == "POST":
            if self.headers.get("Transfer-Encoding") is not None:
                return self.reply(400, {"error": "transfer encoding not supported"})
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "use application/json"})
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"\d{1,8}", lengths[0]):
                return self.reply(400, {"error": "invalid content length"})
            size = int(lengths[0])
            if size > LIMIT:
                return self.reply(413, {"error": "body exceeds 4 KiB"})
            try:
                data = json.loads(self.rfile.read(size))
            except (ValueError, TimeoutError, OSError):
                return self.reply(400, {"error": "invalid JSON"})
        try:
            if self.path == "/api/config" and verb == "GET":
                status, payload = 200, LAB
            elif self.path == "/healthz" and verb == "GET":
                status, payload = 200, {"live": True}
            elif self.path.startswith("/api/"):
                if not DB_SLOTS.acquire(blocking=False):
                    return self.reply(503, {"error": "lab API is busy; retry shortly"})
                try:
                    status, payload = persist(verb, self.path[4:], data)
                finally:
                    DB_SLOTS.release()
            else:
                status, payload = 404, {"error": "route not found"}
        except Invalid as exc:
            status, payload = 422, {"error": str(exc)}
        except psycopg.Error:
            status, payload = 503, {"error": "data service unavailable"}
        return self.reply(status, payload)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def log_message(self, fmt, *args):
        # No submitted fields, paths or identifiers are written to logs.
        pass


if __name__ == "__main__":
    if not DB:
        raise SystemExit("Set LAB_DATABASE_URL")
    if os.getenv("LAB_INIT_SCHEMA") == "1":
        init()
    ThreadingHTTPServer((os.getenv("LAB_BIND_HOST", "127.0.0.1"), int(os.getenv("PORT", "8081"))), Handler).serve_forever()
