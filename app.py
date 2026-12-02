import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
DATABASE_PATH = Path(os.environ.get("HELPDESK_DB", ROOT / "data" / "helpdesk.sqlite3"))
STATUSES = ("Open", "In Progress", "Waiting", "Resolved")
PRIORITIES = ("Low", "Normal", "High", "Urgent")
CATEGORIES = ("Hardware", "Projector", "Network", "Software", "Other")
EMAIL_PATTERN = re.compile(r"^[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?)+$", re.IGNORECASE)

EXAMPLE_TICKETS = (
    ("Avery Chen", "avery.chen@marshallhs.example", "Room 214", "Dell Latitude 5450", "Hardware", "High", "The laptop will not power on, even after charging.", "Open", "", ""),
    ("Jordan Rivera", "jordan.rivera@marshallhs.example", "Library", "Epson PowerLite 982W", "Projector", "Normal", "The image is blurry and the focus ring is stuck.", "In Progress", "Morgan Bell", "Checking the lens and focus assembly."),
    ("Casey Morgan", "casey.morgan@marshallhs.example", "Science Lab 3", "Campus Wi-Fi", "Network", "Urgent", "The classroom access point has been offline since this morning.", "Waiting", "Riley Park", "Network team is checking the lab access point."),
    ("Taylor Brooks", "taylor.brooks@marshallhs.example", "Room 108", "Windows 11 desktop", "Software", "Low", "The attendance app closes when I try to print.", "Resolved", "Morgan Bell", "Reinstalled the printer driver; test print succeeded."),
)


