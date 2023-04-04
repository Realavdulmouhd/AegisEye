"""
Checks the audit hash chain in the configured database.

Exit status is 0 when the chain verifies and 1 otherwise. Record the
printed head hash somewhere outside the database; passing it back with
--expected-head later shows whether entries were removed from the end.
"""

from __future__ import annotations

import argparse

from sqlalchemy.orm import Session

from app.services.audit_service import AuditService


def run(session: Session, expected_head: str | None = None) -> int:
    report = AuditService(session).verify_chain(expected_head=expected_head)

    print(f"Entries checked: {report.entries}")
    print(f"Head hash: {report.head_hash or '(empty log)'}")

    if report.ok:
        print("Audit chain verified.")
        return 0

    print("Audit chain FAILED verification:")
    for problem in report.problems:
        print(f"  - {problem}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the AegisEye audit hash chain.")
    parser.add_argument("--expected-head", help="A head hash recorded by an earlier run.")
    args = parser.parse_args()

    from app.database.session import SessionLocal

    with SessionLocal() as session:
        return run(session, args.expected_head)


if __name__ == "__main__":
    raise SystemExit(main())
