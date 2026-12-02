# Marshall High School IT Help Desk

A small, dependency-free IT support request application for a fictional high school. Teachers can submit equipment and technology issues; the technician dashboard can search and filter requests, assign work, change status, and add repair notes.

All sample people, email addresses, equipment, rooms, and tickets are fictional. Sample addresses use the reserved `.example` domain. Do not enter student information.

## Requirements

- Python 3.10 or later
- No third-party Python packages

## Run locally

From this directory, start the app with:

```powershell
python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use `Ctrl+C` in the terminal to stop the server. To select a different listening port:

```powershell
python app.py --port 8080
```

To store the database at a different location, set `HELPDESK_DB` before starting the server:

```powershell
$env:HELPDESK_DB = "C:\path\to\helpdesk.sqlite3"
python app.py
```

## Database

Tickets are stored in SQLite at `data/helpdesk.sqlite3` by default. The app creates the database and `tickets` table on its first start and inserts a few fictional example requests only when the table is empty. Submitted requests and technician updates are stored on disk and remain available after restarting the app. Back up the database file to preserve its contents.

The JSON API exposes `GET /api/tickets` (optional `status` and `q` query parameters), `GET /api/stats`, `POST /api/tickets`, and `PATCH /api/tickets/{id}`. SQL statements use SQLite parameters for user-supplied values, and the server validates required fields, email syntax, enumerated categories/priorities/statuses, text lengths, and JSON request size.

Use the IT team / Teacher switch in the header to change between the technician dashboard and teacher request form. This is a presentation-only view switch, not login or access control; it does not restrict API access.

## Test

Run the standard-library tests from the project directory:

```powershell
python -m unittest discover -s tests -v
```

The workflow tests exercise ticket submission and validation, search and status filtering, technician assignment/status/repair-note updates, status counts, and data surviving an application server restart.

## Manual testing checklist

1. Start the server and open the page. Confirm the sample tickets and status counts load.
2. Try submitting the request form with missing fields or a malformed email; the browser and server should reject invalid input with a clear message.
3. Submit a fictional request with a valid school email, room, device, category, priority, and description. Confirm the success message includes its ticket number and the request appears in the queue.
4. Search by the teacher, room, device, or ticket number; select a status filter; clear both and confirm the queue returns.
5. On a ticket, select a new status and enter a technician name, then save. Add a repair note and confirm both changes appear on the ticket and the status counts update.
6. Stop and restart the server; verify the submitted ticket and technician changes remain.
7. At a narrow browser width, check that the form and ticket controls remain usable. Use Tab/Shift+Tab and a screen reader or accessibility inspector to check labels and status/message announcements.
8. Use the header switch to change between IT team and Teacher views. Confirm the dashboard is only shown on the IT side and the request form is only shown on the teacher side.

## Limitations

This demonstration has **no authentication or authorization**: anyone who can reach the app can view all requests and change assignments, statuses, and notes. Run it only on a trusted local machine for demonstration; do not expose it to the public internet or enter sensitive information. A real school deployment needs authenticated teacher/technician roles, access controls, secure hosting, HTTPS, operational backups, and appropriate privacy and retention policies.