def connect_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_connection():
    connection = connect_database()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database():
    with database_connection() as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_name TEXT NOT NULL,
                email TEXT NOT NULL,
                location TEXT NOT NULL,
                device TEXT NOT NULL,
                category TEXT NOT NULL,
                priority TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                assignee TEXT NOT NULL DEFAULT '',
                repair_notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        count = connection.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        if count == 0:
            now = timestamp()
            connection.executemany(
                """INSERT INTO tickets
                (teacher_name, email, location, device, category, priority, description,
                 status, assignee, repair_notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [(*ticket, now, now) for ticket in EXAMPLE_TICKETS],
            )


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_text(value, label, maximum, required=True):
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{label} is required.")
    if len(value) > maximum:
        raise ValueError(f"{label} must be {maximum} characters or fewer.")
    return value


def validate_ticket(payload):
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    name = clean_text(payload.get("teacher_name"), "Name", 100)
    email = clean_text(payload.get("email"), "School email", 254)
    if not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("Enter a valid school email address.")
    location = clean_text(payload.get("location"), "Room or location", 120)
    device = clean_text(payload.get("device"), "Device", 120)
    category = clean_text(payload.get("category"), "Issue category", 40)
    priority = clean_text(payload.get("priority"), "Priority", 20)
    description = clean_text(payload.get("description"), "Issue description", 2000)
    if category not in CATEGORIES:
        raise ValueError("Choose a valid issue category.")
    if priority not in PRIORITIES:
        raise ValueError("Choose a valid priority.")
    return name, email, location, device, category, priority, description


class HelpDeskServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "MarshallHelpDesk/1.0"

    def log_message(self, format_string, *args):
        print("%s - %s" % (self.address_string(), format_string % args))

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid request length.") from error
        if length < 1 or length > 16_384:
            raise ValueError("Request body must be between 1 and 16384 bytes.")
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError("Request body must contain valid JSON.") from error

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/tickets":
            query = parse_qs(parsed.query)
            status = query.get("status", [""])[0].strip()
            search = query.get("q", [""])[0].strip()
            if status and status not in STATUSES:
                self.send_json(400, {"error": "Choose a valid status filter."})
                return
            sql = "SELECT * FROM tickets"
            parameters = []
            if status:
                sql += " WHERE status = ?"
                parameters.append(status)
            if search:
                pattern = f"%{search[:120]}%"
                where = " WHERE " if not status else " AND "
                sql += where + """(CAST(id AS TEXT) LIKE ? OR teacher_name LIKE ? OR email LIKE ?
                    OR location LIKE ? OR device LIKE ? OR category LIKE ? OR description LIKE ?
                    OR assignee LIKE ?)"""
                parameters.extend([pattern] * 8)
            sql += " ORDER BY CASE status WHEN 'Open' THEN 1 WHEN 'In Progress' THEN 2 "
            sql += "WHEN 'Waiting' THEN 3 ELSE 4 END, created_at DESC"
            with database_connection() as connection:
                rows = connection.execute(sql, parameters).fetchall()
            self.send_json(200, {"tickets": [dict(row) for row in rows]})
            return
        if parsed.path == "/api/stats":
            with database_connection() as connection:
                rows = connection.execute(
                    "SELECT status, COUNT(*) AS count FROM tickets GROUP BY status"
                ).fetchall()
            counts = {status: 0 for status in STATUSES}
            counts.update({row["status"]: row["count"] for row in rows})
            self.send_json(200, {"counts": counts, "total": sum(counts.values())})
            return
        if parsed.path == "/" or parsed.path in ("/app.js", "/styles.css"):
            self.serve_static(parsed.path)
            return
        self.send_json(404, {"error": "Not found."})

    def serve_static(self, path):
        files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
        }
        filename, content_type = files[path]
        body = (ROOT / "static" / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/tickets":
            self.send_json(404, {"error": "Not found."})
            return
        try:
            values = validate_ticket(self.read_json())
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
            return
        now = timestamp()
        with database_connection() as connection:
            cursor = connection.execute(
                """INSERT INTO tickets
                (teacher_name, email, location, device, category, priority, description,
                 status, assignee, repair_notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Open', '', '', ?, ?)""",
                (*values, now, now),
            )
            ticket = connection.execute(
                "SELECT * FROM tickets WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        self.send_json(201, {"ticket": dict(ticket), "message": "Your request was submitted."})

    def do_PATCH(self):
        match = re.fullmatch(r"/api/tickets/(\d+)", urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Not found."})
            return
        try:
            payload = self.read_json()
            if not isinstance(payload, dict) or not payload:
                raise ValueError("Provide at least one technician update.")
            if set(payload) - {"status", "assignee", "repair_note"}:
                raise ValueError("Only status, assignee, and repair note can be updated.")
            status = None
            assignee = None
            note = None
            if "status" in payload:
                status = clean_text(payload["status"], "Status", 20)
                if status not in STATUSES:
                    raise ValueError("Choose a valid status.")
            if "assignee" in payload:
                assignee = clean_text(payload["assignee"], "Assignee", 100, required=False)
            if "repair_note" in payload:
                note = clean_text(payload["repair_note"], "Repair note", 2000)
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
            return
        ticket_id = int(match.group(1))
        with database_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
            ).fetchone()
            if current is None:
                connection.rollback()
                self.send_json(404, {"error": "Ticket not found."})
                return
            updates = []
            parameters = []
            if status is not None:
                updates.append("status = ?")
                parameters.append(status)
            if assignee is not None:
                updates.append("assignee = ?")
                parameters.append(assignee)
            if note is not None:
                combined_notes = "\n".join(
                    part for part in (current["repair_notes"], note) if part
                )
                updates.append("repair_notes = ?")
                parameters.append(combined_notes)
            updates.append("updated_at = ?")
            parameters.extend((timestamp(), ticket_id))
            connection.execute(
                f"UPDATE tickets SET {', '.join(updates)} WHERE id = ?", parameters
            )
            updated = connection.execute(
                "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
            ).fetchone()
        self.send_json(200, {"ticket": dict(updated), "message": "Ticket updated."})

    def do_PUT(self):
        self.send_json(405, {"error": "Use PATCH to update a ticket."})


def create_server(host="127.0.0.1", port=8000):
    initialize_database()
    return HelpDeskServer((host, port), RequestHandler)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Marshall High School IT Help Desk")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    arguments = parser.parse_args()
    server = create_server(arguments.host, arguments.port)
    print(f"Marshall High School IT Help Desk running at http://{arguments.host}:{arguments.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping help desk server.")
    finally:
        server.server_close()
