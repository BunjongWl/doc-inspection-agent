import json
import sqlite3
from contextlib import closing
from typing import Any

from backend.app.database import connect_database, initialize_database


class SQLiteRepository:
    def __init__(self, database_path: str):
        self.database_path = database_path

    def initialize(self) -> None:
        initialize_database(self.database_path)

    def create_inspection(self, record: dict[str, Any]) -> None:
        result_json = json.dumps(record["result"], ensure_ascii=False, sort_keys=True)
        with closing(connect_database(self.database_path)) as connection:
            connection.execute(
                """
                INSERT INTO inspections (
                    inspection_id, profile_id, mode, status, result_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["inspection_id"],
                    record["profile_id"],
                    record["mode"],
                    record["status"],
                    result_json,
                    record["created_at"],
                    record["updated_at"],
                ),
            )
            connection.commit()

    def get_inspection(self, inspection_id: str) -> dict[str, Any] | None:
        with closing(connect_database(self.database_path)) as connection:
            row = connection.execute(
                "SELECT * FROM inspections WHERE inspection_id = ?",
                (inspection_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            result = json.loads(row["result_json"])
        except json.JSONDecodeError as error:
            raise ValueError("stored inspection result is invalid JSON") from error
        return {
            "inspection_id": row["inspection_id"],
            "profile_id": row["profile_id"],
            "mode": row["mode"],
            "status": row["status"],
            "result": result,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_inspections(self, limit: int = 20) -> list[dict[str, Any]]:
        self.initialize()
        with closing(connect_database(self.database_path)) as connection:
            rows = connection.execute(
                """
                SELECT
                    i.inspection_id,
                    i.profile_id,
                    i.mode,
                    i.status,
                    i.result_json,
                    i.created_at,
                    i.updated_at,
                    (
                        SELECT COUNT(*)
                        FROM audit_events AS a
                        WHERE a.inspection_id = i.inspection_id
                    ) AS audit_count,
                    (
                        SELECT a.details_json
                        FROM audit_events AS a
                        WHERE a.inspection_id = i.inspection_id AND a.event_type = 'rechecked'
                        ORDER BY a.event_id DESC
                        LIMIT 1
                    ) AS latest_recheck_json
                FROM inspections AS i
                ORDER BY i.updated_at DESC, i.rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        inspections: list[dict[str, Any]] = []
        try:
            for row in rows:
                latest_recheck = None
                if row["latest_recheck_json"] is not None:
                    checklist = json.loads(row["latest_recheck_json"]).get("checklist")
                    if isinstance(checklist, list):
                        latest_recheck = checklist
                inspections.append(
                    {
                        "inspection_id": row["inspection_id"],
                        "profile_id": row["profile_id"],
                        "mode": row["mode"],
                        "status": row["status"],
                        "result": json.loads(row["result_json"]),
                        "audit_count": int(row["audit_count"]),
                        "latest_recheck_checklist": latest_recheck,
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                    }
                )
        except json.JSONDecodeError as error:
            raise ValueError("stored inspection data is invalid JSON") from error
        return inspections

    def set_inspection_status(self, inspection_id: str, status: str, updated_at: str) -> None:
        with closing(connect_database(self.database_path)) as connection:
            cursor = connection.execute(
                "UPDATE inspections SET status = ?, updated_at = ? WHERE inspection_id = ?",
                (status, updated_at, inspection_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("inspection not found")
            connection.commit()

    def append_audit_event(self, inspection_id: str, event: dict[str, Any]) -> int:
        details_json = json.dumps(event["details"], ensure_ascii=False, sort_keys=True)
        with closing(connect_database(self.database_path)) as connection:
            cursor = connection.execute(
                """
                INSERT INTO audit_events (
                    inspection_id, event_type, actor, occurred_at, details_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    inspection_id,
                    event["event_type"],
                    event["actor"],
                    event["occurred_at"],
                    details_json,
                ),
            )
            connection.commit()
            return int(cursor.lastrowid)

    def list_audit_events(self, inspection_id: str) -> list[dict[str, Any]]:
        with closing(connect_database(self.database_path)) as connection:
            rows = connection.execute(
                "SELECT * FROM audit_events WHERE inspection_id = ? ORDER BY event_id",
                (inspection_id,),
            ).fetchall()
        try:
            return [
                {
                    "event_id": row["event_id"],
                    "event_type": row["event_type"],
                    "actor": row["actor"],
                    "occurred_at": row["occurred_at"],
                    "details": json.loads(row["details_json"]),
                }
                for row in rows
            ]
        except json.JSONDecodeError as error:
            raise ValueError("stored audit event details are invalid JSON") from error

    def list_profile_field_edits(self, profile_id: str, limit: int = 200) -> list[dict[str, Any]]:
        self.initialize()
        with closing(connect_database(self.database_path)) as connection:
            rows = connection.execute(
                """
                SELECT
                    a.event_id,
                    a.inspection_id,
                    a.actor,
                    a.occurred_at,
                    a.details_json
                FROM audit_events AS a
                JOIN inspections AS i ON i.inspection_id = a.inspection_id
                WHERE a.event_type = 'field_edited' AND i.profile_id = ?
                ORDER BY a.event_id DESC
                LIMIT ?
                """,
                (profile_id, limit),
            ).fetchall()
        edits: list[dict[str, Any]] = []
        try:
            for row in rows:
                details = json.loads(row["details_json"])
                edits.append(
                    {
                        "event_id": row["event_id"],
                        "inspection_id": row["inspection_id"],
                        "actor": row["actor"],
                        "occurred_at": row["occurred_at"],
                        "field": details.get("field"),
                        "original_value": details.get("original_value"),
                        "edited_value": details.get("edited_value"),
                        "reason": details.get("reason"),
                    }
                )
        except json.JSONDecodeError as error:
            raise ValueError("stored audit event details are invalid JSON") from error
        return edits
