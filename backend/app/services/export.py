import csv
import io
import json

from backend.app.database import connect_database
from backend.app.repositories import SQLiteRepository
from backend.app.services.review import apply_field_edits


CSV_HEADERS = ["profile_id", "mode", "confirmed_values", "decision_time", "confirmation_actor"]


class ExportService:
    def __init__(self, repository: SQLiteRepository):
        self.repository = repository

    def confirmed_csv(self) -> str:
        self.repository.initialize()
        with connect_database(self.repository.database_path) as connection:
            records = connection.execute(
                "SELECT inspection_id, profile_id, mode, result_json FROM inspections WHERE status = ? ORDER BY created_at, inspection_id",
                ("CONFIRMED",),
            ).fetchall()
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=CSV_HEADERS, lineterminator="\r\n")
        writer.writeheader()
        for record in records:
            events = self.repository.list_audit_events(record["inspection_id"])
            values = json.loads(record["result_json"]).get("extracted_data", {})
            decision = next(
                (event for event in reversed(events) if event["event_type"] == "decision" and event["details"].get("decision") == "confirmed"),
                None,
            )
            if decision is None:
                continue
            values = apply_field_edits(values, events)
            writer.writerow(
                {
                    "profile_id": record["profile_id"],
                    "mode": record["mode"],
                    "confirmed_values": json.dumps(values, ensure_ascii=False, separators=(",", ":")),
                    "decision_time": decision["occurred_at"],
                    "confirmation_actor": decision["actor"],
                }
            )
        return output.getvalue()
