from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session, aliased

from app.database.models.audit_log import AuditLog

# Arbitrary constant that names the audit writer lock in PostgreSQL.
AUDIT_CHAIN_LOCK_KEY = 0x41454745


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


def _canonical_timestamp(value: datetime) -> str:
    """
    Renders a timestamp the same way whichever database returned it.

    PostgreSQL may return the value in the session time zone and SQLite
    returns it without one. Both are normalised to UTC. Entries written
    before this function existed used datetime.now(timezone.utc).isoformat(),
    which produces the same string, so their hashes still verify.
    """

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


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
        "created_at": _canonical_timestamp(created_at),
    }

    return hashlib.sha256(_safe_json_payload(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AuditChainReport:
    ok: bool
    entries: int
    head_hash: str | None
    problems: list[str] = field(default_factory=list)


class AuditService:
    """
    Writes and verifies hash-chained security logs.

    Each entry stores the hash of the entry before it, so editing, deleting
    or reordering stored rows breaks the chain and verify_chain reports it.
    This is tamper evidence, not tamper prevention: someone who can write to
    the database can also recompute every hash. Recording head_hash outside
    the database is what makes truncation and full rewrites detectable.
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

        self._lock_chain()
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
        # Sessions run with autoflush off. Without this flush a second event
        # in the same transaction would not see this one and would fork the
        # chain.
        self.db.flush()
        return log

    def verify_chain(self, expected_head: str | None = None) -> AuditChainReport:
        """
        Recomputes every hash and walks the chain from its first entry.

        expected_head is a head_hash recorded earlier. If it is given and no
        longer in the chain, entries were removed from the end.
        """

        rows = list(self.db.scalars(select(AuditLog)))
        problems: list[str] = []

        if not rows:
            if expected_head is not None:
                problems.append("The audit log is empty but a recorded head was expected.")
            return AuditChainReport(ok=not problems, entries=0, head_hash=None, problems=problems)

        by_hash = {row.current_hash: row for row in rows}
        successors: dict[str | None, list[AuditLog]] = defaultdict(list)

        for row in rows:
            successors[row.previous_hash].append(row)

            recomputed = _hash_audit_entry(
                event_type=row.event_type,
                actor_id=row.actor_id,
                target_user_id=row.target_user_id,
                door_id=row.door_id,
                message=row.message,
                metadata_json=row.metadata_json,
                previous_hash=row.previous_hash,
                created_at=row.created_at,
            )
            if recomputed != row.current_hash:
                problems.append(f"Entry {row.id} does not match its stored hash.")

            if row.previous_hash is not None and row.previous_hash not in by_hash:
                problems.append(f"Entry {row.id} points to a missing earlier entry.")

        genesis = successors.get(None, [])
        if len(genesis) != 1:
            problems.append(f"Expected one first entry, found {len(genesis)}.")

        for previous, children in successors.items():
            if previous is not None and len(children) > 1:
                ids = ", ".join(sorted(str(child.id) for child in children))
                problems.append(f"Entries {ids} share the same earlier entry.")

        reached = 0
        head: AuditLog | None = None
        cursor = genesis[0] if len(genesis) == 1 else None
        seen: set[str] = set()

        while cursor is not None and cursor.current_hash not in seen:
            seen.add(cursor.current_hash)
            reached += 1
            head = cursor
            following = successors.get(cursor.current_hash, [])
            cursor = following[0] if len(following) == 1 else None

        if reached != len(rows):
            problems.append(
                f"Only {reached} of {len(rows)} entries are reachable from the first entry."
            )

        if expected_head is not None and expected_head not in by_hash:
            problems.append("The recorded head entry is no longer in the audit log.")

        return AuditChainReport(
            ok=not problems,
            entries=len(rows),
            head_hash=head.current_hash if head is not None else None,
            problems=problems,
        )

    def _lock_chain(self) -> None:
        # Serialises audit writers for the rest of the transaction so two
        # requests cannot both extend the same tail. SQLite already allows
        # only one writer at a time.
        if self.db.get_bind().dialect.name == "postgresql":
            self.db.execute(
                text("SELECT pg_advisory_xact_lock(:key)"),
                {"key": AUDIT_CHAIN_LOCK_KEY},
            )

    def _latest_hash(self) -> str | None:
        # The tail is the entry nothing points back to. Ordering by time
        # alone is not reliable: two entries can share a timestamp and the
        # id is random.
        successor = aliased(AuditLog)
        statement = (
            select(AuditLog.current_hash)
            .where(~exists().where(successor.previous_hash == AuditLog.current_hash))
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )

        return self.db.execute(statement).scalar_one_or_none()
