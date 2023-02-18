from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.audit_log import AuditLog


def _safe_json_payload(payload: dict[str, Any]) -> str:
    """
    Converts audit data into stable JSON.

    UUIDs and datetimes are converted to strings so the audit hash is stable
    and does not fail when metadata contains security identifiers.
    """

    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _hash_audit_entry(
    *,
    event_type: str,
    actor_id: uuid.UUID | None,
    target_user_id: uuid.UUID | None,
    door_id: uuid.UUID | None,
    message: str,
    metadata_json: dict[str, Any],
    previous_hash: str | None,
    created_at: datetime,
) -> str:
    payload = {
        "event_type": event_type,
        "actor_id": actor_id,
        "target_user_id": target_user_id,
        "door_id": door_id,
        "message": message,
        "metadata_json": metadata_json,
        "previous_hash": previous_hash,
        "created_at": created_at.isoformat(),
    }

    return hashlib.sha256(_safe_json_payload(payload).encode("utf-8")).hexdigest()


class AuditService:
    """
    Writes tamper-evident security logs.

    This is not a blockchain and we should not pretend it is. It is a practical
    hash chain. If someone modifies old audit rows, verification can detect
    that the chain no longer matches.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_event(
        self,
        *,
        event_type: str,
        message: str,
        actor_id: uuid.UUID | None = None,
        target_user_id: uuid.UUID | None = None,
        door_id: uuid.UUID | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AuditLog:
        metadata_json = metadata_json or {}

        previous_hash = self._latest_hash()
        created_at = datetime.now(timezone.utc)

        current_hash = _hash_audit_entry(
            event_type=event_type,
            actor_id=actor_id,
            target_user_id=target_user_id,
            door_id=door_id,
            message=message,
            metadata_json=metadata_json,
            previous_hash=previous_hash,
            created_at=created_at,
        )

        log = AuditLog(
            event_type=event_type,
            actor_id=actor_id,
            target_user_id=target_user_id,
            door_id=door_id,
            message=message,
            metadata_json=metadata_json,
            previous_hash=previous_hash,
            current_hash=current_hash,
            created_at=created_at,
        )

        self.db.add(log)
        return log

    def _latest_hash(self) -> str | None:
        statement = (
            select(AuditLog.current_hash)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(1)
        )

        return self.db.execute(statement).scalar_one_or_none()