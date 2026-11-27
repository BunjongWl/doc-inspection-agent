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

    def _confirmed_records(self) -> list[dict[str, object]]:
        self.repository.initialize()
        with connect_database(self.repository.database_path) as connection:
            records = connection.execute(
                "SELECT inspection_id, profile_id, mode, result_json FROM inspections WHERE status = ? ORDER BY created_at, inspection_id",
                ("CONFIRMED",),
            ).fetchall()
        confirmed: list[dict[str, object]] = []
        for record in records:
            events = self.repository.list_audit_events(record["inspection_id"])
            values = json.loads(record["result_json"]).get("extracted_data", {})
            decision = next(
                (event for event in reversed(events) if event["event_type"] == "decision" and event["details"].get("decision") == "confirmed"),
                None,
            )
            if decision is None:
                continue
            confirmed.append(
                {
                    "inspection_id": record["inspection_id"],
                    "profile_id": record["profile_id"],
                    "mode": record["mode"],
                    "confirmed_values": apply_field_edits(values, events),
                    "decision_time": decision["occurred_at"],
                    "confirmation_actor": decision["actor"],
                    "confirmation_reason": decision["details"].get("reason", ""),
                }
            )
        return confirmed

    def confirmed_csv(self) -> str:
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=CSV_HEADERS, lineterminator="\r\n")
        writer.writeheader()
        for record in self._confirmed_records():
            writer.writerow(
                {
                    "profile_id": record["profile_id"],
                    "mode": record["mode"],
                    "confirmed_values": json.dumps(record["confirmed_values"], ensure_ascii=False, separators=(",", ":")),
                    "decision_time": record["decision_time"],
                    "confirmation_actor": record["confirmation_actor"],
                }
            )
        return output.getvalue()

    def confirmed_json(self) -> dict[str, object]:
        records = self._confirmed_records()
        return {"count": len(records), "records": records}
