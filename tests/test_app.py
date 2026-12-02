import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app


class HelpDeskWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "helpdesk.sqlite3"
        app.DATABASE_PATH = self.database_path
        self.start_server()

    def tearDown(self):
        self.stop_server()
        self.temp_dir.cleanup()

    def start_server(self):
        self.server = app.create_server("127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def request(self, path, method="GET", data=None):
        body = None if data is None else json.dumps(data).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=body,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            response = urlopen(request)
        except HTTPError as error:
            response = error
        return response.status, json.loads(response.read().decode("utf-8"))

    def new_ticket(self):
        return {
            "teacher_name": "Quinn Example",
            "email": "quinn.example@marshallhs.example",
            "location": "Room 305",
            "device": "Fictional Chromebook 14",
            "category": "Hardware",
            "priority": "High",
            "description": "The example laptop screen stays dark after startup.",
        }

    def test_create_validate_filter_and_update_ticket(self):
        status, created = self.request("/api/tickets", "POST", self.new_ticket())
        self.assertEqual(status, 201)
        ticket = created["ticket"]
        self.assertEqual(ticket["status"], "Open")
        self.assertEqual(ticket["email"], "quinn.example@marshallhs.example")

        status, filtered = self.request("/api/tickets?status=Open&q=Quinn")
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in filtered["tickets"]], [ticket["id"]])
        status, no_match = self.request("/api/tickets?q=not-a-real-ticket")
        self.assertEqual(status, 200)
        self.assertEqual(no_match["tickets"], [])

        status, updated = self.request(
            f"/api/tickets/{ticket['id']}",
            "PATCH",
            {"assignee": "Morgan Bell", "status": "In Progress"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["ticket"]["assignee"], "Morgan Bell")
        self.assertEqual(updated["ticket"]["status"], "In Progress")

        status, noted = self.request(
            f"/api/tickets/{ticket['id']}", "PATCH", {"repair_note": "Replaced the display cable."}
        )
        self.assertEqual(status, 200)
        self.assertEqual(noted["ticket"]["repair_notes"], "Replaced the display cable.")

        status, stats = self.request("/api/stats")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(stats["counts"]["In Progress"], 2)

    def test_rejects_invalid_submission_and_invalid_status(self):
        invalid = self.new_ticket()
        invalid["email"] = "not-an-email"
        status, result = self.request("/api/tickets", "POST", invalid)
        self.assertEqual(status, 400)
        self.assertIn("valid school email", result["error"])

        invalid = self.new_ticket()
        invalid["description"] = ""
        status, result = self.request("/api/tickets", "POST", invalid)
        self.assertEqual(status, 400)
        self.assertIn("description is required", result["error"])

        status, result = self.request("/api/tickets?status=Closed")
        self.assertEqual(status, 400)
        self.assertIn("valid status", result["error"])

    def test_data_survives_server_restart(self):
        status, created = self.request("/api/tickets", "POST", self.new_ticket())
        self.assertEqual(status, 201)
        ticket_id = created["ticket"]["id"]
        self.stop_server()
        self.start_server()

        status, result = self.request("/api/tickets?q=Fictional+Chromebook+14")
        self.assertEqual(status, 200)
        self.assertEqual([ticket["id"] for ticket in result["tickets"]], [ticket_id])


if __name__ == "__main__":
    unittest.main()
